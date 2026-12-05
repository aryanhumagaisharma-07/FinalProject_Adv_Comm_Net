#!/usr/bin/env python3
"""Group 17 - Topic 4: check that everything is ready (Test scenario 1).

Run in Tab 3 while Ryu (qos_app.py) and topo.py are running:
    sudo python3 verify.py            # expects QoS mode (3 queues)
    sudo python3 verify.py baseline   # expects baseline mode (1 queue)

Each check prints PASS, WARN or FAIL. FAIL = must fix before testing;
WARN = works, but results may be less reliable.
"""
import os
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 's1-eth4'
results = []          # (status, message)


def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return r.stdout.strip()


def check(ok, message, warn_only=False):
    status = 'PASS' if ok else ('WARN' if warn_only else 'FAIL')
    results.append(status)
    print('[%s] %s' % (status, message))
    return ok


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'qos'
    if os.geteuid() != 0:
        sys.exit('Please run with sudo.')
    cfg = yaml.safe_load(open(os.path.join(HERE, 'classes.yaml')))

    print('--- Controller ---')
    check(sh('pgrep -f "[r]yu-manager.*qos_app"') != '',
          'Ryu is running qos_app.py')
    connected = sh('ovs-vsctl --columns=is_connected list controller').count('true')
    check(connected >= 2, 'Both switches connected to the controller (%d/2)'
          % connected)

    print('--- Switch s1 ---')
    check('OpenFlow13' in sh('ovs-vsctl get bridge s1 protocols'),
          's1 speaks OpenFlow 1.3')
    ofport = sh('ovs-vsctl get interface %s ofport' % PORT)
    check(ofport == str(cfg['uplink_port']),
          '%s is OpenFlow port %s (classes.yaml says %s)'
          % (PORT, ofport or '?', cfg['uplink_port']))

    print('--- Queues on %s (%s mode) ---' % (PORT, mode))
    sys.path.insert(0, HERE)
    from qos_setup import QOS_QUEUES, BASELINE_QUEUES
    expected = QOS_QUEUES if mode == 'qos' else BASELINE_QUEUES
    qos = sh('ovs-vsctl get port %s qos' % PORT)
    if check(qos not in ('', '[]'), 'A QoS is attached to %s' % PORT):
        from set_queue_rate import queues, rate
        found = queues()
        check(sorted(found) == sorted(expected),
              'Queue numbers %s (expected %s)' % (sorted(found), sorted(expected)))
        for q, (mn, mx, _) in sorted(expected.items()):
            if q in found:
                got = (rate(found[q], 'min-rate'), rate(found[q], 'max-rate'))
                check(got == (mn, mx),
                      'q%d min %.1f / max %.1f Mbps (expected %.1f / %.1f)'
                      % (q, got[0] / 1e6, got[1] / 1e6, mn / 1e6, mx / 1e6))
    tc = sh('tc class show dev %s' % PORT)
    check(tc.count('class htb') == len(expected) + 1,
          'Linux tc shows %d HTB classes (expected %d)'
          % (tc.count('class htb'), len(expected) + 1))

    print('--- Classification rules (cookie 0x17) ---')
    flows = [l for l in sh('ovs-ofctl -O OpenFlow13 dump-flows s1').splitlines()
             if 'cookie=0x17' in l]
    for c in cfg['classes']:
        want = 'nw_tos=%d actions=set_queue:%d,output:%d' % (
            int(c['dscp']) * 4, int(c['queue']), int(cfg['uplink_port']))
        check(any('priority=200' in l and want in l for l in flows),
              '%-12s DSCP %2d -> queue %d' % (c['name'], c['dscp'], c['queue']))
    want = 'actions=set_queue:%d,output:%d' % (int(cfg['default_queue']),
                                               int(cfg['uplink_port']))
    check(any('priority=100' in l and want in l for l in flows),
          'Safety-net rule: any other IP to h4 -> queue %d' % cfg['default_queue'])

    print('--- VM settings ---')
    wmem = sh('sysctl -n net.core.wmem_default')
    check(wmem == '16777216', 'Send buffers enlarged (wmem_default = %s)' % wmem,
          warn_only=True)
    cpus = sh('nproc')
    check(cpus == '1', 'VM has 1 CPU (has %s)' % cpus, warn_only=True)

    fails, warns = results.count('FAIL'), results.count('WARN')
    print('\nSummary: %d PASS, %d WARN, %d FAIL'
          % (results.count('PASS'), warns, fails))
    if fails:
        print('NOT READY - fix the FAIL lines first.')
        sys.exit(1)
    print('READY.' + (' (run_experiment.py sets the send buffers itself)'
                      if warns else ''))


if __name__ == '__main__':
    main()
