"""交叠破军阵只交付一个吸附方向，失效来源不吞掉仍有效的阵法脉冲。"""
import struct
import unittest

from native_zhenwu_fusion import FIELD, POJUN
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_zhenwu_gather_lifecycle as gather
from static.world_mobs.test_world_mob_runtime import request


class PojunPullOverlapTests(unittest.TestCase):
    def prepare(self, *, reverse=False, publish_second=True):
        f = guixuan.GuixuanTests()
        self.addCleanup(f.doCleanups)
        x = f.x = session.PlayerCombatSessionTests()
        f.addCleanup(x.doCleanups)
        x.setUp(role_level=200)
        second = f.xiaoye_with_second_enemy()
        for owner in (x.b, second):
            reply = owner.request(0x1b3b, struct.pack('>ii', 14, 0))
            merged, = [p for p in reply if int.from_bytes(p[4:8], 'big') == 0x1b3c]
            self.assertEqual(struct.unpack_from('>i', merged, 20)[0], 0)
        x.b.x, second.x = x.a.x + 500, x.a.x - 500
        x.advance(.01, extra=(second,))
        x.flush(4, extra=(second,))
        for owner, flow in ((x.b, 1880), (second, 1881)):
            owner.dispatch(request(POJUN, flow, 0, actor=owner.e.actor, direction=0.))
            self.assertTrue(owner.call(lambda: owner.e.last_result['accepted']), owner.events[-8:])
        x.now += .31
        for owner in (x.a, x.b, second):
            owner.call(owner.sample)
        for owner in ((second, x.b) if reverse else (x.b, second)):
            if owner is second and not publish_second:
                continue
            for _ in range(3):
                owner.pump()
            self.assertIn(FIELD, owner.state()['entry']['career_semantics']['0']['statuses'])
        self.assertIsNone(x.a.call(lambda: x.a.c.player_combat.zhenwu_gather))
        self.assertTrue(x.service.relations.pojun_pulls.get(x.a.c.player_combat.lease.token))
        return x, second

    def settle(self, x, second):
        for _ in range(8):
            for owner in (x.a, x.b, second):
                if not owner.closed:
                    owner.pump()

    def deliver(self, x, second, expected):
        self.settle(x, second)
        pending = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertIsNotNone(pending)
        self.assertIsNotNone(pending.ticket)
        self.assertEqual(pending.field_source, expected.c.player_combat.lease.token)
        hp = x.a.state()['hp']
        gather.ZhenwuGatherLifecycleTests.answer_ground(self, x.a, pending)
        self.settle(x, second)
        issued = [row for name, row in x.a.events if name == 'player_pojun_gather_issued']
        self.assertEqual([row['source_event'] for row in issued], [pending.event])
        self.assertEqual(issued[0]['endpoint'][:2], (expected.x, expected.y))
        self.assertIsNone(x.a.call(lambda: x.a.c.player_combat.zhenwu_gather))
        self.assertFalse(x.service.relations.pojun_pulls.get(x.a.c.player_combat.lease.token))
        self.assertEqual(x.a.state()['hp'], hp)

    def test_two_valid_fields_keep_latest_direction_without_replaying_older_pull(self):
        x, second = self.prepare()
        self.deliver(x, second, second)

    def test_later_source_disconnect_keeps_earlier_valid_pull(self):
        x, second = self.prepare()
        second.close()
        self.deliver(x, second, x.b)

    def test_leaving_only_later_field_keeps_earlier_valid_pull(self):
        x, second = self.prepare()
        x.a.x += 150
        x.a.call(x.a.sample)
        self.deliver(x, second, x.b)

    def test_reverse_publication_keeps_latest_direction_without_replay(self):
        x, second = self.prepare(reverse=True)
        self.deliver(x, second, x.b)

    def test_selected_source_disconnect_during_ground_wait_keeps_other_pull(self):
        x, second = self.prepare()
        self.settle(x, second)
        pending = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertEqual(pending.field_source, second.c.player_combat.lease.token)
        self.assertIsNotNone(pending.ticket)
        second.close()
        gather.ZhenwuGatherLifecycleTests.answer_ground(self, x.a, pending)
        self.deliver(x, second, x.b)

    def test_selected_field_ends_during_ground_wait_keeps_other_pull(self):
        x, second = self.prepare()
        self.settle(x, second)
        pending = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertEqual(pending.field_source, second.c.player_combat.lease.token)
        self.assertIsNotNone(pending.ticket)
        second.dispatch(request(1107006, 1882, 0, actor=second.e.actor, direction=0.))
        self.assertTrue(second.call(lambda: second.e.last_result['accepted']), second.events[-8:])
        gather.ZhenwuGatherLifecycleTests.answer_ground(self, x.a, pending)
        self.deliver(x, second, x.b)


if __name__ == '__main__':
    unittest.main()
