"""临时真实 Coordinator 的震木准入、冷却、提交失败和拒绝回归。"""
import copy
import unittest
from unittest.mock import patch

from skill_support import build_cast_failure
from static.dungeons.test_dungeon_runtime import request as cast_request
from static.yulingong import test_yulingong_session as session_fixture


class WoodSkillSessionTests(unittest.TestCase):
    setUp = session_fixture.YulingongSessionTests.setUp
    bind_clocks = session_fixture.YulingongSessionTests.bind_clocks
    req = session_fixture.YulingongSessionTests.req
    load = session_fixture.YulingongSessionTests.load
    enter = session_fixture.YulingongSessionTests.enter
    sample = session_fixture.YulingongSessionTests.sample
    spawn_rows = session_fixture.YulingongSessionTests.spawn_rows

    def prepare_capture_casts(self):
        context, _ = self.enter(self.c, level=1, camp=5, node=1)
        runtime = self.c._dungeon_runtime()
        self.assertEqual(context['map_id'], 41001)
        self.assertEqual(context['yulingong']['wood']['rings'], 5)
        self.sample(self.c, 90000, 90000, 41001)
        runtime.poll_replies()
        return context, runtime

    def issue_capture_cast(self, flow, spell=341015, target=0):
        packets = self.c.handle_request(0x172, cast_request(spell, flow, target=target, actor=self.actor))
        runtime = self.c._dungeon_runtime()
        key = (spell, flow)
        self.assertNotIn(build_cast_failure(*key), packets)
        self.assertIn(key, runtime.casts)
        self.assertEqual(runtime.casts[key]['created'], self.clock())
        self.assertTrue(runtime.casts[key]['accepted'])
        self.assertTrue(runtime.casts[key]['charged'])
        self.assertTrue(runtime.casts[key]['hit'])

    def real_feedback(self, flow, spell=341015):
        packets = self.c.active[0].seen[(spell, flow)]
        self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == 0x15f
                            and int.from_bytes(packet[12:16], 'big') == spell for packet in packets))
        return list(packets)

    def test_preapproved_flows_cannot_both_spend_ring_after_first_starts_cooldown(self):
        _, runtime = self.prepare_capture_casts()
        queued = []
        def defer(packets):
            queued.append(list(packets))
            return []
        # 只延后真实技能回调，保留两个均已 preflight 的竞争窗口。
        with patch.object(self.c, 'accepted_combat', side_effect=defer):
            for flow in (701, 702):
                self.c.handle_request(0x172, cast_request(341015, flow, actor=self.actor))
                self.assertFalse(runtime.casts[(341015, flow)]['accepted'])
        self.assertEqual(len(queued), 2)
        self.assertEqual(queued, [self.real_feedback(701), self.real_feedback(702)])
        receipt_701 = str(runtime.instance) + ':341015:701'
        receipt_702 = str(runtime.instance) + ':341015:702'
        self.assertNotIn(receipt_701, runtime.context['casts'])
        self.assertNotIn(receipt_702, runtime.context['casts'])

        self.c.accepted_combat(queued[0])
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 4)
        self.assertEqual(runtime.cooldowns[341015], self.clock() + 3)
        self.assertIn(receipt_701, runtime.context['casts'])
        self.assertNotIn(receipt_702, runtime.context['casts'])
        self.assertTrue(runtime.casts[(341015, 701)]['hit'])
        self.assertTrue(runtime.casts[(341015, 701)]['charged'])
        after_first = copy.deepcopy(runtime.store.state)

        rejected = self.c.accepted_combat(queued[1])
        self.assertIn(build_cast_failure(341015, 702), rejected)
        self.assertNotIn((341015, 702), runtime.casts)
        actual = (runtime.context['yulingong']['wood']['rings'], list(runtime.context['casts']))
        self.assertEqual(actual, (4, [receipt_701]), 'second preapproved flow must not spend a ring or persist a receipt')
        self.assertEqual(runtime.store.state, after_first)
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 4)
        self.assertEqual(runtime.cooldowns[341015], self.clock() + 3)
        self.assertNotIn(str(runtime.instance) + ':341015:702', runtime.context['casts'])

    def test_ring_commit_failure_keeps_state_and_disk_then_same_feedback_retries(self):
        context, runtime = self.prepare_capture_casts()
        before = copy.deepcopy(runtime.store.state)
        before_bytes = runtime.store.path.read_bytes()
        with patch.object(runtime.store, '_commit', side_effect=OSError('injected store failure')):
            with self.assertRaisesRegex(OSError, 'injected store failure'):
                self.c.handle_request(0x172, cast_request(341015, 711, actor=self.actor))

        self.assertEqual(runtime.store.state, before)
        self.assertEqual(runtime.store.path.read_bytes(), before_bytes)
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 5)
        self.assertNotIn(341015, runtime.cooldowns)
        cast = runtime.casts[(341015, 711)]
        self.assertTrue(cast['accepted'])
        self.assertFalse(cast['charged'])
        self.assertFalse(cast['hit'])
        receipt = str(context['id']) + ':341015:711'
        self.assertNotIn(receipt, runtime.context['casts'])

        # 重试原请求实际生成、尚未完成提交的响应，不构造接受反馈。
        packets = self.c.accepted_combat(self.real_feedback(711))
        self.assertTrue(packets)
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 4)
        self.assertIn(receipt, runtime.context['casts'])
        self.assertNotEqual(runtime.store.path.read_bytes(), before_bytes)
        self.assertEqual(runtime.store.state.travel['instance']['yulingong']['wood']['rings'], 4)
        self.assertEqual(runtime.cooldowns[341015], self.clock() + 3)
        self.assertTrue(runtime.casts[(341015, 711)]['hit'])
        self.assertTrue(runtime.casts[(341015, 711)]['charged'])

    def test_business_rejection_does_not_charge_or_start_cooldown(self):
        context, runtime = self.prepare_capture_casts()
        before = copy.deepcopy(runtime.store.state)
        before_bytes = runtime.store.path.read_bytes()
        receipt = f'{context["id"]}:341015:712'
        cast = None
        accept = self.c.accepted_combat
        def observe(packets):
            nonlocal cast
            cast = runtime.casts[(341015, 712)]
            return accept(packets)

        with patch.object(self.c, 'accepted_combat', side_effect=observe), \
                patch.object(runtime, '_sample', return_value=None):
            rejected = self.c.handle_request(0x172, cast_request(341015, 712, actor=self.actor))

        self.assertIn(build_cast_failure(341015, 712), rejected)
        self.assertEqual(runtime.store.state, before)
        self.assertEqual(runtime.store.path.read_bytes(), before_bytes)
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 5)
        self.assertNotIn(receipt, runtime.context['casts'])
        self.assertNotIn(341015, runtime.cooldowns)
        self.assertTrue(cast['hit'])
        self.assertFalse(cast['charged'])
        self.assertNotIn((341015, 712), runtime.casts)

        # A duplicate accepted result after rejection stays side-effect free.
        self.c.accepted_combat(self.real_feedback(712))
        self.assertEqual(runtime.store.state, before)
        self.assertEqual(runtime.store.path.read_bytes(), before_bytes)
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 5)
        self.assertNotIn(receipt, runtime.context['casts'])
        self.assertNotIn(341015, runtime.cooldowns)

    def test_capture_skills_keep_distinct_cooldowns_and_authorized_recast_is_idempotent(self):
        context, runtime = self.prepare_capture_casts()
        skills = (341015, 341017, 341019)
        cd_keys = tuple(runtime._cd_key(spell) for spell in skills)
        self.assertEqual(len(set(cd_keys)), 3)
        self.assertEqual(cd_keys, skills)

        self.issue_capture_cast(721, spell=341015)
        feedback = self.real_feedback(721, spell=341015)
        self.assertEqual(runtime.cooldowns[cd_keys[0]], self.clock() + 3)
        receipt = f'{context["id"]}:341015:721'
        self.assertEqual(runtime.context['casts'].count(receipt), 1)
        after_accept = copy.deepcopy(runtime.store.state)
        rings = runtime.context['yulingong']['wood']['rings']

        # Replayed accepted feedback is not a second charge, receipt, or CD start.
        self.c.accepted_combat(feedback)
        self.assertEqual(runtime.store.state, after_accept)
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], rings)
        self.assertEqual(runtime.context['casts'].count(receipt), 1)
        self.assertEqual(runtime.cooldowns[cd_keys[0]], self.clock() + 3)

        # A fresh unauthorized request is rejected while the same skill is cooling down.
        rejected = self.c.handle_request(0x172, cast_request(341015, 722, actor=self.actor))
        self.assertIn(build_cast_failure(341015, 722), rejected)
        self.assertNotIn((341015, 722), runtime.casts)

        # The owner-authorized recast is snapshotted at preflight and survives until acceptance.
        with patch('native_bianfu_entry.allows_recast', return_value=True), \
                patch.object(self.c, 'accepted_combat', return_value=[]) as deferred:
            self.c.handle_request(0x172, cast_request(341015, 723, actor=self.actor))
        feedback = self.real_feedback(723)
        deferred.assert_called_once_with(feedback)
        self.assertTrue(runtime.casts[(341015, 723)]['owned_recast'])
        self.assertFalse(runtime.casts[(341015, 723)]['accepted'])
        self.c.accepted_combat(feedback)
        self.assertTrue(runtime.casts[(341015, 723)]['accepted'])
        self.assertTrue(runtime.casts[(341015, 723)]['charged'])
        self.assertTrue(runtime.casts[(341015, 723)]['hit'])
        self.assertEqual(runtime.cooldowns[cd_keys[0]], self.clock() + 3)
        self.assertEqual(runtime.context['casts'].count(f'{context["id"]}:341015:723'), 1)

        # The active 341015 CD must not block the independent zero-CD 341017 key.
        rings_before = runtime.context['yulingong']['wood']['rings']
        self.issue_capture_cast(724, spell=341017)
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], rings_before - 1)
        self.assertEqual(runtime.cooldowns[cd_keys[1]], self.clock())
        self.assertEqual(runtime.cooldowns[cd_keys[0]], self.clock() + 3)

        # 341019 uses its own CD key and can capture a live tree during 341015's CD.
        tree_row = next(row for row in runtime.rows if row['template_id'] == 2692001)
        runtime, _ = self.spawn_rows(self.c, tree_row, context['map_id'])
        tree = next(node for node in runtime.dungeon_units.values()
                    if node['row']['template_id'] == 2692001 and node['visible'] and node['hp'][0] > 0)
        rings_before = runtime.context['yulingong']['wood']['rings']
        self.issue_capture_cast(725, spell=341019, target=tree['actor'])
        self.assertEqual(tree['hp'][0], 0)
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], rings_before - 1)
        self.assertEqual(runtime.cooldowns[cd_keys[2]], self.clock() + 3)
        self.assertEqual(runtime.cooldowns[cd_keys[0]], self.clock() + 3)


if __name__ == '__main__':
    unittest.main()
