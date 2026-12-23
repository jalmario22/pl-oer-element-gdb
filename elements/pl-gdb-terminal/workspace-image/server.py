"""Workspace backend: gdb over a websocket for ONE student.

This runs inside a PrairieLearn workspace container. PrairieLearn starts one
container per student and question, and proxies it on the PrairieLearn origin
at /pl/workspace/<id>/container/ (the image is built with rewrite-url=true,
so this server simply sees / and no path prefix).

  GET  /health                -> {"ok": true}
  POST /sync {"code": s}      -> writes $HOME/egg.py and runs it once (as this
                                  container's own user -- never root, since
                                  the image runs as 1001:1001 throughout) so a
                                  broken egg.py is reported right away. In the
                                  default "file" input mode its stdout is kept as
                                  the payload file gdb's --args points at.
                                  Mirrors `./egg > navigation`.
  POST /sync-challenge {code, architecture, aslr, canary, nx, input}
                              -> writes + compiles $HOME/.challenge/vuln.c with the
                                 requested architecture and protections; gdb is
                                 configured for ASLR and for the input method
  WS   /term?rows=&cols=...   -> raw text in/out of a pty running gdb.
                                  Text frames are keystrokes written to the pty.
                                  Binary frames are JSON resize commands
                                  ({"type":"resize","rows":R,"cols":C}) so a
                                  literal typed character can never be mistaken
                                  for a resize control message.

How a plain `run` gets egg.py's output to the program is the question's
`input-method` (see INPUT_METHODS):
  file      (default) gdb is launched with --args vuln PAYLOAD_PATH, so the argv
            path never changes between runs -- only the file's contents do, each
            time /sync runs. Needs no shell.
  argument  `set args "$(python3 egg.py)"`: the output itself is argv[1].
  stdin     the output is the program's standard input.
  none      nothing is passed; the student types any arguments.
A student just types `run` in gdb after syncing to pick up a new exploit
attempt; editing egg.py never resets or restarts the gdb session itself.

There is no session or token logic on purpose: the container already belongs
to a single student, and PrairieLearn authenticates every request to it.
Do NOT publish this port yourself. Never put secrets (reference solutions,
flags) in the image or the home directory; the student can read all of it.
"""
import fcntl
import hashlib
import json
import os
import pty
import select
import shlex
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import threading

from flask import Flask, jsonify, request
from flask_sock import Sock
from launcher import build_command

HOME = os.environ.get("GDB_HOME", "/home/student")
EGG_PATH = os.path.join(HOME, "egg.py")
UID = int(os.environ.get("GDB_UID", "1001"))
GID = int(os.environ.get("GDB_GID", "1001"))

# Fallback pty size if the client doesn't report one (e.g. FitAddon failed).
DEFAULT_ROWS, DEFAULT_COLS = 24, 80
MAX_ROWS, MAX_COLS = 300, 500  # sanity bounds against a bad/hostile resize value

# Compiled at runtime from the question's vuln.c. It lives in the student's
# home (the only place a non-root user can write), in a hidden directory so
# it stays out of the way. List ".challenge/" under workspaceOptions.syncIgnore
# if you don't want PrairieLearn to back it up.
CHALLENGE_DIR = os.environ.get("GDB_CHALLENGE_DIR", os.path.join(HOME, ".challenge"))
CHALLENGE_SRC = os.path.join(CHALLENGE_DIR, "vuln.c")
CHALLENGE_BIN = os.path.join(CHALLENGE_DIR, "vuln")

# The exploit payload: egg.py's captured stdout. gdb's --args always points
# here, so re-running inside an existing gdb session picks up a fresh
# attempt without restarting gdb or losing breakpoints. Mirrors `navigation`
# in `./egg > navigation; invoke telemetry navigation`.
PAYLOAD_PATH = os.path.join(CHALLENGE_DIR, "payload")
INPUT_FILE = os.path.join(CHALLENGE_DIR, "input.bin")  # egg.py's output in "stdin" mode

BUILD_INFO = os.path.join(CHALLENGE_DIR, "build.json")

# The three protections the instructor chooses per question (element attributes
# enable-aslr, enable-canary, enable-non-exec-pages). ASLR defaults to ON; canary
# and NX default to off.
SETTING_NAMES = ("aslr", "canary", "nx")
SETTING_DEFAULTS = {"aslr": True, "canary": False, "nx": False}
# "32" builds a 32-bit x86 program (-m32), "64" the native 64-bit one. A fourth
# question setting (element attribute `architecture`).
ARCHITECTURES = ("32", "64")
# How egg.py's output reaches the program when a student types `run` (element attribute
# `input-method`): see the module docstring. "file" is the default so that programs that
# take a file name, as `./egg > navigation; invoke telemetry navigation` does, keep working.
INPUT_METHODS = ("file", "argument", "stdin", "none")
DEFAULT_INPUT_METHOD = "file"


