# pl-gdb-terminal

This element was developed by Sriya Kalyan, Joshua Almario, and Esha Telang from UC Berkeley. The project was advised by Dan Garcia, Josh Grossman, and Armando Fox. Please carefully test the element and understand its features and limitations before deploying it in a course. It is provided as-is and not officially maintained by PrairieLearn, so we can only provide limited support for any issues you encounter!

[View our Poster](poster.pdf)
[View our Presentation](https://docs.google.com/presentation/d/1Wd6G71bNSHghDe-tdGOGp-85-7PSgdcErwXph83bh5Y/edit?slide=id.p#slide=id.p)

[Sample Workspace Docker Image](https://hub.docker.com/r/jalmario22/pl-gdb-workspace)
[Sample Grader Docker Image](https://hub.docker.com/r/sriyakalyan/egg-grader)

A PrairieLearn element that puts a **gdb terminal inside a question page**, so students can debug and
exploit a small C program without installing anything. Each student gets their own isolated
environment, and you choose which memory-safety protections the program is built with.

It is designed for memory-safety and binary-exploitation exercises (stack smashing, shellcode,
canaries, ASLR), but it works for any question where students should step through a C program in gdb.
A question can use either **64-bit or 32-bit** programs, chosen with one attribute.

## What students see

- A terminal running gdb, already attached to your program, on the question page.
- An editor (`pl-file-editor`) for their exploit or input script, `egg.py`, with a **Sync** button
  that copies it into their environment. It is also synced automatically when the terminal connects.
- Typical use inside gdb: Sync, then just `run`. gdb starts your program with the output of `egg.py`, delivered
  the way you chose (see [How students pass input](#how-students-pass-input)).

To keep students on task, gdb's `shell`, `pipe`, `edit`, `make`, `source`, `file` and `exec-file`
commands are disabled, and gdb ignores all user and system init files. This is a guard, not a security
boundary: while the image starts programs through a shell (`GDB_RUN_USES_SHELL=1`, the default), gdb's `!`
shortcut still reaches a shell. See [Security notes](#security-notes).

# NOTICE

The following notice may appear for students using this gdb element:

```
Could not start your environment in the background: the browser did not allow the workspace page to load in the background.
Use "Open workspace in a new tab" above to open the workspace page directly."
```

The student may click on "Open workspace in a new tab" to open a new tab and spin up the container manually. Once the following message shows up, the student is free to close the additional tab and resume using the gdb debugger.

```
pl-gdb-terminal workspace backend is running, please close this tab and return to your original tab.
```

## Adding a new question (the common case)

The element and the Docker image are shared across every question. If both are already set up in
your course (they almost certainly are, if you're reading this to add a question rather than the
element itself), you never touch `elements/pl-gdb-terminal/` or `workspace-image/` — you only
create a new question folder with **five files**. No image rebuild, no push, no Docker.

1. **Create the folder** (any path under `questions/`), for example `questions/SecurityExploit/my_question/`.

2. **`vuln.c`** — the program students will debug. Write it like any other C file; it is sent to the
   student's container and compiled there. Keep it free of anything secret (no solutions, no flags):
   students can read it.

3. **`egg.py`** — the starter file students edit. At minimum it needs the stdout line below; everything
   else is yours to provide as a head start (a `SHELLCODE` stub, a partially-built payload, hints as
   comments):

   ```python
   #!/usr/bin/env python3
   import sys
   sys.stdout.reconfigure(encoding='latin1')  # required: lets print() emit raw bytes

   ### YOUR CODE HERE ###
   ```

4. **`server.py`** — makes `vuln.c`'s contents available to `question.html` as `{{params.vuln_source}}`.
   This is boilerplate; copy it as-is:

   ```python
   import os

   def generate(data):
       path = os.path.join(os.path.dirname(__file__), "vuln.c")
       with open(path, "r", encoding="utf-8") as f:
           data["params"]["vuln_source"] = f.read()
   ```

5. **`question.html`** — copy this skeleton and fill in the two spots marked below. The `<pl-gdb-terminal>`
   attributes (architecture, ASLR, canary, NX) are explained in full under [Element attributes](#element-attributes) —
   leave any of them out to take their default. The terminal starts the student's environment by itself, so the page needs no `<pl-workspace>` button.

   ```html
   <p class="lead">
       <!-- One or two sentences: what the program does, what the student needs to find. -->
   </p>

   <div class="card mb-4">
       <div class="card-header bg-light"><strong>1. Read the source</strong> (<code>vuln.c</code>)</div>
       <div class="card-body bg-light p-0">
           <pre class="mb-0 p-3" style="background-color:#f8f9fa;font-size:13px;"><code class="language-c">{{params.vuln_source}}</code></pre>
       </div>
   </div>

   <div class="card mb-4">
       <div class="card-header bg-secondary text-white"><strong>2. Write, sync, and run</strong></div>
       <div class="card-body">
           <ol class="mb-0">
               <li class="mb-2">Write your exploit in <code>egg.py</code> below.</li>
               <li class="mb-2">Click <strong>Sync</strong> (red = unsaved changes). This saves <code>egg.py</code> and checks that it runs. (With the default <code>input-method</code> it also regenerates your exploit file.)</li>
               <li class="mb-2">The terminal below starts by itself (the first start can take a few minutes). In it, set a breakpoint and type <code>run</code> &mdash; no arguments needed.</li>
               <li>Edited again? Sync, then <code>run</code> again in the same gdb session.</li>
           </ol>
       </div>
   </div>

   <div class="card mb-4">
       <div class="card-header bg-secondary text-white"><strong>3. Your exploit</strong> (<code>egg.py</code>)</div>
       <div class="card-body">
           <pl-file-editor file-name="egg.py" source-file-name="egg.py" ace-mode="ace/mode/python" min-lines="15"></pl-file-editor>
       </div>
   </div>

   <div>
       <h4 class="mb-3">4. Debug</h4>
       <!-- add architecture="32", enable-aslr="false", etc. to the tag below if this question needs them -->
       <pl-gdb-terminal vulnerable-source-file="vuln.c" autostart-iframe="true"></pl-gdb-terminal>
   </div>
   ```

6. **`info.json`** — same shape as any other question, plus `workspaceOptions`. Point `image` at the
   `latest` tag of the workspace image you published (see [Installation](#1-build-and-publish-the-workspace-image)):

   ```json
   {
     "uuid": "<a new UUID>",
     "title": "<question title>",
     "topic": "<topic>",
     "type": "v3",
     "singleVariant": true,
     "workspaceOptions": {
       "image": "<dockerhub-user>/pl-gdb-workspace:latest",
       "syncIgnore": [".challenge/"]
     }
   }
   ```

   (`port`/`home` don't need to be repeated here — the image's own `LABEL`s already tell PrairieLearn
   those.)

7. **Sync the course.** That's it — no Docker image step for a new question, only for changes under
   `workspace-image/` (see [Customizing](#customizing)).

## How it works

```
question page (this element)  --same origin-->  /pl/workspace/<id>/container/  -->  workspace container
   xterm.js + egg.py editor                      (proxied by PrairieLearn)             small server + gdb
```

The element uses PrairieLearn's **workspace** feature as its backend. PrairieLearn starts one container
per student and question from a Docker image that you publish (source included in this directory),
proxies it on the PrairieLearn site, and handles login and cleanup. The question page talks to that
container directly, so there is no separate server for you to host.

## Requirements

- A PrairieLearn instance with workspaces enabled (hosted PrairieLearn deployments normally have this).
- A Docker Hub account (the workspace image is pulled from Docker Hub) and Docker on your computer to
  build the image.
- Permission to add an element to your course repository (`elements/`).
- For grading: an external grader. An example one is bundled in `grader-image/` (see [Grading](#grading)).

## Testing locally

You need this repository, Docker, and PrairieLearn running locally with external grading and workspaces
enabled (including the Docker socket mount). The images named in each question's
`info.json` must be available to your local Docker, and may not be downloaded automatically. Build or pull them
as shown below.

**Building from this repository:** `workspace-image/` and `grader-image/` hold the source for both images.
If PrairieLearn reports that an image is missing, run this from the element's folder
(`elements/pl-gdb-terminal/` in a course):

```bash
(cd workspace-image && ./build_and_smoke_test.sh jalmario22/pl-gdb-workspace:latest)
docker build --platform linux/amd64 -t sriyakalyan/egg-grader:v1 grader-image
```

The tags must match the image names in the question's `info.json`. Rebuild after either folder changes.

**Using the published images instead:** pull them before opening a question.

```bash
docker pull jalmario22/pl-gdb-workspace:latest
docker pull sriyakalyan/egg-grader:v1
```

**Apple Silicon and other ARM machines:** the example grader has no ARM build, so pull it first:

```bash
docker pull --platform linux/amd64 sriyakalyan/egg-grader:v1
```

Do not use an amd64 **workspace** image to test gdb on Apple Silicon: gdb cannot trace programs under
emulation. Build it natively with the first command above. A native build debugs ARM programs and has no
32-bit support, so test x86 or 32-bit exploits on an x86-64 machine. See [Building the image](#building-the-image).

**After changing the grader,** rebuild it by following `grader-image/README.md`. Publish it under a new tag and
update `externalGradingOptions.image`, so nobody runs a stale cached copy.

## Installation

The "Build and publish" step is only for if you wish to use your own workspace or grader image. The sample question includes default workspace and grader images.

### 1. Build and publish the workspace image

Continue with this step if you wish to use your own workspace/grader image. Otherwise, continue to step 2. The sample question includes default workspace and grader images.

The image source is in `workspace-image/`. From that folder:

```bash
./build_and_smoke_test.sh <dockerhub-user>/pl-gdb-workspace:latest
docker login
docker push <dockerhub-user>/pl-gdb-workspace:latest
```

- The Docker Hub repository must be **public**.
- Use the `latest` tag, as the example question does. After you push a changed image, sync it again on the
  **Sync** page (see below) so PrairieLearn picks it up.
- **Apple Silicon Macs:** the image you publish must be an x86-64 (amd64) image, because PrairieLearn's
  servers are x86-64. That needs working emulation, an x86-64 machine, or CI; see
  [Building the image](#building-the-image) below.
- Then, in your course's **Sync** page, find the image under **Docker images** and click **Sync**
  (needed on hosted PrairieLearn so its servers pick the image up).

The smoke test builds the image, starts it the way PrairieLearn does (as user 1001 on port 5000), then
compiles, **runs and traces with gdb** a sample program as 64-bit and as 32-bit. 64-bit must work. If 32-bit does not, it
prints a warning explaining why (see [32-bit](#32-bit-and-64-bit-programs)). It does not need PrairieLearn.

### Building the image

Which build do you need?

| Goal | How | Notes |
| --- | --- | --- |
| Try the terminal and page on an Apple Silicon Mac | `./build_and_smoke_test.sh <image:tag>` (no `PLATFORM`) | Native arm64 build: gdb works, but you debug ARM programs, and 32-bit is unavailable. |
| Publish for PrairieLearn (x86-64 servers) | Build on an x86-64 machine, in CI, or with emulation: `PLATFORM=linux/amd64 BUILD_ONLY=1 ./build_and_smoke_test.sh <image:tag>`, then `docker push` | `BUILD_ONLY=1` skips the run-time checks, which cannot pass under emulation (gdb cannot trace there). |
| Publish for both architectures | `docker buildx build --platform linux/amd64,linux/arm64 -t <image:tag> --push .` | The non-native half is built under emulation. |
| Run the full smoke test including 32-bit and gdb | `./build_and_smoke_test.sh <image:tag>` on an x86-64 Linux machine | The only place the 32-bit and gdb checks are meaningful for the production image. |

**Emulation on Apple Silicon.** Building an amd64 image runs every build step as x86-64 code. If emulation is
not working, the first step fails with `exec /bin/sh: exec format error`, and the script now says so before it
starts. To turn it on: install Rosetta (`softwareupdate --install-rosetta --agree-to-license`), then in Docker
Desktop enable "Use Rosetta for x86_64/amd64 emulation on Apple Silicon" (Settings, General) and restart it.
The setting's name and location can differ between Docker Desktop versions. Check it with
`docker run --rm --platform linux/amd64 alpine:3 uname -m`, which should print `x86_64`.

**Building in CI instead.** If you cannot get emulation working, or do not want to build on your own machine,
`workspace-image/ci/build-image.yml.example` is a GitHub Actions workflow that builds and pushes the image on
GitHub's x86-64 servers. Its header lists the steps (copy it to `.github/workflows/` in your course repository,
add two Docker Hub secrets, run it with the tag `latest`). It has not been tested.

### 2. Add the element to your course

Copy this whole directory into your course repository as `elements/pl-gdb-terminal/`, commit, push and
sync the course.

Optional: run `scripts/vendor_xterm.sh` first (needs internet) and commit the three files it creates in
`clientFilesElement/` (the terminal library, its stylesheet and its auto-resize add-on). The page then serves the terminal library itself instead of loading it from
`cdn.jsdelivr.net`.

**Vendor the files if your site might block `cdn.jsdelivr.net`** (a strict security policy, a school network or
an ad blocker). Commit all three files: files that are missing are loaded from the CDN one by one, so vendoring only
some of them leaves the page depending on the CDN.

### 3. Create a question

See [Adding a new question](#adding-a-new-question-the-common-case) above — once the image is published
and the element is in the course repo (steps 1 and 2 above), every question after that only needs its
own folder; nothing here needs repeating.

## Element attributes

All attributes are optional.

| Attribute | Default | Meaning |
| --- | --- | --- |
| `vulnerable-source-file` | `vuln.c` | C source file in the question directory that students debug. |
| `input-method` | `file` | How `egg.py`'s output reaches the program when a student types `run`: `file` (the program gets the **name of a file** holding the output as `argv[1]`), `argument` (the output itself as `argv[1]`), `stdin` (on standard input) or `none` (nothing is passed). See [How students pass input](#how-students-pass-input). |
| `architecture` | `64` | `32` or `64`: build the program as 32-bit x86 or as 64-bit. |
| `enable-aslr` | `true` | Address-space randomization **on** while the program runs in gdb. Set `enable-aslr="false"` to turn it off. |
| `enable-canary` | `false` | Build the program with stack canaries. |
| `enable-non-exec-pages` | `false` | Build the program with a non-executable stack (NX). |
| `autostart-iframe` | `true` | Start the workspace in the background, inside the page, so students do not have to open a second tab. Set `false` to turn this off: the terminal then shows the **Open workspace in a new tab** link at once, and students start the workspace from that page. |
| `fallback-seconds` | `15` | How many seconds to wait for the background start before showing an "Open workspace in a new tab" link (0 to 600; `0` shows it at once). The link also appears immediately if the background start visibly fails. |

### Protections

**ASLR is on by default.** Canary and non-executable stack are off by default. Each protection is set
independently, and each takes `"true"` or `"false"`. A question that sets no attributes has ASLR on, no
canary and an executable stack.

| Attribute | Default | `true` | `false` |
| --- | --- | --- | --- |
| `enable-aslr` | `true` | ASLR stays on; stack and library addresses change between runs. | gdb asks the system to disable ASLR, so stack and library addresses are the same on every run. **This only works if the platform allows it** (see below). |
| `enable-canary` | `false` | Compiled with `-fstack-protector-all`: every function gets a canary. | Compiled with `-fno-stack-protector`. |
| `enable-non-exec-pages` | `false` | Stack is not executable (`-z noexecstack`); injected shellcode will fault. | Stack is executable (`-z execstack`), so shellcode on the stack runs. |

The program is always built with `-g -O0 -no-pie`, so its own code and data addresses are fixed
whatever ASLR does. Canary and NX are properties of the compiled binary; ASLR is applied when gdb
starts the program. Changing any attribute takes effect the next time a student opens the question.

Example: a return-to-libc question with NX and ASLR on, canary off (ASLR is on by default, so it need not be written):

```html
<pl-gdb-terminal vulnerable-source-file="vuln.c" enable-non-exec-pages="true"></pl-gdb-terminal>
```

Example: the classic stack-smashing exercise, with every protection off:

```html
<pl-gdb-terminal vulnerable-source-file="vuln.c" enable-aslr="false"></pl-gdb-terminal>
```

#### When ASLR cannot be switched off

gdb turns ASLR off with the Linux `personality` system call. Docker's default security profile refuses that
call, and the platform that runs the container (not this element) chooses the profile. On such a platform
the program runs with ASLR **on** even when the question says it is off. Only stack and library addresses
move: the program is built `-no-pie`, so its own code, data and symbol addresses stay fixed.

When a question asks for ASLR to be off and the platform will not allow it, the terminal prints a yellow
note before gdb starts, and gdb itself may print `Error disabling address space randomization`. Questions
that leave ASLR on (the default) never see the note.

Check your own site: open the question in a real workspace, run the program twice and compare a stack
address (for example `$sp` at a breakpoint). If it changes, ASLR cannot be turned off there. Then either:

- **Ask your PrairieLearn administrators** whether workspace containers can use a security profile that
  allows the `personality` call. This is the only way to get fixed stack addresses back.
- **Design the question around randomization.** Use what stays fixed (a `jmp esp` gadget, a function the
  student must reach, PLT/GOT entries), have the program deliberately print an address, or leave
  ASLR on (the default) and teach with ASLR on.

### 32-bit and 64-bit programs

`architecture="64"` (the default) builds the program natively. `architecture="32"` builds it as a 32-bit
x86 program (`-m32`) and debugs it in gdb. The protections above work the same way for both.

```html
<pl-gdb-terminal vulnerable-source-file="vuln.c" architecture="32"></pl-gdb-terminal>
```

What 32-bit needs, and what to check:

- **The image must be built on amd64.** It includes the 32-bit compiler libraries only there. Build with
  `PLATFORM=linux/amd64` on an Apple Silicon Mac.
- **The Docker host must allow 32-bit programs.** A normal x86-64 Linux kernel does, without any emulation.
  Some hardened kernels turn it off. Under the x86-64 emulation that Docker Desktop uses on Apple Silicon,
  gdb cannot trace programs at all (no `ptrace` support), so debugging x86 programs there does not work.
  The smoke test checks that gdb can trace 64-bit and 32-bit programs on your local Docker. For your
  PrairieLearn site, ask your administrators, or open a 32-bit question in a real workspace.
- **If either condition fails**, the terminal does not start gdb. It prints a message that says which one:
  the image has no 32-bit support, or the host cannot run 32-bit programs. Nothing else breaks, and
  64-bit questions keep working.
- **Your exploit changes too.** In a 32-bit question `egg.py` builds 4-byte addresses, and the stack
  layout and calling convention differ from 64-bit.

## How students pass input

Students write their payload in `egg.py`, click **Sync**, and type **`run`**. That is all: gdb starts the
program that this question is built around (the compiled `vuln.c`) with **whatever `egg.py` writes to
standard output** as its input. After editing `egg.py` students click **Sync** and `run` again in the same gdb
session. With `argument` and `stdin`, the terminal prints a one-line reminder of how the input is delivered.

You choose how the program receives the input with `input-method`:

| `input-method` | What a plain `run` does | Use it when the program... |
| --- | --- | --- |
| `file` (default) | Starts the program with the **name of a file** as `argv[1]`. Sync stores `egg.py`'s output in that file. | opens the file whose name is in `argv[1]`, for example `fopen(argv[1], "r")`. This is the `./egg > navigation; invoke telemetry navigation` pattern. |
| `argument` | Starts the program with `egg.py`'s output as its first argument, `argv[1]`. | reads `argv[1]`, for example `strcpy(buf, argv[1])`. |
| `stdin` | Starts the program with `egg.py`'s output on its standard input. | reads with `gets`, `scanf`, `read`, `fgets`, and so on. |
| `none` | Passes nothing: `run` starts the program with no input. Students type any arguments themselves. | needs something else, such as several arguments. |

```html
<pl-gdb-terminal vulnerable-source-file="vuln.c" input-method="stdin"></pl-gdb-terminal>
```

Choose the method that matches how `vuln.c` reads its input. If they do not match, the program usually
exits at once with a non-zero status (gdb shows `exited with code 01`) because it saw no input where it
expected some.

### A note you can paste into the question text

> Write your exploit in `egg.py`. Whatever it writes to standard output is the input to the program. Click
> **Sync**, then type `run` in gdb. After every change to `egg.py`, Sync again and `run` again.

(For `input-method="file"` you may want to add that the program receives the *name of a file* holding that
output, not the output itself.)

### Writing `egg.py`

`egg.py` must write **bytes** to standard output:

```python
import sys
from struct import pack

payload = b"A" * 64 + pack("<I", 0xdeadbeef)   # <I: 4-byte little-endian address (32-bit); use <Q for 64-bit
sys.stdout.buffer.write(payload)
```

With `file` the output is stored as it is: any byte, including NUL, and any length. With `argument` and
`stdin` the shell passes the output on, and the rules differ:

| | `argument` | `stdin` |
| --- | --- | --- |
| Bytes above `0x7f`, spaces, `*` and other special characters | Pass through unchanged. | Pass through unchanged. |
| A NUL byte (`\x00`) | **Cannot be used.** The shell silently drops it, which shifts everything after it. | Passes through unchanged. |
| A trailing newline | Removed. | Kept. |
| Size | About 128 KB at most. | No small limit. |

- Use `sys.stdout.buffer.write(...)`, never `print(...)`, for binary data. Python's `print` re-encodes
  text as UTF-8, so a byte such as `0xde` is sent as two bytes (`c3 9e`).
- A Python error in `egg.py` is reported next to the Sync button when Sync runs `egg.py` (every method except
  `none`). With `argument` and `stdin`, `egg.py` also runs again at each `run`, and an error there is printed in the
  terminal and the program receives no input, which can look like the program rejecting its input. Read the
  lines above gdb's `exited with code` message.
- Environment variables are not supported as an input channel here.

### Under the hood

With `file`, **Sync** runs `egg.py` and saves its output as `/home/student/.challenge/payload`, and gdb is
started with that path as the program's argument, so a plain `run` needs no shell and no setting. With
`argument` and `stdin`, Sync only runs `egg.py` once to report errors, and the backend gives gdb one setting at
startup so a plain `run` uses it. gdb passes it to the shell, which runs `egg.py` at every `run`:

| `input-method` | gdb setting (`/home/student/egg.py` is where Sync puts the file) |
| --- | --- |
| `file` | none; gdb is started as `gdb --args vuln /home/student/.challenge/payload` |
| `argument` | `set args "$(python3 /home/student/egg.py)"` |
| `stdin` | `set args $(python3 /home/student/egg.py > /home/student/.challenge/input.bin) < /home/student/.challenge/input.bin` |

In `stdin` mode the shell expands the `$(...)` first, which runs `egg.py`, saves its output and expands to
nothing, and then opens the saved file as the program's standard input. This avoids needing gdb's blocked
`shell` command.

Students can see the current arguments with `show args`. If they type explicit arguments (`run something`), gdb
uses those, and remembers them for later plain `run` commands. To go back to the default they can reload the
page, or type the setting from the table with `set args`.

`argument` and `stdin` need the shell that gdb starts programs with, which the image turns on with
`GDB_RUN_USES_SHELL=1` (set in the `Dockerfile`). If you turn it off, those two methods pass nothing; `file`
and `none` are unaffected. A course that only uses `file` can therefore turn the shell off and close gdb's `!`
shortcut (see [Security notes](#security-notes)).

## How a student's session starts

Students do not click anything to start the environment, and `question.html` needs no `<pl-workspace>`
button. PrairieLearn starts a workspace when its workspace page is opened: the page itself sends the
start request. The element opens that page for the student in an **invisible frame**, so no browser tab
is needed.

1. The page loads and the element starts the workspace in the background.
2. PrairieLearn starts the student's container. The first start can take a few minutes while the image is
   pulled onto a server; the terminal says so.
3. The terminal then connects by itself: it compiles `vuln.c`, starts gdb and syncs `egg.py`.

**If the background start does not work**, the student is never left guessing:

- If the browser or PrairieLearn prevents the background page from loading, or PrairieLearn reports an error
  (for example `No workspace host is available`), the terminal prints the reason within a couple of seconds
  and an **Open workspace in a new tab** link appears above the terminal.
- If it is only slow, the same link appears after `fallback-seconds` (15 by default).
- The link opens the workspace page in a tab, where PrairieLearn's own **Reboot** button is available.

Set `autostart-iframe="false"` to turn the background start off. The terminal then shows the
**Open workspace in a new tab** link at once; students start the workspace from that page, and the terminal
connects once the container is up.

If you add a `<pl-workspace>` button anyway, it opens the workspace page in a new tab, except while the
background start is running: then clicking it does nothing visible, because the start is already under way.

## Grading

The workspace is only the student's debugging environment. Grade the submission the way you would
any other file upload:

- Keep `pl-file-editor` for `egg.py` and use PrairieLearn's external grader (or any other grading
  method you already use) to run the student's `egg.py` against **your own copy** of the program.
- Do not rely on files inside the workspace container for grading. Students can edit anything in
  their container, including the compiled program.
- If you would rather grade files from the workspace, list them in `workspaceOptions.gradedFiles` and
  remove `pl-file-editor`, so there is a single source for each file.

### Example grader image (bundled)

The source of the external grader used by the example question `questions/SecurityExploit/gdb_pt2` is in
`grader-image/`. It runs entirely inside the grading container:

1. It compiles the instructor's copy of the program, `tests/vuln.c` in the question folder (keep it identical to
   `vuln.c`), never anything from the student.
2. It runs the student's `egg.py` as an unprivileged user; its output becomes the file `telemetry`.
3. It puts a fresh random secret in a file `README`, runs `./vuln telemetry` as a second unprivileged user and
   sends `cat README` to its standard input.
4. The student gets full credit if the secret appears in the output, meaning their exploit opened a shell.

Build and publish it as described in `grader-image/README.md`, then set `gradingMethod` to `External` and
`externalGradingOptions` (`image`, `"entrypoint": ["/grader/run.py"]`, `timeout`) in the question's `info.json`,
as the example question does. The example points at `sriyakalyan/egg-grader:v1`; replace that with your own
image. The grader is written for that one question: it compiles with fixed 32-bit flags (no canary, executable
stack, ASLR off) and does not read the `<pl-gdb-terminal>` attributes. For another question, adapt `run.py` or
set `GRADER_CFLAGS`.

## Customizing

| To change | Edit | Then |
| --- | --- | --- |
| Which gdb commands are blocked, or gdb settings | `workspace-image/gdb/*.gdb` (loaded in name order) | Rebuild and push the image, then sync it again. |
| Compiler flags or the set of protections | `cflags()` in `workspace-image/server.py` | Rebuild and push the image. |
| Allow `run < file` and `$(...)` or disable them | `GDB_RUN_USES_SHELL` in the `Dockerfile` (`1` = shell, needed for the `argument` and `stdin` input methods) | Rebuild and push the image. |
| 32-bit support | The `gcc-multilib` step in the `Dockerfile` | Rebuild and push the image. |
| How `run` passes input to the program | `input_commands()` and `gdb_command()` in `workspace-image/server.py` | Rebuild and push the image. |
| The program students debug | `vuln.c` in the question directory | Sync the course. |

After pushing the rebuilt image, sync the **Docker images** entry again. Questions keep pointing at the
`latest` tag, so their `workspaceOptions.image` does not change.

## Troubleshooting

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| `No workspace host is available...` | PrairieLearn's workspace host is not running. This happens when running PrairieLearn locally without workspace support. | Hosted sites: contact your PrairieLearn administrators. Local: start PrairieLearn with the Docker socket and jobs directory options from PrairieLearn's "Running locally" documentation. |
| `Error joining workspace: Incorrect rowCount: 0` | The page points at a workspace that PrairieLearn does not have, most often a stale tab or workspace page left open after PrairieLearn's database was reset or the question was re-created. | Close old workspace tabs and open the question again from the question list (a new variant gets a new workspace). The element and image are not involved. |
| The terminal prints `PrairieLearn reported: Error! ...` | The background workspace page hit the same error you would see in the workspace tab. | Read the message (for example `No workspace host is available` or an image problem) and fix that. Use the new-tab link to reach PrairieLearn's **Reboot** button. |
| The terminal says the background start could not be done, and shows the new-tab link at once | The browser blocked the workspace page from loading in a frame, or it redirected (for example to a login page). | Use the new-tab link. If it happens for every student, this site does not allow the background start; set `autostart-iframe="false"` so students go straight to the new-tab flow. |
| The terminal card shows an amber message: `The terminal could not start because a required file did not load` | `xterm.js` (or its stylesheet) could not be fetched: the CDN is blocked or unreachable, or the vendored file is missing. The message names the file. | Reload; if it persists, vendor the files (see above) and commit all three, or ask your administrators whether `cdn.jsdelivr.net` is allowed. |
| Yellow line `Automatic resizing is unavailable: xterm-addon-fit.js did not load` | The auto-resize add-on could not be fetched. The terminal works, at a fixed size. | Vendor all three files so the page no longer depends on the CDN. |
| The card is blank and the badge stays on `Connecting...` | The page script stopped before anything was drawn. With the current version this should now show a message instead, so a blank card usually means an older copy of the element is still deployed (or cached in the browser). | Check that the synced element is the current one and reload with the cache bypassed. Open the browser console (F12) and look for a red error or a blocked-file message. |
| Red `Something went wrong starting the terminal: ...` | An unexpected error while connecting (for example the browser refused to open the websocket). | Reload. If it repeats, send the text and the browser console output to whoever maintains the element. |
| Terminal stays on "Waiting for workspace..." | Container still starting, image not found, or the workspace page errored. | Wait a few minutes. If nothing changes, open the workspace with the **Open workspace in a new tab** link above the terminal and use **Reboot** there. Check the image name and tag, that the repository is public, and that you synced it. |
| `exec /bin/sh: exec format error` during `docker build` | You asked for an image for another architecture (`PLATFORM=linux/amd64` on an Apple Silicon Mac) and Docker's emulation is not working. | See [Building the image](#building-the-image): enable Rosetta emulation, or build on an x86-64 machine or in CI. |
| `32-bit programs are not available: this workspace image was built without 32-bit support` | The image was built on a non-amd64 machine, so the 32-bit libraries were not installed. | Rebuild on amd64, or with `PLATFORM=linux/amd64`, push the image again and sync it. |
| `32-bit programs are not available: this Docker host cannot run 32-bit programs` | The server's kernel or emulation does not run 32-bit x86 programs. | Ask your administrators whether 32-bit execution is enabled, or use `architecture="64"`. |
| gdb shows `exited with code 01` as soon as students type `run`, or the program reports it cannot open its input | The program rejected its input or saw none: `input-method` does not match how `vuln.c` reads input (a program that opens a file needs `file`; one that reads `argv[1]` as data needs `argument`), or `egg.py` failed or wrote nothing. | Compare `input-method` with `vuln.c`. Read the terminal output above the exit message for a Python error. Check `show args`. |
| `Challenge failed to compile` | Error in `vuln.c`. | The compiler output is shown in the terminal; fix the source. |
| `Couldn't get registers: Input/output error` (or another `ptrace` error) when the program starts | gdb cannot trace programs. Typical on Apple Silicon Macs with an amd64 image: the x86-64 emulation Docker Desktop uses does not support `ptrace`. It should not happen on real x86-64 Linux servers. | Test locally with a native build (no `PLATFORM`; runs ARM programs) or on an x86-64 Linux machine or your PrairieLearn site. `build_and_smoke_test.sh` reports this. |
| `Error disabling address space randomization` in gdb, or a yellow note about ASLR | The platform's container security settings block the system call gdb uses to switch ASLR off. | See [When ASLR cannot be switched off](#when-aslr-cannot-be-switched-off): confirm on your site, then ask your administrators or design the question around randomization. |
| `[Thread debugging using libthread_db enabled]` and `Using host libthread_db library ...` | Routine gdb information, printed on every start. | Nothing to do. |
| Terminal says `[disconnected from your workspace]` | The workspace was stopped or rebooted. | Reload the page; the terminal reconnects once the workspace is running again (use the new-tab link and **Reboot** if it does not). |

## Security notes

- Every student has their own container, and PrairieLearn authenticates requests to it. A student can
  break their own environment (rebooting fixes it) but not another student's.
- Students can read everything in the image and in their home directory. Never put solutions, flags
  or grader secrets there.
- The program source is sent from the page and compiled inside the student's own container, so a
  student could compile something else in their container. That only affects their own environment.
- While the image starts programs through a shell (`GDB_RUN_USES_SHELL=1`, which the `argument` and `stdin`
  input methods need), gdb's `!` shortcut can still reach a shell. Treat the blocked commands as a guard to
  keep students on task, not as a boundary: the container itself is the boundary. A course that only uses
  `input-method="file"` or `"none"` can set `GDB_RUN_USES_SHELL=0` in the `Dockerfile` and rebuild to close it.
- gdb and the student's `egg.py` run as the same user as the container's small server. Students can
  stop that server; **Reboot** restores it.

## Directory layout and development

| Path | Purpose |
| --- | --- |
| `info.json`, `pl-gdb-terminal.py`, `pl-gdb-terminal.html` | The element. |
| `clientFilesElement/` | Optional vendored terminal library (this folder is served to students; add nothing else). |
| `workspace-image/` | Source of the Docker image: `Dockerfile`, `server.py`, `launcher.py`, `gdb/`, `smoke-test/`, `ci/` (example build workflow). PrairieLearn does not read this folder. |
| `scripts/vendor_xterm.sh` | Downloads the terminal library and its auto-resize add-on into `clientFilesElement/`. |
| `grader-image/` | Source of the bundled example external grader image (`Dockerfile`, `run.py`, `selftest.py`); see its own `README.md`. PrairieLearn does not read this folder. |

The image cannot be built from the course repository by PrairieLearn; it must be built from
`workspace-image/` and pushed to Docker Hub.

Checked during development: the ASLR probe and the note (including that probing does not change the server's
own process), the page's start-up logic (background start, failure detection, fallback timing,
click handling) against a simulated page, the backend's compile and protection logic (canary and NX verified on the
resulting binaries), the architecture selection, validation and error reporting (including the "image has
no 32-bit support" case, for real), the element's rendering, and the page script's syntax. For input handling: all four
`input-method` values through the backend's own endpoints (what Sync writes, which gdb command line and `set args`
each method produces, validation, and the default), the `set args` strings run through the same shell gdb uses for
`argument` and `stdin` (spaces, `*`, high bytes and a trailing newline), and the element's choice between vendored and
CDN files. **Not exercised:** whether PrairieLearn's real workspace page starts the container when loaded in the invisible
frame, a real browser (the page script was run against a simulated page, including with the terminal library and the
resize add-on withheld), gdb's own handling of `set args` and `echo` (gdb was not available), compiling and running an actual 32-bit
program (the development environment had no 32-bit libraries), debugging a 32-bit program in gdb, the Docker build
(including the 32-bit package list in the `Dockerfile`), the terminal's auto-resize, gdb's ASLR setting on a real host,
the CI workflow, and the full flow inside PrairieLearn. Run `build_and_smoke_test.sh` on an x86-64 machine and open a
32-bit question before relying on it.