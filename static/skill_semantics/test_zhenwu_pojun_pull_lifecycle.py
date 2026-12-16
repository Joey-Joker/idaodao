"""多来源吸附的地形、样本、期限和连接生命周期。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_zhenwu_gather_lifecycle as gather
from static.skill_semantics import test_zhenwu_pojun_pull_overlap as overlap


class PojunPullLifecycleTests(unittest.TestCase):
    def prepare(self):
        f = overlap.PojunPullOverlapTests()
        self.addCleanup(f.doCleanups)
        x, second = f.prepare()
        return f, x, second

    def pending(self, x):
        return x.a.call(lambda: tuple(x.service.relations.pojun_pulls.get(
            x.a.c.player_combat.lease.token, {}).values()))

    def test_later_source_scene_change_keeps_earlier_pull(self):
        from native_travel_catalog import route
        f, x, second = self.prepare()
        second.call(lambda: second.c.transfer_scene(route(39)['location'], prepare=False))
        f.deliver(x, second, x.b)

    def test_receiver_disconnect_cleans_both_pending_pulls(self):
        f, x, second = self.prepare()
        self.assertEqual(len(self.pending(x)), 2)
        token = x.a.c.player_combat.lease.token
        x.a.close()
        self.assertNotIn(token, x.service.relations.pojun_pulls)
        for owner in (x.b, second):
            owner.pump()
        self.assertFalse(any(pulse.target.token == token for queue in x.service.relations.pojun_pulls.values()
                             for pulse in queue.values()))

    def test_all_pending_pulls_expire_without_replaying(self):
        f, x, second = self.prepare()
        deadline = max(pulse.deadline for pulse in self.pending(x))
        f.settle(x, second)
        active = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertIsNotNone(active)
        x.now = deadline + .01
        x.a.call(x.a.sample)
        gather.ZhenwuGatherLifecycleTests.answer_ground(self, x.a, active)
        for _ in range(4):
            x.a.pump()
        self.assertFalse(self.pending(x))
        self.assertIsNone(x.a.call(lambda: x.a.c.player_combat.zhenwu_gather))
        self.assertFalse(any(name == 'player_pojun_gather_issued' for name, _ in x.a.events))

    def test_missing_sample_preserves_candidates_and_original_deadline(self):
        f, x, second = self.prepare()
        pending = self.pending(x)
        with patch.object(x.a.c.world_mobs, '_sample', return_value=None):
            f.settle(x, second)
            self.assertCountEqual(self.pending(x), pending)
            self.assertIsNone(x.a.call(lambda: x.a.c.player_combat.zhenwu_gather))
        x.a.call(x.a.sample)
        f.settle(x, second)
        active = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertIsNotNone(active)
        self.assertEqual(active.until, next(pulse.deadline for pulse in pending if pulse.event == active.event))
        f.deliver(x, second, second)

    def test_failed_ground_keeps_other_direction_and_committed_damage(self):
        f, x, second = self.prepare()
        f.settle(x, second)
        active = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertEqual(active.field_source, second.c.player_combat.lease.token)
        hp = x.a.state()['hp']
        def reject_ground():
            query = x.a.terrain.waiting[active.ticket][1]
            return x.a.terrain.receive(dict(query, kind='npc_height_result', points=[
                dict(point, ok=False) for point in query['points']]))
        self.assertTrue(x.a.call(reject_ground))
        f.deliver(x, second, x.b)
        self.assertEqual(x.a.state()['hp'], hp)
        self.assertTrue(any(name == 'player_pojun_gather_rejected' and row['source_event'] == active.event
                            for name, row in x.a.events))

    def test_leaving_selected_field_during_ground_wait_keeps_other_direction(self):
        f, x, second = self.prepare()
        f.settle(x, second)
        active = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertEqual(active.field_source, second.c.player_combat.lease.token)
        x.a.x += 150
        x.a.call(x.a.sample)
        gather.ZhenwuGatherLifecycleTests.answer_ground(self, x.a, active)
        f.deliver(x, second, x.b)

    def test_each_source_replaces_its_older_pending_pulse(self):
        f, x, second = self.prepare()
        prior = {pulse.event for pulse in self.pending(x)}
        with patch('native_player_combat_pojun_field.poll_pull'):
            f.settle(x, second)
            x.advance(1.05, extra=(second,))
            f.settle(x, second)
        pending = self.pending(x)
        self.assertEqual(len(pending), 2)
        self.assertEqual({pulse.source.actor for pulse in pending}, {x.b.e.actor, second.e.actor})
        self.assertFalse(prior.intersection(pulse.event for pulse in pending))
        self.assertTrue(all(x.now < pulse.deadline for pulse in pending))
        f.deliver(x, second, second)

    def test_later_published_pulse_survives_delivery_of_current_direction(self):
        f = overlap.PojunPullOverlapTests()
        self.addCleanup(f.doCleanups)
        x, second = f.prepare(publish_second=False)
        for _ in range(8):
            x.a.pump()
            x.b.pump()
        first = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertEqual(first.field_source, x.b.c.player_combat.lease.token)
        self.assertIsNotNone(first.ticket)
        f.settle(x, second)
        later, = self.pending(x)
        self.assertEqual(later.source.actor, second.e.actor)
        gather.ZhenwuGatherLifecycleTests.answer_ground(self, x.a, first)
        x.a.pump()
        self.assertEqual([pulse.event for pulse in self.pending(x)], [later.event])
        f.settle(x, second)
        active = x.a.call(lambda: x.a.c.player_combat.zhenwu_gather)
        self.assertEqual(active.event, later.event)
        self.assertIsNotNone(active.ticket)
        gather.ZhenwuGatherLifecycleTests.answer_ground(self, x.a, active)
        f.settle(x, second)
        issued = [row for name, row in x.a.events if name == 'player_pojun_gather_issued']
        self.assertEqual([row['source_event'] for row in issued], [first.event, later.event])
        self.assertFalse(self.pending(x))
        self.assertIsNone(x.a.call(lambda: x.a.c.player_combat.zhenwu_gather))


if __name__ == '__main__':
    unittest.main()
