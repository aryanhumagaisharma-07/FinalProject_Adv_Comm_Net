#!/usr/bin/env python3
"""Group 17 - Topic 4: change a queue's speed on s1-eth4 while everything runs.

  sudo python3 set_queue_rate.py show
  sudo python3 set_queue_rate.py <queue> <max_mbps> [<min_mbps>]

Examples:
  sudo python3 set_queue_rate.py 0 1        # cap q0 (EF) at 1 Mbps
  sudo python3 set_queue_rate.py 0 10 3     # put q0 back: min 3, max 10

Open vSwitch quietly raises max-rate up to min-rate, so a cap below the
current minimum would not work on its own. This script always sets BOTH:
if you give no minimum, the minimum becomes the smaller of the old
minimum and the new maximum.
"""
import subprocess
import sys

PORT = 's1-eth4'


def ovs(*args):
    """Run one ovs-vsctl command and return its output."""
    r = subprocess.run(['ovs-vsctl', *args], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('ovs-vsctl error: ' + r.stderr.strip())
    return r.stdout.strip()


def queues():
    """Return {queue number: queue id} for the QoS on PORT."""
    qos = ovs('get', 'port', PORT, 'qos')
    if qos in ('', '[]'):
        sys.exit('No QoS on %s. Run first: sudo python3 qos_setup.py qos' % PORT)
    text = ovs('get', 'qos', qos, 'queues')       # e.g. {0=8f1c..., 1=...}
    result = {}
    for item in text.strip('{}').split(','):
        if '=' in item:
            number, qid = item.split('=')
            result[int(number)] = qid.strip()
    return result


def rate(qid, key):
    """Read min-rate or max-rate of one queue, in bits per second."""
    return int(ovs('get', 'queue', qid, 'other-config:' + key).strip('"'))


def show():
    print('--- Queues in Open vSwitch (what we asked for) ---')
    for q, qid in sorted(queues().items()):
        print('q%d   min %5.1f Mbps   max %5.1f Mbps'
              % (q, rate(qid, 'min-rate') / 1e6, rate(qid, 'max-rate') / 1e6))
    print('--- HTB classes in Linux (what is really applied) ---')
    subprocess.run(['tc', 'class', 'show', 'dev', PORT])


def set_rate(q, max_mbps, min_mbps=None):
    qs = queues()
    if q not in qs:
        sys.exit('Queue %d does not exist. Existing queues: %s' % (q, sorted(qs)))
    qid = qs[q]
    max_bps = int(max_mbps * 1e6)
    if min_mbps is None:
        min_bps = min(rate(qid, 'min-rate'), max_bps)
    else:
        min_bps = int(min_mbps * 1e6)
    if min_bps > max_bps:
        sys.exit('The minimum cannot be larger than the maximum.')
    ovs('set', 'queue', qid,
        'other-config:min-rate=%d' % min_bps,
        'other-config:max-rate=%d' % max_bps)
    print('q%d set to min %.1f Mbps, max %.1f Mbps\n'
          % (q, min_bps / 1e6, max_bps / 1e6))
    show()


if __name__ == '__main__':
    args = sys.argv[1:]
    if args == ['show']:
        show()
    elif len(args) in (2, 3):
        set_rate(int(args[0]), float(args[1]),
                 float(args[2]) if len(args) == 3 else None)
    else:
        print(__doc__)
