"""真实公网入口及队伍身份边界；复用两socket/临时Store夹具，不启动Coordinator。"""
import copy
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
from static.skill_semantics import test_tianxiang_fusion_contract as fixture
from static.world_mobs.test_world_mob_runtime import request
import native_tianxiang_fusion as fusion


class PublicFriendRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.TianxiangFusionPublicTests.setUpClass()
        cls.profiles=fixture.TianxiangFusionPublicTests.profiles

    peer=fixture.TianxiangFusionPublicTests.peer
    ready=fixture.TianxiangFusionPublicTests.ready
    cast=fixture.TianxiangFusionPublicTests.cast
    advance=fixture.TianxiangFusionPublicTests.advance

    def test_friend_route_requires_actual_party_and_supported_skill(self):
        source,target=self.ready();f,w,e=source;actor=target[2].actor
        gate=Mock(side_effect=ValueError('route contract: hostile authorization rejected'))
        w.c.player_combat=NS(preflight=gate)
        raw=request(fusion.QISHA,900,actor,actor=e.actor)
        self.assertIsNone(w.preflight(0x172,raw))
        gate.assert_not_called()
        self.assertNotIn('player_relation',w.casts[(fusion.QISHA,900)])
        self.assertNotIn(actor,w.state['mobs'])

        # 同队身份不会使攻击技能进入友方通道。
        attack=12114001
        before=copy.deepcopy((e.state,w.store.state,f.effect.powers,w.serial))
        self.assertTrue(w.preflight(0x172,request(attack,901,actor,actor=e.actor)))
        self.assertEqual(gate.call_count,1)
        self.assertNotIn((attack,901),w.casts)
        self.assertEqual((e.state,w.store.state,f.effect.powers,w.serial),before)

        self.registry.leave(target[1].c.team.lease)
        before=copy.deepcopy((e.state,w.store.state,f.effect.powers,w.serial))
        self.assertTrue(w.preflight(0x172,request(fusion.QISHA,902,actor,actor=e.actor)))
        self.assertEqual(gate.call_count,2)
        self.assertNotIn((fusion.QISHA,902),w.casts)
        self.assertEqual((e.state,w.store.state,f.effect.powers,w.serial),before)
        w.c.player_combat=None
        self.assertTrue(w.preflight(0x172,request(fusion.QISHA,903,actor,actor=e.actor)))
        self.assertNotIn((fusion.QISHA,903),w.casts)
        self.assertEqual((e.state,w.store.state,f.effect.powers,w.serial),before)

    def test_friend_leaving_after_preflight_rejects_before_payment(self):
        source,target=self.ready();f,w,e=source;actor=target[2].actor
        w.c.player_combat=None
        raw=request(fusion.QISHA,900,actor,actor=e.actor)
        self.assertIsNone(w.preflight(0x172,raw))
        self.registry.leave(target[1].c.team.lease)
        before=copy.deepcopy((e.state,w.store.state,f.effect.powers,target[1].store.state))
        disk=(w.store.path.read_bytes(),target[1].store.path.read_bytes())
        w.accepted(f.skills.handle_request(0x172,raw)or[])
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual((e.state,w.store.state,f.effect.powers,target[1].store.state),before)
        self.assertEqual((w.store.path.read_bytes(),target[1].store.path.read_bytes()),disk)
        self.assertIsNone(fusion.current(e.state))

    def test_second_press_stops_public_follow_after_selected_peer_leaves(self):
        source,target=self.ready();f,w,e=source;actor=target[2].actor
        gate=Mock(side_effect=AssertionError('stop must not request hostile authorization'))
        w.c.player_combat=NS(preflight=gate)
        self.cast(source,fusion.QISHA,900,actor)
        self.assertEqual(fusion.current(e.state)['target'],actor)
        self.registry.leave(target[1].c.team.lease)
        before=copy.deepcopy((f.effect.powers,target[1].store.state))
        target_disk=target[1].store.path.read_bytes()
        self.cast(source,fusion.QISHA,901,actor)
        gate.assert_not_called()
        self.assertIsNone(fusion.current(e.state))
        self.assertEqual((f.effect.powers,target[1].store.state),before)
        self.assertEqual(target[1].store.path.read_bytes(),target_disk)
        self.assertNotIn(actor,w.state['mobs'])


if __name__=='__main__':unittest.main()
