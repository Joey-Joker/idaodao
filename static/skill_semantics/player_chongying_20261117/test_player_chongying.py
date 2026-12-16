"""真实双连接原冲盈请求；原文自身武功及下一招微明消费边界。"""
import unittest,struct
from unittest.mock import patch
from static.skill_semantics import test_player_combat_weiming as fixture
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import WEIMING
from native_buff_protocol import build_buff_add, build_buff_remove

CHONGYING=18109001


def arm_request(flow,target,actor):
    # 原生日志66c2...:1520与172ab...:2370：sequence=0、union0字节34。
    raw=bytearray(request(CHONGYING,flow,target,actor=actor,direction=0.,target_type=0,target_raw=b'\x34'))
    struct.pack_into('>I',raw,28,0)
    return bytes(raw)


class PlayerChongyingTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerWeimingTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def test_selected_duel_player_does_not_prevent_self_chongying(self):
        x=self.x;x.duel();before=x.a.state()
        packets = x.a.dispatch(arm_request(300,x.b.role['actor_id'],x.a.role['actor_id']))
        cast=x.a.call(lambda:x.a.c.world_mobs.casts.get((CHONGYING,300)))
        self.assertTrue(cast and cast['charged'],x.a.events[-8:])
        self.assertEqual(x.a.state()['powers'][10],before['powers'][10])
        state = x.a.state()['entry']
        armed = state['career_semantics']['0']['statuses']['chongying_armed']
        actor = x.a.e.actor
        marker = state['buffs'].get(str(actor), {}).get('181091')
        self.assertIsNotNone(marker, '原181091影合击没有发放')
        self.assertEqual(marker['until'], armed['until'])
        expected = build_buff_add(actor, 181091, actor, marker['serial'], 86400000)
        self.assertEqual(packets.count(expected), 1)

    def test_armed_chongying_next_actual_weiming_cast_consumes_three_yang(self):
        x=self.x;x.duel();x.a.dispatch(arm_request(310,0,x.a.role['actor_id']))
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(CHONGYING,310)]['charged']))
        x.flush(3)
        actor = x.a.e.actor
        marker = x.a.state()['entry']['buffs'].get(str(actor), {}).get('181091')
        self.assertIsNotNone(marker, '原181091影合击没有发放')
        x.advance(.2)
        packets = x.a.dispatch(request(WEIMING,311,x.b.role['actor_id'],actor=actor,direction=0.))
        self.assertEqual(packets.count(build_buff_remove(actor, 181091, marker['serial'])), 1)
        cast=x.a.call(lambda:x.a.c.world_mobs.casts.get((WEIMING,311)))
        self.assertTrue(cast and cast['charged'],x.a.events[-8:])
        self.assertEqual(x.a.state()['powers'][10][0],0)
        state = x.a.state()['entry']
        self.assertNotIn('chongying_armed',state['career_semantics']['0']['statuses'])
        self.assertNotIn('181091', state['buffs'].get(str(actor), {}))


    def test_native_marker_only_follows_paid_arm_and_is_removed_on_scene_reset(self):
        x = self.x
        x.duel()
        a = x.a
        actor = a.e.actor
        before = a.state()
        with patch.object(a.store, '_commit', side_effect=OSError('冲盈起手写盘失败')):
            rejected = a.dispatch(arm_request(312, 0, actor))
        after = a.state()
        self.assertEqual(after['entry'], before['entry'])
        self.assertEqual(after['powers'], before['powers'])
        self.assertEqual(after['file'], before['file'])
        self.assertFalse(any(packet[4:8] == b'\x00\x00\x01\x61' for packet in rejected))

        a.dispatch(arm_request(313, 0, actor))
        marker = a.state()['entry']['buffs'][str(actor)]['181091']
        removed = build_buff_remove(actor, 181091, marker['serial'])
        a.call(a.e.reset)
        self.assertIsNone(a.call(lambda: a.e.state))
        self.assertEqual(a.call(lambda: a.e._career_cleanup.count(removed)), 1)


if __name__=='__main__':unittest.main()
