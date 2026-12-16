"""挑战凭证淘汰后，重新获准的羽林宫挑战使用独立实例和奖励身份。"""
import copy
import hashlib
import struct
import unittest
from types import SimpleNamespace as NS

import dungeon_journal
from travel_state import receipt
from static.yulingong import test_yulingong as entry_fixture
from static.yulingong import test_yulingong_rewards as reward_fixture


class YulingongInstanceIdentityTests(unittest.TestCase):
    setUp = reward_fixture.YulingongRewardTests.setUp

    def finish_fire(self, proposed):
        from native_yulingong import prepare_victory
        from yulingong_fire import action

        context = proposed.travel['instance']
        rows = entry_fixture.battle_rows(context)
        now = int(self.mall.store.wall_clock())
        for row in rows:
            entry_fixture.prepare_death(
                proposed, rows, entry_fixture.actor_id(context['id'], row['boss_id']), now=now)
        self.assertEqual(context['phase'], 'active')
        action(proposed, 'start', now)
        for _ in range(5):
            while context['yulingong']['fire']['temp'] < 830:
                action(proposed, 'heat', now)
            action(proposed, 'forge', now)
        prepare_victory(proposed, rows, now=now)

    def test_readmitted_request_after_history_eviction_gets_new_instance_and_reward(self):
        mall = self.mall
        store = mall.store
        role = dict(entry_fixture.ROLE, level=130)
        c = NS(role=role, active=(None, None, mall), session_nonce='ylg-instance-history',
               scene_ready=True, dungeon=object(), npcs=NS(scene=1, map_id=10012))
        begin = lambda location, *, prepare, instance_id=0: [b'scene'] if prepare else []
        emit = lambda *_args, **_kwargs: None
        c.travel = entry_fixture.Travel(
            mall, role, c.session_nonce, emit, begin,
            dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0))
        c.instances = entry_fixture.Instances(
            mall, role, c.travel, c.npcs, c.session_nonce, emit)
        c.instances.before_leave = lambda: []
        service = entry_fixture.Yulingong(c, emit, wall_clock=store.wall_clock)
        wire = entry_fixture.wire
        inner = entry_fixture.request(wire.CHALLENGE, struct.pack('>4iB', 1, 0, 0, 0, 0))
        token = hashlib.sha256(c.session_nonce.encode() + inner).hexdigest()
        cost = int(entry_fixture.node_at(1, 1, 1)['Tili'])

        packets = service.handle_request(wire.CHALLENGE, inner)
        self.assertEqual(packets[0], wire.challenge_reply(1, 1, 1, 0, mall.actor))
        self.assertIn(b'scene', packets)
        self.assertTrue(c.travel.loaded(43001, 2))
        first = copy.deepcopy(store.state.travel['instance'])
        self.assertFalse(first['yulingong']['training'])
        self.assertEqual(store.state.travel['yulingong']['stamina'], 100 - cost)

        proposed = copy.deepcopy(store.state)
        self.finish_fire(proposed)
        store._commit(proposed)
        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        first_key = dungeon_journal.reward_key(f'yulingong:{first["id"]}:1')
        first_reward = reward_fixture.random_reward_items(first)
        self.assertTrue(first_reward)
        self.assertEqual(store.state.travel['dungeons']['pending'][first_key]['items'],
                         first_reward)
        self.assertEqual(len(dungeon_journal.claim(store, only=first_key)), 1)
        self.assertEqual(sum(item.count for item in store.state.items),
                         sum(item['count'] for item in first_reward))
        self.assertIn(first_key, store.state.travel['dungeons']['delivered'])

        quit_inner = entry_fixture.request(wire.QUIT, struct.pack('>i', 0))
        self.assertIn(b'scene', service.handle_request(wire.QUIT, quit_inner))
        self.assertIsNone(store.state.travel['instance'])
        return_map = store.state.travel['pending']['target']['map_id']
        self.assertTrue(c.travel.loaded(return_map, 3))
        self.assertTrue(c.instances._seen(inner))

        proposed = copy.deepcopy(store.state)
        for index in range(256):
            other_token = hashlib.sha256(f'ylg-other-success:{index}'.encode()).hexdigest()
            receipt(proposed.travel, other_token, 'complete')
        store._commit(proposed)
        self.assertEqual(len(store.state.travel['history']), 256)
        self.assertNotIn(token, store.state.travel['history'])
        self.assertFalse(c.instances._seen(inner))
        self.assertIn(first_key, store.state.travel['dungeons']['delivered'])

        packets = service.handle_request(wire.CHALLENGE, inner)
        self.assertEqual(packets[0], wire.challenge_reply(1, 1, 1, 0, mall.actor))
        self.assertIn(b'scene', packets)
        self.assertEqual(store.state.travel['pending']['token'], token)
        self.assertTrue(c.travel.loaded(43001, 4))
        second = copy.deepcopy(store.state.travel['instance'])
        self.assertEqual(second['phase'], 'active')
        self.assertFalse(second['yulingong']['training'])
        self.assertEqual(store.state.travel['yulingong']['stamina'], 100 - 2 * cost)
        with self.subTest(boundary='instance_identity'):
            self.assertNotEqual(second['id'], first['id'], '重新付费获准的挑战复用了旧实例 ID')

        before_count = sum(item.count for item in store.state.items)
        proposed = copy.deepcopy(store.state)
        self.finish_fire(proposed)
        store._commit(proposed)
        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        second_key = dungeon_journal.reward_key(f'yulingong:{second["id"]}:1')
        second_reward = reward_fixture.random_reward_items(second)
        self.assertTrue(second_reward)
        queued = second_key in store.state.travel['dungeons']['pending']
        claimed = dungeon_journal.claim(store, only=second_key)
        added_count = sum(item.count for item in store.state.items) - before_count
        with self.subTest(boundary='random_reward'):
            self.assertEqual(
                (queued, len(claimed), added_count),
                (True, 1, sum(item['count'] for item in second_reward)),
                f'新场奖励受旧凭证阻止；奖励 key 相同={second_key == first_key}')
        self.assertIn(first_key, store.state.travel['dungeons']['delivered'])


if __name__ == '__main__':
    unittest.main()
