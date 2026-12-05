#!/usr/bin/env python3
"""Group 17 - Topic 4: run one QoS test automatically and save the results.

Before running:
  Tab 1: Ryu must be running our app:  ryu-manager ~/qos-project/qos_app.py
  Tab 2: no other Mininet may be running (type 'exit' at mininet> first)

Examples (run in Tab 2 from ~/qos-project):
  sudo python3 run_experiment.py --tag s1_baseline --queues baseline
  sudo python3 run_experiment.py --tag s2_qos      --queues qos
  sudo python3 run_experiment.py --tag test --repeats 1 --duration 10

What one test does:
  1. Applies the VM settings (send buffers, kvm-clock, stop ntp).
  2. Starts the network (topo.py) and waits for qos_app.py to install its rules.
  3. Sets the queues on s1-eth4 (qos / baseline / keep as they are).
  4. Repeats N times: starts the receivers on h4, starts the senders
     (h1 = EF 2 Mbps, h2 = AF21 4 Mbps, h3 = BE 20 Mbps) all at the same
     time, plus a marked ping from h1, waits, then reads the results.
  5. Saves everything in results/<tag>/run<N>/ and adds one line per class
     to results/summary.csv, then prints a summary table (median of runs).
"""
import argparse
import csv
import os
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime

from mininet.log import setLogLevel
from topo import build

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, 'results')
RECEIVER_IP = '10.0.0.4'

# class name: (sender host, port on h4, offered rate, TOS byte for -S)
FLOWS = {
    'ef': ('h1', 5201, '2M',  '0xB8'),   # DSCP 46
    'af': ('h2', 5202, '4M',  '0x48'),   # DSCP 18
    'be': ('h3', 5203, '20M', '0x00'),   # DSCP 0
}


def sh(cmd):
    """Run a command on the VM (not inside a host) and return its output."""
    return subprocess.run(cmd, shell=True, capture_output=True,
                          text=True).stdout


# ---------- 1. VM settings ----------
def vm_settings():
    print('* VM settings: bigger send buffers, kvm-clock, stop ntp')
    sh('sysctl -w net.core.wmem_max=16777216')
    sh('sysctl -w net.core.wmem_default=16777216')
    cs = '/sys/devices/system/clocksource/clocksource0/'
    if 'kvm-clock' in sh('cat %savailable_clocksource' % cs):
        sh('echo kvm-clock > %scurrent_clocksource' % cs)
    sh('systemctl stop ntp')


# ---------- 2. wait for our Ryu app ----------
def wait_for_rules(timeout=20):
    for _ in range(timeout):
        flows = sh('ovs-ofctl -O OpenFlow13 dump-flows s1')
        if flows.count('cookie=0x17') >= 4:
            return True
        time.sleep(1)
    return False


# ---------- 4. one run ----------
def one_run(net, flows, duration, folder):
    """Runs the traffic once. Returns how many seconds the run really took."""
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):      # iperf3 ADDS to old log files,
        os.remove(os.path.join(folder, old))   # so always start empty
    h1, h4 = net.get('h1'), net.get('h4')
    sh('pkill iperf3')                  # stop any old iperf3 (all hosts)
    time.sleep(1)

    # receivers on h4 (one per class)
    for name in flows:
        _, port, _, _ = FLOWS[name]
        h4.cmd('iperf3 -s -p %d -D --logfile %s/%s_server.txt'
               % (port, folder, name))
    time.sleep(1)

    # senders, all started together, plus a marked ping from h1
    start = time.monotonic()
    for name in flows:
        host, port, rate, tos = FLOWS[name]
        net.get(host).cmd(
            'iperf3 -c %s -u -b %s -S %s -p %d -t %d > %s/%s_client.txt 2>&1 &'
            % (RECEIVER_IP, rate, tos, port, duration, folder, name))
    pings = max(2 * (duration - 2), 4)
    h1.cmd('ping -c %d -i 0.5 -Q 0xB8 %s > %s/ping.txt 2>&1 &'
           % (pings, RECEIVER_IP, folder))

    print('    traffic running for %d s ...' % duration)
    time.sleep(duration + 4)
    sh('pkill iperf3')
    took = time.monotonic() - start
    for _ in range(20):                 # a full queue can delay pings by
        if sh('pgrep -x ping') == '':   # many seconds: let them finish
            break
        time.sleep(1)
    sh('pkill -x ping')
    time.sleep(1)

    # proof counters (note: tc counters add up over all runs)
    with open(os.path.join(folder, 'tc.txt'), 'w') as f:
        f.write(sh('tc -s class show dev s1-eth4'))
    with open(os.path.join(folder, 'flows.txt'), 'w') as f:
        f.write(sh('ovs-ofctl -O OpenFlow13 dump-flows s1'))
    return took


