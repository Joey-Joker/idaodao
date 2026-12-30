"""当前羽林宫奖励凭证在日志淘汰写入失败时保持原子性。"""
import copy
import unittest
from unittest.mock import patch

import dungeon_journal
from native_yulingong import random_reward_items
from native_yulingong_reward import handle_talk
from static.yulingong import test_yulingong_rewards as reward_fixture


class YulingongRewardRetentionAtomicityTests(unittest.TestCase):
    setUp = reward_fixture.YulingongRewardTests.setUp

    def test_retained_reward_and_rollover_are_atomic_on_replace_failure(self):
        store = self.mall.store
        proposed = copy.deepcopy(store.state)
        proposed.travel['instance'] = copy.deepcopy(self.context)
        store._commit(proposed)
        self.instances.context = store.state.travel['instance']
        wood_key = dungeon_journal.reward_key(
            f'yulingong:{self.context["id"]}:{self.context["yulingong"]["node_id"]}')
        self.assertIsNotNone(handle_talk(
            self.instances, reward_fixture.talk_request(self.reward_actor)))
        self.assertEqual(store.state.travel['dungeons']['delivered'], [wood_key])
        reward = random_reward_items(self.context)
        self.assertEqual(sum(item.count for item in store.state.items),
                         sum(item['count'] for item in reward))

        other_reward = [dict(template=reward[0]['template'], count=1, bound=True)]
        for start in range(0, 511, 64):
            proposed = copy.deepcopy(store.state)
            stop = min(start + 64, 511)
            for index in range(start, stop):
                _, created = dungeon_journal.enqueue(
                    proposed, f'wood-retention-atomicity:{index}',
                    10940, 10105649, other_reward, now=1700000001)
                self.assertTrue(created)
            store._commit(proposed)
            self.assertEqual(len(dungeon_journal.claim(store, limit=64)), stop - start)
        journal = store.state.travel['dungeons']
        self.assertEqual(len(journal['delivered']), 512)
        self.assertEqual(journal['delivered'][0], wood_key)
        self.assertFalse(journal['pending'])
        oldest_other = journal['delivered'][1]

        proposed = copy.deepcopy(store.state)
        pending_key, created = dungeon_journal.enqueue(
            proposed, 'wood-retention-atomicity:retry', 10940, 10105649,
            [dict(template=reward[0]['template'], count=3, bound=True)],
            now=1700000002)
        self.assertTrue(created)
        store._commit(proposed)
        before = copy.deepcopy(store.state)
        before_disk = self.path.read_bytes()
        before_digest = store.persisted_sha256

        with patch('native_inventory_store.os.replace',
                   side_effect=OSError('injected reward retention write failure')) as replace:
            with self.assertRaisesRegex(OSError, 'injected reward retention write failure'):
                dungeon_journal.claim(store, only=pending_key)
        replace.assert_called_once()
        self.assertEqual(replace.call_args.args[1], self.path)
        self.assertEqual(store.state.items, before.items)
        self.assertEqual(store.state.travel['dungeons']['pending'],
                         before.travel['dungeons']['pending'])
        self.assertEqual(store.state.travel['dungeons']['delivered'],
                         before.travel['dungeons']['delivered'])
        self.assertEqual(store.state, before)
        self.assertEqual(store.persisted_sha256, before_digest)
        self.assertEqual(self.path.read_bytes(), before_disk)

        self.assertEqual(dungeon_journal.claim(store, only=pending_key),
                         [before.travel['dungeons']['pending'][pending_key]])
        journal = store.state.travel['dungeons']
        self.assertFalse(journal['pending'])
        self.assertEqual(len(journal['delivered']), 512)
        self.assertIn(wood_key, journal['delivered'])
        self.assertEqual(journal['delivered'].count(pending_key), 1)
        self.assertNotIn(oldest_other, journal['delivered'])
        self.assertEqual(sum(item.count for item in store.state.items),
                         sum(item.count for item in before.items) + 3)
        self.assertEqual(store.state.travel['instance'], before.travel['instance'])

        restored = reward_fixture.TestMall(self.path, policies=self.policies).store
        self.assertEqual(restored.state.items, store.state.items)
        self.assertEqual(restored.state.travel['dungeons'], journal)
        after = copy.deepcopy(restored.state)
        after_disk = self.path.read_bytes()
        self.assertEqual(dungeon_journal.claim(restored, only=pending_key), [])
        self.assertEqual(restored.state, after)
        self.assertEqual(self.path.read_bytes(), after_disk)


if __name__ == '__main__':
    unittest.main()
