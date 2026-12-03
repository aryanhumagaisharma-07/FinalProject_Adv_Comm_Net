#!/usr/bin/env python3
"""Group 17 - Topic 4: create or remove the queues on s1-eth4.

  sudo python3 qos_setup.py qos        # 3 HTB queues (Table 5 of the design)
  sudo python3 qos_setup.py baseline   # 1 queue, same 10 Mbps limit (no QoS)
  sudo python3 qos_setup.py clean      # remove all queues
  sudo python3 qos_setup.py show       # print what the switch has now

The network (topo.py) must be running, because s1-eth4 only exists then.
"""
import subprocess
import sys

PORT = 's1-eth4'
LINK_BPS = 10_000_000            # 10 Mbps limit for the whole link

# queue number: (min-rate, max-rate, priority)   all rates in bits per second
QOS_QUEUES = {
    0: (3_000_000, 10_000_000, 0),    # q0 protected (EF)
    1: (4_000_000, 10_000_000, 1),    # q1 medium (AF21)
    2: (1_000_000, 10_000_000, 2),    # q2 best effort (BE)
}
BASELINE_QUEUES = {
    0: (10_000_000, 10_000_000, 0),   # one queue for all traffic (no QoS)
}


def run(cmd):
    print('$', ' '.join(cmd))
    subprocess.run(cmd, check=True)


def clean():
    # Detach any QoS from the port (no error if there is none), then delete
    # every old QoS and queue record so they do not pile up.
    subprocess.run(['ovs-vsctl', 'clear', 'port', PORT, 'qos'])
    run(['ovs-vsctl', '--all', 'destroy', 'qos'])
    run(['ovs-vsctl', '--all', 'destroy', 'queue'])


def setup(queues):
    clean()
    cmd = ['ovs-vsctl', '--', 'set', 'port', PORT, 'qos=@newqos',
           '--', '--id=@newqos', 'create', 'qos', 'type=linux-htb',
           f'other-config:max-rate={LINK_BPS}']
    cmd += [f'queues:{q}=@q{q}' for q in queues]
    for q, (min_rate, max_rate, prio) in queues.items():
        cmd += ['--', f'--id=@q{q}', 'create', 'queue',
                f'other-config:min-rate={min_rate}',
                f'other-config:max-rate={max_rate}',
                f'other-config:priority={prio}']
    run(cmd)


def show():
    print(f'--- Queues (HTB classes) on {PORT} ---')
    subprocess.run(['tc', 'class', 'show', 'dev', PORT])
    print(f'--- Scheduler on {PORT} ---')
    subprocess.run(['tc', 'qdisc', 'show', 'dev', PORT])
    print(f'--- Interface {PORT} (qlen = buffer size in packets) ---')
    subprocess.run(['ip', 'link', 'show', PORT])


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    if mode == 'qos':
        setup(QOS_QUEUES)
    elif mode == 'baseline':
        setup(BASELINE_QUEUES)
    elif mode == 'clean':
        clean()
    elif mode == 'show':
        show()
    else:
        print(__doc__)