def wait_until_empty(timeout=40):
    """Wait until no queue on s1-eth4 holds packets (backlog 0p)."""
    time.sleep(2)
    for _ in range(timeout):
        backlog = re.findall(r'backlog \S+ (\d+)p', sh('tc -s class show dev s1-eth4'))
        if all(p == '0' for p in backlog):
            return
        time.sleep(1)
    print('    WARNING: queue still not empty after %d s' % timeout)


# ---------- 5. read the result files ----------
LINE = re.compile(r'\[\s*\d+\]\s+([\d.]+)-([\d.]+)\s+sec\s+[\d.]+\s+\w*Bytes\s+'
                  r'([\d.]+)\s+([KMG]?)bits/sec\s+([\d.]+)\s+ms\s+(\d+)/(\d+)')
UNIT = {'': 1e-6, 'K': 1e-3, 'M': 1.0, 'G': 1e3}


def parse_server(path, duration):
    """Average over the steady part (skip first 2 s and last 1 s).
    Also flags a 'pause' if any interval is much longer than 1 s."""
    rows, pause = [], False
    try:
        text = open(path).read()
    except FileNotFoundError:
        return None
    for m in LINE.finditer(text):
        start, end = float(m.group(1)), float(m.group(2))
        length = end - start
        if end <= duration - 1 and length > 1.5:
            pause = True
        if 0.9 <= length <= 1.1 and start >= 2 and end <= duration - 1:
            mbps = float(m.group(3)) * UNIT[m.group(4)]
            rows.append((mbps, float(m.group(5)),
                         int(m.group(6)), int(m.group(7))))
    if not rows:
        return {'mbps': 0.0, 'loss': 100.0, 'jitter': None, 'pause': True}
    lost = sum(r[2] for r in rows)
    total = sum(r[3] for r in rows)
    return {'mbps': statistics.mean(r[0] for r in rows),
            'loss': 100.0 * lost / total if total else 100.0,
            'jitter': statistics.mean(r[1] for r in rows),
            'pause': pause or len(rows) < duration - 4}


def parse_ping(path):
    try:
        text = open(path).read()
    except FileNotFoundError:
        return None, None
    loss = re.search(r'([\d.]+)% packet loss', text)
    rtt = re.search(r'= [\d.]+/([\d.]+)/', text)
    return (float(rtt.group(1)) if rtt else None,
            float(loss.group(1)) if loss else None)


def fmt(x, digits=2):
    return '-' if x is None else ('%.*f' % (digits, x))


