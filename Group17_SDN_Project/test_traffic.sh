#!/bin/bash
set -e

sudo -v

mkdir -p ~/group17/results/demo

for i in 1 2 3; do
    PID=$(pgrep -o -f "mininet:h${i}$")
    PORT=$((5200+i))

    case $i in
        1) RATE=2M; TOS=0xb8 ;;
        2) RATE=4M; TOS=0x48 ;;
        3) RATE=20M; TOS=0x00 ;;
    esac

    sudo -n mnexec -a "$PID" iperf3 \
    -c 10.0.0.4 -p "$PORT" -u \
    -b "$RATE" -t 30 -S "$TOS" \
    > ~/group17/results/demo/h${i}.log 2>&1 &
done

wait
grep receiver ~/group17/results/demo/*.log
