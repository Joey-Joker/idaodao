import copy
import struct
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from dungeon_journal import enqueue, reward_key
from native_dungeon_runtime import DungeonRuntime, actor_id
from native_items import NormalItem
from native_mall_catalog import MallCatalog
import native_purchase_store
from native_yulingong import random_reward_items, wood_reward_row
from native_yulingong_reward import handle_talk
from static.tianbofu.test_tianbofu import ACTOR, POLICIES, TestMall
from yulingong_catalog import resources


def talk_request(npc):
    return struct.pack('>IIIIQI', 36, 0xCDC, 0, 1, ACTOR, 0xCDC) + struct.pack('>Q', npc)


def wood_context():
    node = resources()['node_catalog']['17']
    boss_actor = actor_id(123, 74)
    return dict(id=123, map_id=41001, plane_id=41001, phase='complete', dead=[boss_actor],
        yulingong=dict(level=1, camp_pos=5, node_pos=1, node_id=int(node['Id']), training=False,
            double_drop=0, wave=1, wood=dict(phase='complete', score=70, rings=0, captured=[],
                baby_buffs=0, reward_tier='high', reward_until=1700000600,
                boss_actor=boss_actor)))


def inventory_counts(items):
    counts = Counter()
    for item in items:
        counts[item.template_id] += item.count
    return counts


class RewardInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        reward_ids = {reward_id for node in resources()['node_catalog'].values()
                      for column in ('RandomReward1Id', 'RandomReward2Id')
                      for reward_id in node[column].split(';')}
        templates = {template for reward_id in reward_ids
                     for template in resources()['common_rewards'][reward_id]['m_nItemIdArray']}
        self.policies = dict(POLICIES)
        self.policies.update({template: self.catalog.policies[template] for template in templates})
        self.path = Path(self.temp.name) / 'role.json'
        self.mall = TestMall(self.path, policies=self.policies)
        self.mall.store.wall_clock = lambda: 1700000000
        self.context = wood_context()
        self.events = []
        self.instances = NS(context=self.context, mall=self.mall, yulingong_reward_claimed=set(),
                            emit=lambda *args, **kwargs: self.events.append((args, kwargs)))
        row = wood_reward_row(self.context)
        self.reward_actor = actor_id(self.context['id'], row['boss_id'])

    @staticmethod
    def opcodes(packets):
        return [struct.unpack_from('>I', packet, 4)[0] for packet in packets]

    def test_all_authored_tiers_and_planes_select_the_nine_reward_npcs(self):
        templates = {wood_reward_row(context)['template_id']
                     for plane in (41001, 41002, 41003) for score in (0, 40, 70)
                     for context in [self.context_for(plane, score)]}
        self.assertEqual(templates, set(range(2692101, 2692110)))

    @staticmethod
    def context_for(plane, score):
        node = next(row for row in resources()['node_catalog'].values()
                    if row['PlaneId'] == str(plane))
        tier = 'high' if score >= 70 else 'medium' if score >= 40 else 'low'
        return dict(id=123, plane_id=plane, map_id=plane, phase='complete', dead=[actor_id(123, 74)],
            yulingong=dict(level=1, camp_pos=1, node_pos=1, node_id=int(node['Id']), training=False,
                double_drop=0, wave=1, wood=dict(phase='complete', score=score, rings=0, captured=[],
                    baby_buffs=0, reward_tier=tier, reward_until=1700000600,
                    boss_actor=actor_id(123, 74))))

    def test_reward_talk_delivers_items_once_including_after_restart(self):
        expected = Counter()
        for item in random_reward_items(self.context):
            expected[item['template']] += item['count']
        key = reward_key('yulingong:123:17')

        packets = handle_talk(self.instances, talk_request(self.reward_actor))

        self.assertEqual(self.opcodes(packets[:3]), [0xCE5, 0xCEF, 0x597])
        self.assertEqual(self.opcodes(packets[-1:]), [0x1343])
        self.assertEqual(inventory_counts(self.mall.store.state.items), expected)
        journal = self.mall.store.state.travel['dungeons']
        self.assertNotIn(key, journal['pending'])
        self.assertIn(key, journal['delivered'])
        self.assertEqual(len(self.instances.yulingong_reward_claimed), 1)
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0][0], ('yulingong_reward_interacted',))

        before = copy.deepcopy(self.mall.store.state.items)
        repeated = handle_talk(self.instances, talk_request(self.reward_actor))
        self.assertEqual(self.opcodes(repeated), [0xCE5, 0xCEF, 0x597])
        self.assertEqual(self.mall.store.state.items, before)
        self.assertEqual(len(self.events), 1)

        reopened = TestMall(self.path, policies=self.policies)
        reopened.store.wall_clock = lambda: 1700000000
        restarted_instances = NS(context=self.context, mall=reopened, yulingong_reward_claimed=set(),
                                 emit=lambda *_args, **_kwargs: self.fail('重复领取不应再次发事件'))
        handle_talk(restarted_instances, talk_request(self.reward_actor))
        self.assertEqual(reopened.store.state.items, before)
        self.assertIn(key, reopened.store.state.travel['dungeons']['delivered'])

    def test_every_reward_npc_delivers_authored_items_with_real_policies(self):
        for plane in (41001, 41002, 41003):
            for score in (0, 40, 70):
                with self.subTest(plane=plane, score=score):
                    context = self.context_for(plane, score)
                    target = actor_id(context['id'], wood_reward_row(context)['boss_id'])
                    save_path = Path(self.temp.name) / f'role-{plane}-{score}.json'
                    mall = TestMall(save_path, policies=self.policies)
                    mall.store.wall_clock = lambda: 1700000000
                    instances = NS(context=context, mall=mall, yulingong_reward_claimed=set(),
                                   emit=lambda *_args, **_kwargs: None)
                    expected = Counter()
                    for item in random_reward_items(context):
                        expected[item['template'], int(item['bound'])] += item['count']
                    handle_talk(instances, talk_request(target))
                    reopened = TestMall(save_path, policies=self.policies)
                    actual = Counter()
                    for item in reopened.store.state.items:
                        actual[item.template_id, item.flags] += item.count
                    self.assertEqual(actual, expected)
                    self.assertEqual(mall.live_items, reopened.store.state.items)

    def test_reward_can_be_claimed_just_before_expiry(self):
        self.mall.store.wall_clock = lambda: 1700000599.999
        packets = handle_talk(self.instances, talk_request(self.reward_actor))
        self.assertIn(0x3E82, self.opcodes(packets))
        self.assertTrue(self.mall.store.state.items)
        saved = self.path.read_bytes()
        self.mall.store.wall_clock = lambda: 1700000600
        self.assertIsNone(handle_talk(self.instances, talk_request(self.reward_actor)))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(len(self.events), 1)

    def test_queue_write_failure_leaves_no_claim_and_retry_delivers_once(self):
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('reward queue disk failure')):
            with patch('native_yulingong_reward.build_system_chat') as notice:
                with self.assertRaisesRegex(OSError, 'reward queue disk failure'):
                    handle_talk(self.instances, talk_request(self.reward_actor))
                notice.assert_not_called()
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.mall.live_items, [])
        self.assertEqual(self.instances.yulingong_reward_claimed, set())
        self.assertEqual(self.events, [])
        handle_talk(self.instances, talk_request(self.reward_actor))
        delivered = self.path.read_bytes()
        handle_talk(self.instances, talk_request(self.reward_actor))
        self.assertEqual(self.path.read_bytes(), delivered)
        self.assertEqual(len(self.events), 1)
        reopened = TestMall(self.path, policies=self.policies)
        self.assertEqual(reopened.store.state.items, self.mall.live_items)

    def test_delivery_write_failure_keeps_exact_queue_for_restart_retry(self):
        original_write = native_purchase_store._replace_purchase_bytes
        writes = []

        def fail_delivery(save_path, data):
            writes.append(data)
            if len(writes) == 2:
                raise OSError('reward delivery disk failure')
            return original_write(save_path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_delivery):
            with patch('native_yulingong_reward.build_system_chat') as notice:
                with self.assertRaisesRegex(OSError, 'reward delivery disk failure'):
                    handle_talk(self.instances, talk_request(self.reward_actor))
                notice.assert_not_called()
        self.assertEqual(len(writes), 2)
        key = reward_key('yulingong:123:17')
        journal = self.mall.store.state.travel['dungeons']
        self.assertEqual(journal['pending'][key]['items'], random_reward_items(self.context))
        self.assertEqual(journal['delivered'], [])
        self.assertEqual(self.mall.store.state.items, [])
        self.assertEqual(self.mall.live_items, [])
        self.assertEqual(self.instances.yulingong_reward_claimed, set())
        self.assertEqual(self.events, [])
        reopened = TestMall(self.path, policies=self.policies)
        reopened.store.wall_clock = lambda: 1700000000
        self.assertEqual(reopened.store.state.travel['dungeons'], journal)
        self.instances.mall = reopened
        with patch('native_yulingong.random_reward_items', return_value=[]):
            handle_talk(self.instances, talk_request(self.reward_actor))
        expected = Counter()
        for item in journal['pending'][key]['items']:
            expected[item['template']] += item['count']
        self.assertEqual(inventory_counts(reopened.store.state.items), expected)
        delivered = self.path.read_bytes()
        handle_talk(self.instances, talk_request(self.reward_actor))
        self.assertEqual(self.path.read_bytes(), delivered)
        self.assertEqual(len(self.events), 1)
        persisted = TestMall(self.path, policies=self.policies)
        self.assertEqual(persisted.store.state.items, reopened.live_items)
        self.assertEqual(persisted.store.state.travel['dungeons']['pending'], {})
        self.assertEqual(persisted.store.state.travel['dungeons']['delivered'], [key])

    def test_full_and_partial_bag_queue_survives_restart_and_expiry_until_auto_delivery(self):
        for occupied in (31, 32):
            with self.subTest(occupied=occupied):
                save_path = Path(self.temp.name) / f'full-{occupied}.json'
                items = [NormalItem(100, 1000 + index, 1, index)
                         for index in range(occupied)]
                mall = TestMall(save_path, policies=self.policies, items=items)
                mall.store.wall_clock = lambda: 1700000000
                mall.store._commit(copy.deepcopy(mall.store.state))
                events = []
                instances = NS(context=self.context, mall=mall, yulingong_reward_claimed=set(),
                               emit=lambda *args, **kwargs: events.append((args, kwargs)))
                key = reward_key('yulingong:123:17')
                selected = random_reward_items(self.context)
                self.assertGreater(len({item['template'] for item in selected}), 32 - occupied)
                packets = handle_talk(instances, talk_request(self.reward_actor))
                self.assertEqual(self.opcodes(packets), [0xCE5, 0xCEF, 0x597, 0x1343])
                self.assertEqual(mall.store.state.items, items)
                self.assertEqual(mall.live_items, items)
                journal = mall.store.state.travel['dungeons']
                self.assertEqual(journal['pending'][key]['items'], selected)
                self.assertEqual(journal['delivered'], [])
                self.assertEqual(instances.yulingong_reward_claimed, set())
                self.assertEqual(events, [])
                saved = save_path.read_bytes()
                with patch('native_yulingong.random_reward_items', return_value=[]):
                    handle_talk(instances, talk_request(self.reward_actor))
                self.assertEqual(save_path.read_bytes(), saved)
                reopened = TestMall(save_path, policies=self.policies)
                self.assertEqual(reopened.store.state.travel['dungeons'], journal)
                reopened.store.wall_clock = lambda: 1700000601
                instances.mall = reopened
                self.assertIsNone(handle_talk(instances, talk_request(self.reward_actor)))
                self.assertEqual(save_path.read_bytes(), saved)
                proposed = copy.deepcopy(reopened.store.state)
                proposed.items = []
                reopened.store._commit(proposed)
                runtime = object.__new__(DungeonRuntime)
                runtime.c = NS(active=(None, None, reopened))
                runtime.clock = lambda: 100.0
                runtime.claim_at = 0
                runtime.notified_pending = set()
                runtime.emit = instances.emit
                delivered = runtime._reward_poll()
                self.assertEqual(self.opcodes(delivered), [0x3E82, 0x1343])
                expected = Counter()
                for item in selected:
                    expected[item['template']] += item['count']
                self.assertEqual(inventory_counts(reopened.store.state.items), expected)
                self.assertEqual(reopened.live_items, reopened.store.state.items)
                persisted = TestMall(save_path, policies=self.policies)
                self.assertEqual(persisted.store.state.items, reopened.live_items)
                self.assertEqual(persisted.store.state.travel['dungeons']['pending'], {})
                self.assertEqual(persisted.store.state.travel['dungeons']['delivered'], [key])
                self.assertEqual(len(events), 1)
                self.assertEqual(events[0][0], ('dungeon_rewards_delivered',))
                saved = save_path.read_bytes()
                runtime.clock = lambda: 103.0
                self.assertEqual(runtime._reward_poll(), [])
                self.assertEqual(save_path.read_bytes(), saved)
                self.assertEqual(len(events), 1)

    def test_interaction_claims_only_its_own_pending_reward(self):
        proposed = copy.deepcopy(self.mall.store.state)
        other_key, _ = enqueue(proposed, 'another-dungeon-reward', 10940, 1,
                               [dict(template=100, count=3, bound=False)], now=1700000000)
        self.mall.store._commit(proposed)
        other = copy.deepcopy(proposed.travel['dungeons']['pending'][other_key])
        handle_talk(self.instances, talk_request(self.reward_actor))
        journal = self.mall.store.state.travel['dungeons']
        self.assertEqual(journal['pending'], {other_key: other})
        self.assertEqual(journal['delivered'], [reward_key('yulingong:123:17')])
        self.assertNotIn(100, inventory_counts(self.mall.store.state.items))

    def test_other_npc_training_and_failed_event_do_not_claim(self):
        self.assertIsNone(handle_talk(self.instances, talk_request(self.reward_actor + 1)))

        self.context['yulingong']['training'] = True
        self.assertIsNone(handle_talk(self.instances, talk_request(self.reward_actor)))
        self.context['yulingong']['training'] = False

        self.context['yulingong']['wood']['phase'] = 'failed'
        self.assertIsNone(handle_talk(self.instances, talk_request(self.reward_actor)))

        self.assertEqual(self.mall.store.state.items, [])
        self.assertNotIn('dungeons', self.mall.store.state.travel)
        self.assertEqual(self.events, [])

    def test_reward_talk_expires_at_reward_until(self):
        self.mall.store.wall_clock = lambda: 1700000600
        self.assertIsNone(handle_talk(self.instances, talk_request(self.reward_actor)))
        self.assertEqual(self.mall.store.state.items, [])
        self.assertNotIn('dungeons', self.mall.store.state.travel)

    def test_completed_nonwood_instance_does_not_open_reward_interaction(self):
        self.context['yulingong'].pop('wood')
        self.assertIsNone(handle_talk(self.instances, talk_request(self.reward_actor)))
        self.assertEqual(self.mall.store.state.items, [])
        self.assertNotIn('dungeons', self.mall.store.state.travel)


if __name__ == '__main__':
    unittest.main()
