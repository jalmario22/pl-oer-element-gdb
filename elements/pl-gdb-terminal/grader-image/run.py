#!/usr/bin/env python3
"""PrairieLearn external grader for the "Egg Debugger" question.

Flow (all inside the grading container):
  1. Compile the instructor's vuln.c (never anything from the student).
  2. Run the student's egg.py as an unprivileged user; its stdout becomes the
     `telemetry` file.
  3. Put a fresh random secret in README, run `./vuln telemetry` as a second
     unprivileged user, and feed `cat README` to its stdin after a short wait.
  4. Full credit if the secret shows up in stdout/stderr (i.e. a shell ran).

PrairieLearn layout:
  /grade/student/egg.py     student submission (from pl-file-editor)
  /grade/tests/vuln.c       instructor copy of the vulnerable program
  /grade/results/results.json   what we write
"""
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time

GRADE = os.environ.get("GRADE_DIR", "/grade")
STUDENT_EGG = os.path.join(GRADE, "student", "egg.py")
VULN_SRC = os.path.join(GRADE, "tests", "vuln.c")
RESULTS = os.path.join(GRADE, "results", "results.json")

# Same flags as the workspace image: 32-bit, no PIE, no canary, exec stack.
# Overridable so the grader can be tested on a machine without 32-bit libs.
CFLAGS = os.environ.get(
    "GRADER_CFLAGS", "-m32 -g -O0 -no-pie -fno-stack-protector -z execstack"
).split()

# ASLR is OFF for this question: the target runs under `setarch -R`. If the
# host's container security profile blocks that (a preflight checks), we fall
# back to running with ASLR on and say so in the feedback. Set
# GRADER_DISABLE_ASLR=0 to never try.
DISABLE_ASLR = os.environ.get("GRADER_DISABLE_ASLR", "1") == "1"

# Unprivileged uids (created in the Dockerfile). egg.py and vuln run as
# different users so a leftover egg.py process cannot read README.
EGG_UID = int(os.environ.get("GRADER_EGG_UID", "1001"))
VULN_UID = int(os.environ.get("GRADER_VULN_UID", "1002"))
DROP = os.geteuid() == 0  # only drop privileges if we have any to drop

EGG_TIMEOUT = 10        # seconds for egg.py to produce its output
RUN_TIMEOUT = 20        # seconds for the whole vuln run
SHELL_DELAY = 1.0       # wait before sending `cat README` (let the shell start)
MAX_EGG_BYTES = 1 << 20  # 1 MiB cap on egg.py output


def finish(score, message, **extra):
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    out = {"succeeded": True, "score": float(score), "message": message}
    out.update(extra)
    with open(RESULTS, "w") as f:
        json.dump(out, f)
    sys.exit(0)


def fail(message, **extra):
    finish(0.0, message, **extra)


def userargs(uid):
    return dict(user=uid, group=uid, extra_groups=[]) if DROP else {}


def kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def tail(b, n=500):
    s = b.decode("latin1", "replace")
    return s[-n:]


def main():
    if not os.path.isfile(STUDENT_EGG):
        fail("egg.py was not found in your submission.")
    if not os.path.isfile(VULN_SRC):
        # Instructor misconfiguration, not the student's fault.
        os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
        with open(RESULTS, "w") as f:
            json.dump({"succeeded": False,
                       "message": "Grader error: tests/vuln.c is missing."}, f)
        sys.exit(0)

    work = tempfile.mkdtemp(prefix="egg-grade-")
    try:
        os.chmod(work, 0o755)

        # ---- 1. compile instructor's copy of vuln.c -----------------------
        vuln_bin = os.path.join(work, "vuln")
        cc = subprocess.run(["gcc", *CFLAGS, VULN_SRC, "-o", vuln_bin],
                            capture_output=True, text=True)
        if cc.returncode != 0:
            os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
            with open(RESULTS, "w") as f:
                json.dump({"succeeded": False,
                           "message": "Grader error: vuln.c failed to compile.",
                           "output": cc.stderr[-2000:]}, f)
            sys.exit(0)
        os.chmod(vuln_bin, 0o755)

        # ---- 2. run egg.py -> telemetry -----------------------------------
        # egg.py gets its own scratch dir; copy it there so permissions are ok.
        egg_dir = os.path.join(work, "egg")
        os.mkdir(egg_dir)
        egg_path = os.path.join(egg_dir, "egg.py")
        shutil.copyfile(STUDENT_EGG, egg_path)
        for p in (egg_dir, egg_path):
            os.chmod(p, 0o755)
        if DROP:
            os.chown(egg_dir, EGG_UID, EGG_UID)

        egg = subprocess.Popen(
            [sys.executable, "-I", egg_path],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=egg_dir, start_new_session=True,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"},
            **userargs(EGG_UID))
        try:
            egg_out, egg_err = egg.communicate(timeout=EGG_TIMEOUT)
        except subprocess.TimeoutExpired:
            kill_group(egg)
            egg.communicate()
            fail(f"egg.py did not finish within {EGG_TIMEOUT} seconds.")
        finally:
            kill_group(egg)  # no stragglers

        if egg.returncode != 0:
            fail("egg.py crashed.", output=tail(egg_err, 1500))
        if len(egg_out) > MAX_EGG_BYTES:
            fail("egg.py produced too much output.")

        # ---- 3. run vuln on the telemetry file ----------------------------
        run_dir = os.path.join(work, "run")
        os.mkdir(run_dir)
        os.chmod(run_dir, 0o755)
        if DROP:
            os.chown(run_dir, VULN_UID, VULN_UID)

        telemetry = os.path.join(run_dir, "telemetry")
        with open(telemetry, "wb") as f:
            f.write(egg_out)
        os.chmod(telemetry, 0o644)

        secret = secrets.token_hex(16)
        readme = os.path.join(run_dir, "README")
        with open(readme, "w") as f:
            f.write(secret + "\n")
        os.chmod(readme, 0o644)

        cmd = [vuln_bin, "telemetry"]
        aslr_note = ""
        if DISABLE_ASLR:
            pre = subprocess.run(["setarch", "-R", "true"],
                                 capture_output=True)
            if pre.returncode == 0:
                cmd = ["setarch", "-R", *cmd]
            else:
                aslr_note = ("\n[grader note: could not disable ASLR on this "
                             "host; ran with ASLR on. Tell course staff.]")

        vuln = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=run_dir, start_new_session=True,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": run_dir},
            **userargs(VULN_UID))
        try:
            time.sleep(SHELL_DELAY)  # let any shell start before we type
            out, err = vuln.communicate(b"cat README\nexit\n",
                                        timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            kill_group(vuln)
            out, err = vuln.communicate()
        finally:
            kill_group(vuln)

        s = secret.encode()
        if s in out or s in err:
            finish(1.0, "Success! Your egg.py spawned a shell and read README.")
        fail("Your egg.py did not spawn a shell that could read README. "
             "Stack addresses outside gdb can differ slightly from inside it.",
             output=f"Program exit status: {vuln.returncode}\n"
                    f"stdout: {tail(out, 300)!r}\nstderr: {tail(err, 300)!r}"
                    + aslr_note)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
