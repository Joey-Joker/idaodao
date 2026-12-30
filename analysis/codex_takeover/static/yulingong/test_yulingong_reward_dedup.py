"""当前已完成震木实例在奖励日志滚动后的领取去重。"""
import copy
import unittest
from types import SimpleNamespace as NS

import dungeon_journal
from native_dungeon_runtime import actor_id
from native_yulingong import (random_reward_items, wood_reward_claimed,
                             wood_reward_open, wood_reward_row)
from native_yulingong_reward import handle_talk
from static.yulingong import test_yulingong_rewards as reward_fixture


class YulingongRewardDedupTests(unittest.TestCase):
    setUp = reward_fixture.YulingongRewardTests.setUp

    def test_completed_instance_reward_is_not_reissued_after_512_other_deliveries(self):
        store = self.mall.store
        proposed = copy.deepcopy(store.state)
        proposed.travel['instance'] = copy.deepcopy(self.context)
        store._commit(proposed)
        self.instances.context = store.state.travel['instance']
        request = reward_fixture.talk_request(self.reward_actor)
        key = dungeon_journal.reward_key(
            f'yulingong:{self.context["id"]}:{self.context["yulingong"]["node_id"]}')

        self.assertIsNotNone(handle_talk(self.instances, request))
        self.assertIn(key, store.state.travel['dungeons']['delivered'])
        self.assertNotIn(key, store.state.travel['dungeons']['pending'])
        completed = copy.deepcopy(store.state.travel['instance'])
        first_count = sum(item.count for item in store.state.items)
        reward = random_reward_items(self.context)
        self.assertEqual(first_count, sum(item['count'] for item in reward))
        self.assertGreater(first_count, 0)

        other_reward = [dict(template=reward[0]['template'], count=1, bound=True)]
        for batch in range(8):
            proposed = copy.deepcopy(store.state)
            for offset in range(64):
                _, created = dungeon_journal.enqueue(
                    proposed, f'wood-dedup-other:{batch * 64 + offset}',
                    10940, 10105649, other_reward, now=1700000001)
                self.assertTrue(created)
            store._commit(proposed)
            self.assertEqual(len(dungeon_journal.claim(store, limit=64)), 64)
        self.assertFalse(store.state.travel['dungeons']['pending'])
        self.assertLessEqual(len(store.state.travel['dungeons']['delivered']), 512)
        self.assertEqual(sum(item.count for item in store.state.items), first_count + 512)
        self.assertEqual(store.state.travel['instance'], completed)

        restored = reward_fixture.TestMall(self.path, policies=self.policies)
        restored.store.wall_clock = lambda: 1700000002
        context = restored.store.state.travel['instance']
        self.assertEqual(context, completed)
        row = wood_reward_row(context)
        self.assertEqual(actor_id(context['id'], row['boss_id']), self.reward_actor)
        self.assertTrue(wood_reward_open(context, restored.store.wall_clock()))
        fresh_instances = NS(context=context, mall=restored, yulingong_reward_claimed=set(),
                             emit=lambda *_args, **_kwargs: None)
        before_items = copy.deepcopy(restored.store.state.items)
        # 奖励 NPC 的生成路径使用同一持久化查询。
        reward_respawned = not wood_reward_claimed(context, restored.store.state.travel)
        retained = key in restored.store.state.travel['dungeons']['delivered']
        handle_talk(fresh_instances, request)

        with self.subTest(boundary='inventory'):
            self.assertEqual(restored.store.state.items, before_items,
                             f'同一已完成实例重复投放奖励；滚动后 key 保留={retained}')
        with self.subTest(boundary='reward_spawn'):
            self.assertFalse(reward_respawned, '同一已领取实例的奖励 NPC 不应重生')
        self.assertLessEqual(len(restored.store.state.travel['dungeons']['delivered']), 512)
        self.assertFalse(restored.store.state.travel['dungeons']['pending'])


if __name__ == '__main__':
    unittest.main()
