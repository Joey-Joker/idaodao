"""流风逐雨轮询只认可仍有原Buff的已安装玩家控制。"""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch
import native_player_combat_control as control
import native_tianxiang_fusion as fusion
from native_career_mechanic_state import profile_fingerprint
from static.skill_semantics.player_chongying_heguang_20261117 import test_control_contract as fixture


class TianxiangControlConsumer(unittest.TestCase):
    def test_follow_poll_ignores_retired_player_control_instance(self):
        case=fixture.ControlContract();case.setUp();e=case.e
        e.profile['id']=7
        e.state['career_semantics']={'7':{'counters':{fusion.FOLLOW:{'root':fusion.QISHA}}}}
        lease=replace(case.proposal,profile=profile_fingerprint(e.profile))
        lease=replace(lease,signature=control._lease_signature(lease));setattr(e,control.ATTR,lease)
        e.controlled=lambda actor:control.controlled(e,state=e.state,scope=e.scope,now=e.clock())
        with patch('native_career_tick_owner._owner',return_value=lease.owner),\
             patch('native_career_tick_owner._snapshot',return_value={'scope':e.scope,'now':1.}),\
             patch.object(fusion,'active',return_value={'root':fusion.QISHA}):
            self.assertTrue(fusion.interruption_due(e))
            e.state['buffs'][str(e.actor)].pop('1004')
            self.assertFalse(fusion.interruption_due(e))
            self.assertFalse(hasattr(e,control.ATTR))
            # 其它已接控制来源保持原行为，不因本次玩家来源修复被过滤。
            e.state['status']['career_controls'][str(e.actor)]=dict(control='suppression',scope=e.scope,until=2.,policy='other source')
            self.assertTrue(fusion.interruption_due(e))


if __name__=='__main__':unittest.main()
