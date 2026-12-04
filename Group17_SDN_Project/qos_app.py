import yaml
from ryu.app.simple_switch_13 import SimpleSwitch13
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER
from ryu.controller.handler import set_ev_cls
from ryu.lib import hub

class QoSController(SimpleSwitch13):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.s1 = None
        self.old_classes = None
        self.worker = hub.spawn(self.monitor)

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures,
                CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        super().switch_features_handler(ev)

        if ev.msg.datapath.id == 1:
            self.s1 = ev.msg.datapath
            self.old_classes = None

    def monitor(self):
        while True:
            try:
                with open('/home/mininet/group17/classes.yaml') as f:
                    classes = yaml.safe_load(f)

                if self.s1 and classes != self.old_classes:
                    dp = self.s1
                    parser = dp.ofproto_parser

                    for dscp, queue in classes.items():
                        match = parser.OFPMatch(
                            eth_type=0x0800,
                            ipv4_dst='10.0.0.4',
                            ip_dscp=dscp
                        )

                        actions = [
                            parser.OFPActionSetQueue(queue),
                            parser.OFPActionOutput(4)
                        ]

                        self.add_flow(dp, 100, match, actions)

                    self.old_classes = classes
                    self.logger.info("Updated classes: %s", classes)

            except Exception as e:
                self.logger.error(str(e))

            hub.sleep(1)