def cflags(canary: bool, nx: bool, architecture: str = "64") -> list[str]:
    """Compiler flags for the requested architecture and protections.

    architecture: "32" adds -m32: a 32-bit x86 target (CS161-style: small, predictable
            addresses, 4-byte pointers, %ebp/%eax registers). Needs the 32-bit libraries
            from gcc-multilib, installed in the Dockerfile on amd64 only.
    canary: -fstack-protector-all puts a canary in every function; otherwise it is
            switched off explicitly (Ubuntu's gcc would enable one by default).
    nx:     -z noexecstack marks the stack non-executable; otherwise -z execstack
            makes it executable, which is what stack-shellcode exercises need.
    -no-pie keeps the program's own addresses fixed whatever ASLR does.
    ASLR is a runtime setting: see gdb_command().
    """
    flags = [
        "-g", "-O0", "-no-pie",
        "-fstack-protector-all" if canary else "-fno-stack-protector",
        "-Wl,-z,noexecstack" if nx else "-Wl,-z,execstack",
    ]
    return ["-m32", *flags] if architecture == "32" else flags


IS_ROOT = os.getuid() == 0
# gdb starts the program through a shell. The "argument" and "stdin" input methods need it,
# because the shell evaluates the $(...) that runs egg.py. "file" and "none" do not.
RUN_USES_SHELL = os.environ.get("GDB_RUN_USES_SHELL", "1") == "1"

app = Flask(__name__)
sock = Sock(app)
_compile_lock = threading.Lock()


