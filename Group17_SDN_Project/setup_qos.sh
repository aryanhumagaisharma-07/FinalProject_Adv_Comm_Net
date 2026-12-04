#!/bin/bash
set -e

sudo ovs-vsctl -- set port s1-eth4 qos=@qos \
-- --id=@qos create QoS type=linux-htb \
other-config:max-rate=10000000 \
queues:0=@q0 queues:1=@q1 queues:2=@q2 \
-- --id=@q0 create Queue \
other-config:min-rate=3000000 \
other-config:max-rate=10000000 \
other-config:priority=0 \
-- --id=@q1 create Queue \
other-config:min-rate=4000000 \
other-config:max-rate=10000000 \
other-config:priority=1 \
-- --id=@q2 create Queue \
other-config:min-rate=1000000 \
other-config:max-rate=10000000 \
other-config:priority=2

sudo tc qdisc replace dev s1-eth4 parent 1:1 handle 10: pfifo limit 100
sudo tc qdisc replace dev s1-eth4 parent 1:2 handle 20: pfifo limit 100
sudo tc qdisc replace dev s1-eth4 parent 1:3 handle 30: pfifo limit 100

echo "QoS configuration completed"
