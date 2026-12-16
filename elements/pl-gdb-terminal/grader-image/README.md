# Egg Debugger autograder

Repo layout (mirrors your course repo; copy these into it):

    elements/pl-gdb-terminal/grader-image/Dockerfile   NEW  (grader image source)
    elements/pl-gdb-terminal/grader-image/run.py       NEW  (the grader)
    questions/SecurityExploit/gdb_pt2/info.json        REPLACE
    questions/SecurityExploit/gdb_pt2/question.html    REPLACE
    questions/SecurityExploit/gdb_pt2/tests/vuln.c     NEW  (must match ../vuln.c)

PrairieLearn does not read `grader-image/` (same as `workspace-image/`); it is just the
source for the Docker image.

## Build and push (Docker Desktop running)
    cd pl-ucb-star-assessments
    docker login
    docker buildx build --platform linux/amd64 -t sriyakalyan/egg-grader:v1 --push elements/pl-gdb-terminal/grader-image

Repo `sriyakalyan/egg-grader` must be public. Bump the tag (v2, ...) after any change and
update `externalGradingOptions.image` in info.json.

Then: commit, push, PrairieLearn Sync page -> sync course -> Docker images -> sync `egg-grader:v1`.

## Knobs (env vars / top of run.py)
- GRADER_DISABLE_ASLR (default 1): run under `setarch -R`; falls back to ASLR on, with a note, if blocked.
- GRADER_CFLAGS, SHELL_DELAY, EGG_TIMEOUT, RUN_TIMEOUT.