class CompileError(Exception):
    pass


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _read_build_info() -> dict:
    try:
        with open(BUILD_INFO, "r", encoding="utf-8") as f:
            info = json.load(f)
        return info if isinstance(info, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_build_info(info: dict) -> None:
    tmp = BUILD_INFO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(info, f)
    os.replace(tmp, BUILD_INFO)
    if IS_ROOT:  # only when run by hand as root; PrairieLearn runs us as 1001
        os.chown(BUILD_INFO, UID, GID)


def _fingerprint(code: str, canary: bool, nx: bool, architecture: str) -> str:
    # ASLR is not part of the build, so changing only it never forces a recompile.
    payload = json.dumps(
        {"code": code, "flags": cflags(canary, nx, architecture)}, sort_keys=True
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


_m32_lock = threading.Lock()
_m32_result: tuple[bool, str] | None = None


def _probe_32bit() -> tuple[bool, str]:
    """Can this container build AND run a 32-bit program? (ok, reason if not)"""
    os.makedirs(CHALLENGE_DIR, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="m32-", dir=CHALLENGE_DIR) as tmp:
        src, exe = os.path.join(tmp, "probe.c"), os.path.join(tmp, "probe")
        with open(src, "w", encoding="utf-8") as f:
            f.write("int main(void) { return 0; }\n")
        try:
            built = subprocess.run(
                ["gcc", "-m32", "-o", exe, src], capture_output=True, text=True, timeout=30
            )
        except subprocess.TimeoutExpired:
            return False, "the 32-bit test build timed out"
        if built.returncode != 0:
            detail = (built.stderr.strip().splitlines() or ["unknown error"])[-1]
            return False, (
                "this workspace image was built without 32-bit support (the 32-bit compiler "
                "libraries are missing; they are only installed on amd64 builds). "
                f"Compiler said: {detail}"
            )
        try:
            ran = subprocess.run([exe], capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired) as e:
            return False, f"this Docker host cannot run 32-bit programs ({e})"
        if ran.returncode != 0:
            return False, (
                "this Docker host cannot run 32-bit programs "
                f"(the test program exited with status {ran.returncode})"
            )
    return True, ""


def check_32bit_support() -> tuple[bool, str]:
    """Probe once per container; the answer cannot change while it runs."""
    global _m32_result
    with _m32_lock:
        if _m32_result is None:
            _m32_result = _probe_32bit()
        return _m32_result


ASLR_NOTICE = (
    "Note: this environment does not allow address space randomization (ASLR) to be switched "
    "off, so stack and library addresses can change between runs even though this question has "
    "ASLR disabled. gdb may print \"Error disabling address space randomization\"."
)
_aslr_lock = threading.Lock()
_aslr_result: bool | None = None


def can_disable_aslr() -> bool:
    """Can programs in this container switch address space randomization off?

    gdb does this with personality(ADDR_NO_RANDOMIZE). Docker's default seccomp profile
    refuses that call, and the platform running the container chooses the profile.
    Probed once, in a child process: personality() sticks to the process that calls it,
    so probing in this one would change how every later program runs.
    """
    global _aslr_result
    with _aslr_lock:
        if _aslr_result is None:
            probe = (
                "import ctypes, sys\n"
                "libc = ctypes.CDLL(None, use_errno=True)\n"
                "cur = libc.personality(ctypes.c_ulong(0xFFFFFFFF))\n"
                "ok = cur != -1 and libc.personality(ctypes.c_ulong(cur | 0x0040000)) != -1\n"
                "sys.exit(0 if ok else 1)\n"
            )
            try:
                _aslr_result = subprocess.run(
                    [sys.executable, "-c", probe], capture_output=True, timeout=10
                ).returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                _aslr_result = False
        return _aslr_result


def compile_challenge(code: str, settings: dict) -> None:
    """Write and compile vuln.c with the requested architecture and protections.

    Does nothing if this exact source and flags are already built. Always records
    the settings (including aslr) so the next terminal connection uses them.
    """
    canary, nx = settings["canary"], settings["nx"]
    arch = settings.get("architecture", "64")
    with _compile_lock:
        os.makedirs(CHALLENGE_DIR, exist_ok=True)
        fingerprint = _fingerprint(code, canary, nx, arch)
        info = {
            "fingerprint": fingerprint,
            "architecture": arch,
            "input": settings.get("input", DEFAULT_INPUT_METHOD),  # not part of the build: no recompile
            **{k: settings[k] for k in SETTING_NAMES},
        }

        if os.path.exists(CHALLENGE_BIN) and _read_build_info().get("fingerprint") == fingerprint:
            _write_build_info(info)  # only aslr or the input method may have changed
            return

        for stale in (CHALLENGE_BIN, BUILD_INFO):  # never keep a binary that doesn't match
            try:
                os.remove(stale)
            except FileNotFoundError:
                pass
        with open(CHALLENGE_SRC, "w", encoding="utf-8") as f:
            f.write(code)
        try:
            # Absolute paths, so gdb's `list` finds vuln.c from the debug info.
            result = subprocess.run(
                ["gcc", *cflags(canary, nx, arch), "-o", CHALLENGE_BIN, CHALLENGE_SRC],
                capture_output=True, text=True, timeout=30,
            )
        except subprocess.TimeoutExpired:
            raise CompileError("compilation timed out")
        if result.returncode != 0:
            raise CompileError(result.stderr)
        os.chmod(CHALLENGE_BIN, 0o755)
        _write_build_info(info)
        if IS_ROOT:
            for p in (CHALLENGE_DIR, CHALLENGE_SRC, CHALLENGE_BIN):
                os.chown(p, UID, GID)


def run_egg_as_student() -> subprocess.CompletedProcess:
    """Execute egg.py, capturing its raw stdout bytes as the exploit payload.

    Not text-decoded: egg.py's output is arbitrary shellcode bytes under its
    own latin1 stdout reconfiguration. The container already runs as the
    unprivileged uid (USER 1001:1001 in the Dockerfile); the setpriv drop
    below only matters for someone running this by hand as root.
    """
    cmd = ["python3", EGG_PATH]
    if IS_ROOT:
        cmd = ["setpriv", f"--reuid={UID}", f"--regid={GID}", "--clear-groups"] + cmd
    return subprocess.run(cmd, capture_output=True, timeout=10)


def _input_method(info: dict) -> str:
    method = info.get("input", DEFAULT_INPUT_METHOD)
    return method if method in INPUT_METHODS else DEFAULT_INPUT_METHOD


def input_commands(method: str) -> list[str]:
    """gdb commands that make a plain `run` start the program with egg.py's output as its input.

    Only for the "argument" and "stdin" methods ("file" and "none" need no commands).
    `set args` stores the argument text that every later `run` uses. gdb hands that text to
    the shell, which evaluates the $(...) at each run, so egg.py is executed again every time
    and always supplies its current output. The program being run is whatever gdb was started
    on (the compiled vuln); loading another program is blocked in gdb/20-block-load.gdb.
    """
    if method not in ("argument", "stdin") or not RUN_USES_SHELL:
        return []
    egg = shlex.quote(EGG_PATH)
    if method == "stdin":
        # The shell expands $(...) first: that runs egg.py, writes its output to a file, and
        # expands to nothing. Then it opens the file as the program's standard input.
        tmp = shlex.quote(INPUT_FILE)
        args = f"$(python3 {egg} > {tmp}) < {tmp}"
        where = "on standard input"
    else:
        # Quoted, so the shell does not split the output at spaces or expand a `*` in it.
        args = f'"$(python3 {egg})"'
        where = "as its first argument"
    return [
        f"set args {args}",
        f"echo Type run to start the program. What egg.py writes to standard output is passed to it {where}.\\n",
    ]


def gdb_command() -> list[str]:
    info = _read_build_info()
    # ASLR is applied here, not at compile time. gdb turns it off by default, so
    # both cases are set explicitly.
    aslr = bool(info.get("aslr", True))
    method = _input_method(info)
    # "file": the payload path is part of the command line gdb was started with.
    program_args = [CHALLENGE_BIN, PAYLOAD_PATH] if method == "file" else [CHALLENGE_BIN]
    return build_command(
        uid=UID,
        gid=GID,
        home=HOME,
        program_args=program_args,
        script_dir=os.environ.get("GDB_SCRIPT_DIR", "/opt/gdb"),
        run_uses_shell=RUN_USES_SHELL,
        running_as_root=IS_ROOT,
        extra_gdb_commands=[
            f"set disable-randomization {'off' if aslr else 'on'}",
            *input_commands(method),
        ],
    )


def spawn_pty(command: list[str], rows: int, cols: int) -> tuple[int, int]:
    """Start `command` on a new pty sized rows x cols. Returns (pid, master_fd)."""
    pid, fd = pty.fork()
    if pid == 0:  # child: become gdb (no shell in between)
        try:
            os.execvp(command[0], command)
        finally:
            os._exit(127)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    return pid, fd


def resize_pty(fd: int, pid: int, rows: int, cols: int) -> None:
    """Apply a new size to an already-running pty and tell gdb's TUI to redraw."""
    rows = max(1, min(rows, MAX_ROWS))
    cols = max(1, min(cols, MAX_COLS))
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    try:
        os.kill(pid, signal.SIGWINCH)
    except Exception:
        pass


def _parse_dim(value, default, maximum):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(n, maximum))


@app.get("/")
def index():
    # PrairieLearn's workspace host checks that the container answers HTTP on its
    # port. Answer 200 at / like other workspace images do (the terminal itself
    # lives in the question page, not here).
    return "pl-gdb-terminal workspace backend is running, please close this tab and return to your original tab. \n"


@app.get("/health")
def health():
    return jsonify(ok=True)


@app.post("/sync")
def sync():
    code = (request.get_json(silent=True) or {}).get("code")
    if not isinstance(code, str) or len(code) > 100_000:
        return jsonify(ok=False, error="missing or oversized 'code'"), 400
    if not code.endswith("\n"):
        code += "\n"

    os.makedirs(HOME, exist_ok=True)
    with open(EGG_PATH, "w", encoding="utf-8") as f:
        f.write(code)
    os.chmod(EGG_PATH, 0o755)
    if IS_ROOT:
        os.chown(EGG_PATH, UID, GID)

    method = _input_method(_read_build_info())
    payload_bytes = None
    if method != "none":  # "none" passes nothing, so egg.py's output is not used
        # Run egg.py now so a broken script is reported right away. In "file" mode the
        # output is also kept as the payload: gdb's --args always points at PAYLOAD_PATH, so
        # no gdb restart is needed -- the file's *contents* just change underneath it. An
        # already-running inferior only sees the new bytes the next time it (re)opens the
        # file, i.e. the next `run`/`r`. In "argument" and "stdin" mode every `run` runs
        # egg.py again, so this run only checks that it works.
        os.makedirs(CHALLENGE_DIR, exist_ok=True)
        try:
            result = run_egg_as_student()
        except subprocess.TimeoutExpired:
            return jsonify(ok=False, error="egg.py timed out (10s)"), 400

        if result.returncode != 0:
            return jsonify(
                ok=False,
                error="egg.py exited with code %d:\n%s"
                % (result.returncode, result.stderr.decode("utf-8", "replace")),
            ), 400

        payload_bytes = len(result.stdout)
        if method == "file":
            with open(PAYLOAD_PATH, "wb") as f:
                f.write(result.stdout)
            os.chmod(PAYLOAD_PATH, 0o644)
            if IS_ROOT:
                os.chown(PAYLOAD_PATH, UID, GID)

    # NOTE: do not write anything to the terminal here. In gdb an empty line
    # REPEATS THE LAST COMMAND (e.g. `run` or `step`). The page shows its own message.
    return jsonify(
        ok=True,
        path=EGG_PATH,
        bytes=len(code.encode("utf-8")),
        payload_bytes=payload_bytes,
    )


@app.post("/sync-challenge")
def sync_challenge():
    """Write and compile the question's vulnerable source (vuln.c).

    Runs once per page load, before the terminal connects. The binary this
    produces (CHALLENGE_BIN) is what gdb_command() points gdb --args at.
    """
    payload = request.get_json(silent=True) or {}
    code = payload.get("code")
    if not isinstance(code, str) or len(code) > 200_000:
        return jsonify(ok=False, error="missing or oversized 'code'"), 400
    settings = {}
    for name in SETTING_NAMES:
        value = payload.get(name, SETTING_DEFAULTS[name])
        if not isinstance(value, bool):
            return jsonify(ok=False, error=f"'{name}' must be true or false"), 400
        settings[name] = value
    architecture = payload.get("architecture", "64")
    if architecture not in ARCHITECTURES:
        return jsonify(ok=False, error="'architecture' must be \"32\" or \"64\""), 400
    settings["architecture"] = architecture
    input_method = payload.get("input", DEFAULT_INPUT_METHOD)
    if input_method not in INPUT_METHODS:
        return jsonify(ok=False, error="'input' must be one of: " + ", ".join(INPUT_METHODS)), 400
    settings["input"] = input_method

    if architecture == "32":
        supported, reason = check_32bit_support()
        if not supported:
            return jsonify(ok=False, error=f"32-bit programs are not available: {reason}"), 400
    try:
        compile_challenge(code, settings)
    except CompileError as e:
        return jsonify(ok=False, error=str(e)), 400
    # Only matters when the question wants ASLR off (enable-aslr="false"): with ASLR on there is nothing to disable.
    notice = None if settings["aslr"] or can_disable_aslr() else ASLR_NOTICE
    return jsonify(ok=True, path=CHALLENGE_BIN, notice=notice, **settings)


@sock.route("/term")
def term(ws):
    if not os.path.exists(CHALLENGE_BIN):
        ws.send("[challenge is not compiled yet; reload the page]\r\n")
        return

    # Initial size comes from the client's FitAddon measurement, passed as
    # query params when it opens the websocket (see pl-gdb-terminal.html).
    rows = _parse_dim(request.args.get("rows"), DEFAULT_ROWS, MAX_ROWS)
    cols = _parse_dim(request.args.get("cols"), DEFAULT_COLS, MAX_COLS)

    command = gdb_command()
    print("Starting:", command, f"({rows}x{cols})", flush=True)
    pid, fd = spawn_pty(command, rows, cols)
    try:
        while True:
            readable, _, _ = select.select([fd], [], [], 0.02)
            if readable:
                data = os.read(fd, 4096)
                if not data:
                    break  # gdb exited (e.g. the student typed `quit`)
                ws.send(data.decode("utf-8", "replace"))
            msg = ws.receive(timeout=0)
            if msg is not None:
                if isinstance(msg, (bytes, bytearray)):
                    # Binary frame = a resize control message, never a
                    # keystroke (term.onData only ever sends text frames).
                    try:
                        resize_payload = json.loads(msg.decode("utf-8"))
                    except Exception:
                        resize_payload = None
                    if isinstance(resize_payload, dict) and resize_payload.get("type") == "resize":
                        resize_pty(
                            fd, pid,
                            _parse_dim(resize_payload.get("rows"), rows, MAX_ROWS),
                            _parse_dim(resize_payload.get("cols"), cols, MAX_COLS),
                        )
                else:
                    os.write(fd, msg.encode("utf-8"))
    except Exception:
        pass  # client disconnected or gdb exited
    finally:
        try:
            os.killpg(pid, signal.SIGKILL)  # gdb and anything it started
        except Exception:
            try:
                os.kill(pid, signal.SIGKILL)
            except Exception:
                pass
        try:
            os.waitpid(pid, 0)
        except Exception:
            pass
        try:
            os.close(fd)
        except Exception:
            pass


if __name__ == "__main__":
    os.makedirs(HOME, exist_ok=True)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), threaded=True)