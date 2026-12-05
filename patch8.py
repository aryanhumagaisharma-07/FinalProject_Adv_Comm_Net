s = open('run_experiment.py').read()
a = "    p.add_argument('--repeats', type=int, default=3)\n"
b = a + "    p.add_argument('--cap', help='cap a queue before testing, e.g. 0:1 = q0 at 1 Mbps')\n"
c = "        print('* Warm-up ping (lets the switches learn the hosts)')\n"
d = """        if a.cap:
            q, mbps = a.cap.split(':')
            print('* Capping q%s at %s Mbps (min and max)' % (q, mbps))
            sh('python3 %s %s %s' % (os.path.join(HERE, 'set_queue_rate.py'), q, mbps))
        readback = sh('python3 %s show' % os.path.join(HERE, 'set_queue_rate.py')) + \\
            '\\n--- Class rules on s1 ---\\n' + \\
            sh('ovs-ofctl -O OpenFlow13 dump-flows s1 | grep cookie=0x17')
        print(readback)
        os.makedirs(os.path.join(RESULTS, a.tag), exist_ok=True)
        with open(os.path.join(RESULTS, a.tag, 'setup.txt'), 'w') as f:
            f.write(readback + '\\n')
""" + c
assert s.count(a) == 1 and s.count(c) == 1, 'run_experiment.py is not the expected version'
s = s.replace(a, b).replace(c, d)
open('run_experiment.py', 'w').write(s)
print('run_experiment.py updated')