# ---------- main ----------
def main():
    p = argparse.ArgumentParser()
    p.add_argument('--tag', required=True, help='name of this test, e.g. s2_qos')
    p.add_argument('--queues', choices=['qos', 'baseline', 'keep'], default='qos')
    p.add_argument('--flows', default='ef,af,be', help='e.g. ef,be')
    p.add_argument('--duration', type=int, default=20)
    p.add_argument('--repeats', type=int, default=3)
    p.add_argument('--cap', help='cap a queue before testing, e.g. 0:1 = q0 at 1 Mbps')
    a = p.parse_args()
    flows = [f.strip() for f in a.flows.split(',')]
    if os.geteuid() != 0:
        sys.exit('Please run with sudo.')
    if any(f not in FLOWS for f in flows):
        sys.exit('--flows can only contain: ef, af, be')

    setLogLevel('warning')
    vm_settings()
    print('* Starting the network')
    net = build()
    net.start()
    try:
        if not wait_for_rules():
            sys.exit('No QoS rules on s1. Is Ryu running qos_app.py in Tab 1?')
        print('* qos_app.py rules found on s1')
        if a.queues != 'keep':
            print('* Queues: %s' % a.queues)
            sh('python3 %s %s' % (os.path.join(HERE, 'qos_setup.py'), a.queues))
        if a.cap:
            q, mbps = a.cap.split(':')
            print('* Capping q%s at %s Mbps (min and max)' % (q, mbps))
            sh('python3 %s %s %s' % (os.path.join(HERE, 'set_queue_rate.py'), q, mbps))
        readback = sh('python3 %s show' % os.path.join(HERE, 'set_queue_rate.py')) + \
            '\n--- Class rules on s1 ---\n' + \
            sh('ovs-ofctl -O OpenFlow13 dump-flows s1 | grep cookie=0x17')
        print(readback)
        os.makedirs(os.path.join(RESULTS, a.tag), exist_ok=True)
        with open(os.path.join(RESULTS, a.tag, 'setup.txt'), 'w') as f:
            f.write(readback + '\n')
        print('* Warm-up ping (lets the switches learn the hosts)')
        net.pingAll(timeout=1)

        summary_csv = os.path.join(RESULTS, 'summary.csv')
        new_file = not os.path.exists(summary_csv)
        os.makedirs(RESULTS, exist_ok=True)
        results = {f: [] for f in flows}
        pings = []
        with open(summary_csv, 'a', newline='') as out:
            w = csv.writer(out)
            if new_file:
                w.writerow(['time', 'tag', 'queues', 'run', 'class', 'offered',
                            'throughput_mbps', 'loss_pct', 'jitter_ms',
                            'ping_avg_ms', 'ping_loss_pct', 'pause'])
            for run in range(1, a.repeats + 1):
                print('* Run %d of %d' % (run, a.repeats))
                folder = os.path.join(RESULTS, a.tag, 'run%d' % run)
                took = one_run(net, flows, a.duration, folder)
                if took > a.duration + 15:
                    print('    WARNING: this run took %d s instead of about %d s'
                          ' - the VM was slow or paused' % (took, a.duration + 4))
                ping_avg, ping_loss = parse_ping(os.path.join(folder, 'ping.txt'))
                pings.append((ping_avg, ping_loss))
                now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                for f in flows:
                    r = parse_server(os.path.join(folder, f + '_server.txt'),
                                     a.duration)
                    results[f].append(r)
                    if r is None:
                        print('    %s: no result file!' % f)
                        continue
                    print('    %-2s %6s Mbps  loss %5s%%  jitter %s ms%s'
                          % (f, fmt(r['mbps']), fmt(r['loss'], 1),
                             fmt(r['jitter'], 3),
                             '   <-- PAUSE detected' if r['pause'] else ''))
                    w.writerow([now, a.tag, a.queues, run, f, FLOWS[f][2],
                                fmt(r['mbps'], 3), fmt(r['loss'], 2),
                                fmt(r['jitter'], 3), fmt(ping_avg, 3),
                                fmt(ping_loss, 1), r['pause']])
                print('    ping (EF) avg %s ms, loss %s%%'
                      % (fmt(ping_avg, 3), fmt(ping_loss, 1)))
                out.flush()
                wait_until_empty()   # old packets must not leak into the next run
    finally:
        sh('pkill iperf3')
        net.stop()

    # ---------- summary (median of the runs) ----------
    print('\n===== %s  (queues=%s, median of %d runs) =====' %
          (a.tag, a.queues, a.repeats))
    print('class  offered  throughput  loss    jitter')
    for f in flows:
        ok = [r for r in results[f] if r]
        if not ok:
            continue
        print('%-5s  %-7s  %6s Mbps  %5s%%  %s ms' % (
            f, FLOWS[f][2],
            fmt(statistics.median(r['mbps'] for r in ok)),
            fmt(statistics.median(r['loss'] for r in ok), 1),
            fmt(statistics.median(r['jitter'] for r in ok if r['jitter'] is not None), 3)
            if any(r['jitter'] is not None for r in ok) else '-'))
    rtts = [x[0] for x in pings if x[0] is not None]
    print('EF ping delay (median): %s ms' %
          (fmt(statistics.median(rtts), 3) if rtts else '-'))
    print('Results saved in %s' % os.path.join(RESULTS, a.tag))


if __name__ == '__main__':
    main()
