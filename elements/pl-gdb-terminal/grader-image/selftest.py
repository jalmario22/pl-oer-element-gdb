#!/usr/bin/env python3
"""Self-test for run.py. Needs NO exploit and NO 32-bit support.

It swaps in a harmless stand-in program (opens a shell if the input file starts
with "OK") and 64-bit compiler flags, then checks that the grader reports:
pass, wrong answer, crash, hang, and missing egg.py correctly.

Run inside the grader image (works on a Mac):
  docker run --rm --platform linux/amd64 -v "$PWD:/t" --entrypoint python3 \
      sriyakalyan/egg-grader:v1 /t/selftest.py
Or directly on any Linux box with gcc:  python3 selftest.py
"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = next(p for p in (os.path.join(HERE, "run.py"), "/grader/run.py") if os.path.exists(p))

STANDIN = r'''
#include <stdio.h>
#include <unistd.h>
int main(int c, char **v) {
    FILE *f = fopen(v[1], "r"); char b[3] = {0};
    if (f && fread(b, 1, 2, f) == 2 && b[0] == 'O' && b[1] == 'K')
        execl("/bin/sh", "sh", (char *)0);
    return 0;
}
'''

CASES = [  # name, egg.py contents (None = missing), expected score, expected message fragment
    ("pass",    "import sys; sys.stdout.write('OK')", 1.0, "Success"),
    ("wrong",   "print('nope')",                      0.0, "did not spawn a shell"),
    ("crash",   "raise SystemExit(3)",                0.0, "crashed"),
    ("hang",    "import time; time.sleep(60)",        0.0, "did not finish"),
    ("missing", None,                                 0.0, "not found"),
]

ok = True
for name, egg, want_score, want_msg in CASES:
    d = tempfile.mkdtemp()
    try:
        for sub in ("student", "tests", "results"):
            os.makedirs(os.path.join(d, sub))
        open(os.path.join(d, "tests", "vuln.c"), "w").write(STANDIN)
        if egg is not None:
            open(os.path.join(d, "student", "egg.py"), "w").write(egg + "\n")
        os.chmod(d, 0o755)
        for sub in ("student", "tests"):
            os.chmod(os.path.join(d, sub), 0o755)
        env = dict(os.environ, GRADE_DIR=d, GRADER_CFLAGS="-g -O0")
        subprocess.run([sys.executable, RUN], env=env)
        res = json.load(open(os.path.join(d, "results", "results.json")))
        good = res["score"] == want_score and want_msg in res["message"]
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  {name:8s} score={res['score']} msg={res['message']!r}")
    finally:
        shutil.rmtree(d, ignore_errors=True)

print("\nALL GOOD" if ok else "\nSOMETHING IS WRONG")
sys.exit(0 if ok else 1)
