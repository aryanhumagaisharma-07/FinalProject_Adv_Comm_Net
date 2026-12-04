# Group 17 - SDN QoS Project

## Project Objective
Implement and evaluate QoS traffic classification
and bandwidth management using Mininet and Ryu.

## Environment
- Ubuntu 20.04
- Mininet
- Ryu Controller 4.34
- OpenFlow 1.3
- Open vSwitch
- iperf3

## Network Topology
- 4 Hosts
- 2 Switches
- 1 Ryu Controller
- 10 Mbps bottleneck link

## Traffic Classification
- DSCP 46: Queue 0 - High Priority
- DSCP 18: Queue 1 - Medium Priority
- DSCP 0: Queue 2 - Best Effort

## Queue Configuration
- Queue 0: Minimum 3 Mbps
- Queue 1: Minimum 4 Mbps
- Queue 2: Minimum 1 Mbps
- Maximum link capacity: 10 Mbps

## Experiments
1. Baseline without traffic classification
2. QoS enabled
3. Queue 0 bandwidth capped at 1 Mbps
4. Traffic remapping

Each scenario was tested three times.

## Features
- Dynamic YAML configuration reload
- Live bandwidth modification
- Live traffic classification modification
- Throughput and jitter measurements
- Packet loss measurements
- Mean and P95 RTT measurements
- Statistical comparison and graphs

## Experimental Limitation
The actual UDP sending rate of h3 was lower
in QoS mode than in baseline mode.
Therefore, packet loss comparisons were not
performed under identical actual offered loads.

## Project Files
- topo.py
- qos_app.py
- classes.yaml
- results/

## Results
All experimental logs, statistical CSV files
and comparison graphs are stored in results/.
