"""震木已领取奖励在切实例回滚时保留投递凭证。"""
import copy
import struct
import unittest

from static.yulingong import test_yulingong_session as session_fixture
import dungeon_journal
from intro_protocol import build_generic_event
import yulingong_protocol as wire
from native_dungeon_runtime import actor_id
from native_yulingong import random_reward_items, wood_reward_row
from yulingong_catalog import wood_event
from npc_protocol import build_npc_leave


class YulingongRewardRollbackTests(unittest.TestCase):
    def setUp(self):
        self.game = session_fixture.YulingongSessionTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.c = self.game.c

    def test_claimed_wood_reward_survives_previous_instance_rollback_after_log_rollover(self):
        completed = self.game.complete_wood()
        identity = f'yulingong:{completed["id"]}:{completed["yulingong"]["node_id"]}'
        wood_key = dungeon_journal.reward_key(identity)

        self.c, scene = self.game.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']),
                         (completed['map_id'], completed['id']))
        self.game.load(self.c, completed['map_id'])
        runtime = self.c._dungeon_runtime()
        reward = wood_reward_row(runtime.context)
        reward_actor = actor_id(completed['id'], reward['boss_id'])
        self.game.spawn_rows(self.c, reward, completed['map_id'])
        self.assertIn(reward_actor, runtime.dungeon_units)

        talk = self.game.req(0xCDC, struct.pack('>Q', reward_actor))
        packets = self.c.handle_request(0xCDC, talk)
        self.assertIn(build_npc_leave(reward_actor), packets)
        store = self.c.active[2].store
        self.assertEqual(store.state.travel['dungeons']['delivered'].count(wood_key), 1)
        claimed_items = copy.deepcopy(store.state.items)

        stamina_before_entry = store.state.travel['yulingong']['stamina']
        previous_instance = copy.deepcopy(store.state.travel['instance'])
        request = self.game.req(wire.CHALLENGE, struct.pack('>4iB', 1, 0, 0, 0, 0))
        entry_packets = self.c.handle_request(wire.CHALLENGE, request)
        self.assertIn(wire.CHALLENGE_REPLY,
                      [session_fixture.all65_fixture.f.op(packet) for packet in entry_packets])
        travel = store.state.travel
        pending = travel['pending']
        self.assertEqual(pending['scope'], 'instance_enter')
        self.assertEqual(pending['previous_instance'], previous_instance)
        self.assertEqual(previous_instance['id'], completed['id'])
        self.assertEqual(travel['instance']['phase'], 'loading')

        filler_items = random_reward_items(completed)
        self.assertTrue(filler_items)
        filler_item = copy.deepcopy(filler_items[0])
        filler_item['count'] = 1
        proposed = copy.deepcopy(store.state)
        for index in range(512):
            _, created = dungeon_journal.enqueue(
                proposed, f'wood-rollback-log-rollover:{completed["id"]}:{index}',
                completed['map_id'], 1, [filler_item],
                now=int(store.wall_clock()))
            self.assertTrue(created)
        store._commit(proposed)
        claimed = dungeon_journal.claim(store, limit=512)
        self.assertEqual(len(claimed), 512)
        journal = store.state.travel['dungeons']
        self.assertLessEqual(len(journal['delivered']), 512)
        self.assertIn(wood_key, journal['delivered'])

        self.game.clock.advance(60)
        packets = self.c.poll_replies()
        self.assertTrue(any(session_fixture.all65_fixture.f.op(packet) == 0x3fd
                            for packet in packets))
        restored = store.state.travel
        self.assertEqual(restored['instance'], previous_instance)
        self.assertIsNone(restored['pending'])
        self.assertEqual(restored['yulingong']['stamina'], stamina_before_entry)
        self.assertEqual(restored['dungeons']['delivered'].count(wood_key), 1)

        self.c, scene = self.game.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']),
                         (completed['map_id'], completed['id']))
        loaded = self.game.load(self.c, completed['map_id'])
        event = wood_event(completed['plane_id'])
        panel = build_generic_event(0, event['logic_id'], event['callbacks']['reward_panel'])
        self.assertNotIn(panel, loaded)
        runtime = self.c._dungeon_runtime()
        reward = wood_reward_row(runtime.context)
        reward_actor = actor_id(completed['id'], reward['boss_id'])
        self.game.sample(self.c, reward['position']['x'], reward['position']['y'],
                         completed['map_id'])
        self.c.poll_replies()
        self.c.poll_replies()
        runtime.poll_replies()
        self.assertNotIn(reward_actor, runtime.dungeon_units)

        saved_items = copy.deepcopy(self.c.active[2].store.state.items)
        self.c.handle_request(0xCDC, self.game.req(0xCDC, struct.pack('>Q', reward_actor)))
        saved = self.c.active[2].store.state
        self.assertEqual(saved.items, saved_items)
        self.assertNotEqual(saved.items, claimed_items)
        self.assertEqual(saved.travel['dungeons']['delivered'].count(wood_key), 1)
        self.assertLessEqual(len(saved.travel['dungeons']['delivered']), 512)


if __name__ == '__main__':
    unittest.main()
