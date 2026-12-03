#!/usr/bin/env python3
"""Group 17 - Topic 4: dumbbell topology for the QoS experiments.

    h1, h2, h3 -- s1 ==== s2 -- h4

The s1-s2 link is the bottleneck. Links are added in a fixed order,
so s1's port toward s2 is always s1-eth4 (OpenFlow port 4).
No speed limit is set here: the 10 Mbps limit comes from the
Open vSwitch HTB queues created by qos_setup.py.

Run:  sudo python3 topo.py
"""
from mininet.net import Mininet
from mininet.node import RemoteController, OVSKernelSwitch
from mininet.link import Link
from mininet.cli import CLI
from mininet.log import setLogLevel


def build():
    net = Mininet(controller=None, switch=OVSKernelSwitch, link=Link,
                  autoSetMacs=True)
    net.addController('c0', controller=RemoteController,
                      ip='127.0.0.1', port=6653)

    s1 = net.addSwitch('s1', protocols='OpenFlow13')
    s2 = net.addSwitch('s2', protocols='OpenFlow13')

    h1 = net.addHost('h1', ip='10.0.0.1/24')  # protected (EF) sender
    h2 = net.addHost('h2', ip='10.0.0.2/24')  # medium (AF21) sender
    h3 = net.addHost('h3', ip='10.0.0.3/24')  # best-effort sender
    h4 = net.addHost('h4', ip='10.0.0.4/24')  # receiver

    # The order matters: it fixes the port numbers on s1.
    net.addLink(h1, s1)   # s1-eth1 (port 1)
    net.addLink(h2, s1)   # s1-eth2 (port 2)
    net.addLink(h3, s1)   # s1-eth3 (port 3)
    net.addLink(s1, s2)   # s1-eth4 (port 4) = the bottleneck
    net.addLink(h4, s2)   # s2-eth2
    return net


if __name__ == '__main__':
    setLogLevel('info')
    net = build()
    net.start()
    CLI(net)
    net.stop()

