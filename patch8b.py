s = open('run_experiment.py').read()
# 1. after the traffic: give a slow ping up to 20 s to finish, then stop it
a = "    took = time.monotonic() - start\n"
b = a + """    for _ in range(20):                 # a full queue can delay pings by
        if sh('pgrep -x ping') == '':   # many seconds: let them finish
            break
        time.sleep(1)
    sh('pkill -x ping')
"""
# 2. between runs: wait until every queue on s1-eth4 is really empty
c = "                time.sleep(5)   # let the queue empty before the next run\n"
d = """                wait_until_empty()   # old packets must not leak into the next run
"""
e = "# ---------- 5. read the result files ----------\n"
f = """def wait_until_empty(timeout=40):
    \"\"\"Wait until no queue on s1-eth4 holds packets (backlog 0p).\"\"\"
    time.sleep(2)
    for _ in range(timeout):
        backlog = re.findall(r'backlog \\S+ (\\d+)p', sh('tc -s class show dev s1-eth4'))
        if all(p == '0' for p in backlog):
            return
        time.sleep(1)
    print('    WARNING: queue still not empty after %d s' % timeout)


""" + e
for old in (a, c, e):
    assert s.count(old) == 1, 'run_experiment.py is not the expected version'
s = s.replace(a, b).replace(c, d).replace(e, f)
open('run_experiment.py', 'w').write(s)
print('run_experiment.py updated')
