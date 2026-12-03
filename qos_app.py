#!/usr/bin/env python3
"""Group 17 - Topic 4: Ryu QoS controller app.

What it does:
  1. Works as a normal learning switch (it inherits Ryu's simple_switch_13),
     so ARP, ping and ordinary forwarding keep working on both switches.
  2. When s1 connects, it reads classes.yaml and installs one OpenFlow rule
     per traffic class:
         IP packet to h4 with DSCP x  ->  set_queue:<queue>, output:<port 4>
  3. Adds a catch-all rule: any other IP traffic to h4 goes to the
     best-effort queue (so unknown traffic can never use the protected queue).
  4. Checks classes.yaml every 2 seconds. If the file changed, it removes
     its old rules and installs the new ones - no restart needed.

Run in Tab 1 (inside the Ryu venv):
    ryu-manager ~/qos-project/qos_app.py
"""
import os

import yaml
from ryu.app.simple_switch_13 import SimpleSwitch13
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, set_ev_cls
from ryu.lib import hub

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'classes.yaml')
COOKIE = 0x17           # "name tag" on all our QoS rules (Group 17)
CLASS_PRIORITY = 200    # beats the learning-switch rules (priority 1)
DEFAULT_PRIORITY = 100  # catch-all: below the class rules, above learning


class QoSApp(SimpleSwitch13):

    def __init__(self, *args, **kwargs):
        super(QoSApp, self).__init__(*args, **kwargs)
        self.config = self.load_config()
        self.mtime = os.path.getmtime(CONFIG_FILE)
        self.qos_switch = None              # set when s1 connects
        hub.spawn(self.watch_config)        # background file checker

    # ---------- read classes.yaml ----------
    def load_config(self):
        with open(CONFIG_FILE) as f:
            cfg = yaml.safe_load(f)
        for c in cfg['classes']:
            if not 0 <= int(c['dscp']) <= 63:
                raise ValueError('bad DSCP value in class %s' % c['name'])
        self.logger.info('Loaded %d classes from %s',
                         len(cfg['classes']), CONFIG_FILE)
        return cfg

    # ---------- a switch connects ----------
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        # Learning-switch part: install the table-miss rule (send to Ryu)
        super(QoSApp, self).switch_features_handler(ev)
        dp = ev.msg.datapath
        if dp.id == self.config['switch_dpid']:
            self.qos_switch = dp
            self.install_qos_rules(dp)

    # ---------- install / replace the QoS rules ----------
    def install_qos_rules(self, dp):
        ofp, parser = dp.ofproto, dp.ofproto_parser
        cfg = self.config

        # 1. Delete our old rules (only the ones carrying our cookie)
        dp.send_msg(parser.OFPFlowMod(
            datapath=dp, cookie=COOKIE, cookie_mask=0xFFFFFFFFFFFFFFFF,
            table_id=ofp.OFPTT_ALL, command=ofp.OFPFC_DELETE,
            out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY))

        # 2. One rule per class: IPv4 (0x0800) + destination + DSCP
        for c in cfg['classes']:
            match = parser.OFPMatch(eth_type=0x0800,
                                    ipv4_dst=cfg['receiver_ip'],
                                    ip_dscp=int(c['dscp']))
            self.add_qos_flow(dp, CLASS_PRIORITY, match, int(c['queue']))
            self.logger.info('  rule: %-12s DSCP %2d -> queue %d',
                             c['name'], int(c['dscp']), int(c['queue']))

        # 3. Catch-all for any other IP traffic to the receiver
        match = parser.OFPMatch(eth_type=0x0800, ipv4_dst=cfg['receiver_ip'])
        self.add_qos_flow(dp, DEFAULT_PRIORITY, match,
                          int(cfg['default_queue']))
        self.logger.info('  rule: %-12s any DSCP -> queue %d',
                         'default', int(cfg['default_queue']))

    def add_qos_flow(self, dp, priority, match, queue):
        ofp, parser = dp.ofproto, dp.ofproto_parser
        actions = [parser.OFPActionSetQueue(queue),
                   parser.OFPActionOutput(int(self.config['uplink_port']))]
        inst = [parser.OFPInstructionActions(ofp.OFPIT_APPLY_ACTIONS, actions)]
        dp.send_msg(parser.OFPFlowMod(datapath=dp, cookie=COOKIE,
                                      priority=priority, match=match,
                                      instructions=inst))

    # ---------- reload classes.yaml when it changes ----------
    def watch_config(self):
        while True:
            hub.sleep(2)
            try:
                mtime = os.path.getmtime(CONFIG_FILE)
                if mtime == self.mtime:
                    continue
                self.mtime = mtime
                self.config = self.load_config()   # old config kept on error
                if self.qos_switch is not None:
                    self.logger.info('classes.yaml changed - reinstalling rules')
                    self.install_qos_rules(self.qos_switch)
            except Exception as e:
                self.logger.error('classes.yaml NOT reloaded: %s', e)
