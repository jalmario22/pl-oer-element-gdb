# Build from this folder:  docker buildx build --platform linux/amd64 -t sriyakalyan/egg-grader:v1 --push .
FROM --platform=linux/amd64 ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive

# gcc-multilib / libc6-dev-i386 / libc6:i386: compile AND run 32-bit programs.
RUN dpkg --add-architecture i386 && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
        python3 gcc libc6-dev gcc-multilib libc6-dev-i386 libc6:i386 util-linux && \
    rm -rf /var/lib/apt/lists/*

# Two unprivileged users: 1001 runs egg.py, 1002 runs the vulnerable program.
RUN useradd -M -u 1001 -s /usr/sbin/nologin eggrunner && \
    useradd -M -u 1002 -s /usr/sbin/nologin vulnrunner

COPY run.py /grader/run.py
RUN chmod 755 /grader/run.py
