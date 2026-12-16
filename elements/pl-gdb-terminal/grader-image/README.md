# Egg Debugger autograder

The source of the external grader image used by the example question
`questions/SecurityExploit/gdb_pt2`. It is bundled in this repository so you can build and publish
your own copy. PrairieLearn does not read this folder (same as `workspace-image/`); it is only the
source for a Docker image.

What it uses from the repository:

    elements/pl-gdb-terminal/grader-image/Dockerfile   grader image source
    elements/pl-gdb-terminal/grader-image/run.py       the grader (entrypoint /grader/run.py)
    elements/pl-gdb-terminal/grader-image/selftest.py  checks run.py without an exploit
    questions/SecurityExploit/gdb_pt2/info.json        gradingMethod and externalGradingOptions
    questions/SecurityExploit/gdb_pt2/tests/vuln.c     the instructor's copy (must match ../vuln.c)

## Build and push (Docker Desktop running)

    cd <your course repository>
    docker login
    docker buildx build --platform linux/amd64 -t <dockerhub-user>/egg-grader:<tag> --push elements/pl-gdb-terminal/grader-image

The Docker Hub repository must be public. The example question's `externalGradingOptions.image` is
`sriyakalyan/egg-grader:v1`; replace it with your own image. After any change to the grader, push it
again (with a new tag if you want to control when questions pick it up) and update
`externalGradingOptions.image` to match.

Then: commit, push, PrairieLearn Sync page -> sync course -> Docker images -> sync your grader image.

## Knobs (env vars / top of run.py)
- GRADER_DISABLE_ASLR (default 1): run under `setarch -R`; falls back to ASLR on, with a note, if blocked.
- GRADER_CFLAGS, SHELL_DELAY, EGG_TIMEOUT, RUN_TIMEOUT.
