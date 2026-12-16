"""用临时存档验证羽林宫领奖迁移、重连与写盘失败后的恢复。"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static')]

from native_purchase_store import PurchaseError, VERSION
from native_travel import Travel
from native_yulingong import wood_reward_open
from static.yulingong.test_yulingong_rewards import wood_context
from test_native_shenbing import POLICIES, ROLE, TestMall
from yulingong_state import FORGE_SAVE_VERSION, REWARD_SAVE_VERSION, SAVE_VERSION, initial


class YulingongStateRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.now = 1700000000
        self.context = wood_context()
        self.origin = copy.deepcopy(self.context['origin'])
        self.deadline = self.context['yulingong']['wood']['reward_until']
        self.policies = dict(POLICIES)
        self.events = []
        self.mall = self.reopen()
        proposed = copy.deepcopy(self.mall.store.state)
        proposed.travel.update(location=self.origin, instance=copy.deepcopy(self.context),
                               yulingong=initial(self.now - 864))
        proposed.travel['yulingong'].update(stamina=57, cleared_nodes=[1, 2, 13, 17])
        proposed.powers[0] = (180, proposed.powers[0][1])
        self.mall.store._commit(proposed)
        self.progress = copy.deepcopy(proposed.travel['yulingong'])

    def reopen(self):
        mall = TestMall(self.path, policies=self.policies)
        mall.store.wall_clock = lambda: self.now
        return mall

    def emit(self, event, **values):
        self.events.append((event, values))

    def reconnect(self, mall, nonce):
        return Travel(mall, ROLE, nonce, self.emit, lambda *_a, **_k: [], self.origin)

    def assert_no_temporary_save(self):
        self.assertEqual(list(self.path.parent.glob('role.json.*.tmp')), [])

    def test_legacy_completed_save_returns_home_without_reopening_rewards(self):
        document = json.loads(self.path.read_text(encoding='utf-8'))
        document['version'] = SAVE_VERSION
        del document['travel']['yulingong']['forge_total_score']
        del document['travel']['instance']['yulingong']['wood']['reward_until']
        self.path.write_text(json.dumps(document), encoding='utf-8')
        legacy_bytes = self.path.read_bytes()
        restored = self.reopen()
        self.assertEqual(self.path.read_bytes(), legacy_bytes)
        before = copy.deepcopy(restored.store.state)
        expected_progress = dict(self.progress, forge_total_score=20)
        self.assertEqual(before.travel['yulingong'], expected_progress)
        self.assertFalse(wood_reward_open(before.travel['instance'], self.now))

        travel = self.reconnect(restored, 'legacy-reconnect')

        expected = copy.deepcopy(before)
        expected.travel['instance'] = None
        expected.travel['location'] = self.origin
        self.assertEqual(restored.store.state, expected)
        self.assertEqual(travel.location, self.origin)
        self.assertEqual(travel.restored_instance_id, 0)
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['version'], VERSION)
        reopened = self.reopen()
        self.assertEqual(reopened.store.state.travel, expected.travel)
        self.assertEqual(reopened.store.state.items, before.items)
        self.assertEqual(reopened.store.state.wallets, before.wallets)
        self.assertEqual(reopened.store.state.travel['yulingong'], expected_progress)
        self.assertNotIn('dungeons', reopened.store.state.travel)

    def test_new_progress_and_reward_deadline_obey_their_save_version_gates(self):
        original = json.loads(self.path.read_text(encoding='utf-8'))
        for version, message in ((SAVE_VERSION - 1, '进度需要对应的存档版本'),
                                 (REWARD_SAVE_VERSION - 1, '震木事件状态错误')):
            with self.subTest(version=version):
                document = copy.deepcopy(original)
                document['version'] = version
                del document['travel']['yulingong']['forge_total_score']
                self.path.write_text(json.dumps(document), encoding='utf-8')
                before = self.path.read_bytes()
                with self.assertRaisesRegex(PurchaseError, message):
                    self.reopen()
                self.assertEqual(self.path.read_bytes(), before)

    def test_legacy_forge_score_migration_is_not_repeated_on_second_login(self):
        original = json.loads(self.path.read_text(encoding='utf-8'))
        expected_progress = dict(self.progress, forge_total_score=20)
        for version in (SAVE_VERSION, REWARD_SAVE_VERSION):
            with self.subTest(version=version):
                document = copy.deepcopy(original)
                document['version'] = version
                del document['travel']['yulingong']['forge_total_score']
                if version < REWARD_SAVE_VERSION:
                    del document['travel']['instance']['yulingong']['wood']['reward_until']
                self.path.write_text(json.dumps(document), encoding='utf-8')
                legacy_bytes = self.path.read_bytes()

                restored = self.reopen()

                self.assertEqual(restored.store.state.travel['yulingong'], expected_progress)
                self.assertEqual(self.path.read_bytes(), legacy_bytes)
                self.reconnect(restored, f'forge-migration-first-{version}')
                persisted = json.loads(self.path.read_text(encoding='utf-8'))
                self.assertEqual(persisted['version'], VERSION)
                self.assertEqual(persisted['travel']['yulingong'], expected_progress)

                second = self.reopen()
                self.assertEqual(second.store.state.travel['yulingong'], expected_progress)
                self.reconnect(second, f'forge-migration-second-{version}')
                reloaded = self.reopen().store.state
                self.assertEqual(reloaded.travel['yulingong'], expected_progress)
                self.assertEqual(reloaded.wallets, restored.store.state.wallets)
                self.assertEqual(reloaded.items, restored.store.state.items)
                if version >= REWARD_SAVE_VERSION:
                    self.assertEqual(reloaded.travel['instance']['yulingong']['wood']['reward_until'],
                                     self.deadline)
                else:
                    self.assertIsNone(reloaded.travel['instance'])

    def test_forge_score_is_required_in_new_saves_and_forbidden_in_legacy_saves(self):
        original = json.loads(self.path.read_text(encoding='utf-8'))
        for version in (SAVE_VERSION, REWARD_SAVE_VERSION, FORGE_SAVE_VERSION):
            with self.subTest(version=version):
                document = copy.deepcopy(original)
                document['version'] = version
                if version >= FORGE_SAVE_VERSION:
                    del document['travel']['yulingong']['forge_total_score']
                if version < REWARD_SAVE_VERSION:
                    del document['travel']['instance']['yulingong']['wood']['reward_until']
                self.path.write_text(json.dumps(document), encoding='utf-8')
                before = self.path.read_bytes()
                with self.assertRaisesRegex(PurchaseError, '东陵羽林宫存档字段错误'):
                    self.reopen()
                self.assertEqual(self.path.read_bytes(), before)

    def test_forge_score_integer_bounds_and_boolean_rejection(self):
        original = json.loads(self.path.read_text(encoding='utf-8'))
        for score in (0, 2**31 - 1, -1, 2**31, False, True):
            with self.subTest(score=score, value_type=type(score).__name__):
                document = copy.deepcopy(original)
                document['travel']['yulingong']['forge_total_score'] = score
                self.path.write_text(json.dumps(document), encoding='utf-8')
                before = self.path.read_bytes()
                if type(score) is int and 0 <= score < 2**31:
                    restored = self.reopen()
                    self.assertEqual(restored.store.state.travel['yulingong']['forge_total_score'], score)
                else:
                    with self.assertRaisesRegex(PurchaseError, '东陵羽林宫锻造积分存档错误'):
                        self.reopen()
                self.assertEqual(self.path.read_bytes(), before)

    def test_repeated_reward_resume_preserves_deadline_until_the_exact_cutoff(self):
        before = copy.deepcopy(self.mall.store.state)
        for now, nonce in ((self.now + 30, 'reconnect-first'),
                           (self.deadline - 1, 'reconnect-last-second')):
            with self.subTest(now=now):
                self.now = now
                restored = self.reopen()
                travel = self.reconnect(restored, nonce)
                expected = copy.deepcopy(before)
                expected.travel['instance']['session'] = nonce
                self.assertEqual(restored.store.state, expected)
                self.assertEqual(travel.restored_instance_id, self.context['id'])
                self.assertEqual(travel.location, self.context['location'])
                context = self.reopen().store.state.travel['instance']
                self.assertEqual(context['session'], nonce)
                self.assertEqual(context['yulingong']['wood']['reward_until'], self.deadline)
                self.assertTrue(wood_reward_open(context, now))

        self.now = self.deadline
        restored = self.reopen()
        self.assertFalse(wood_reward_open(restored.store.state.travel['instance'], self.now))
        travel = self.reconnect(restored, 'reconnect-at-cutoff')
        self.assertEqual(travel.restored_instance_id, 0)
        self.assertEqual(travel.location, self.origin)
        persisted = self.reopen().store.state
        self.assertIsNone(persisted.travel['instance'])
        self.assertEqual(persisted.travel['location'], self.origin)
        self.assertEqual(persisted.travel['yulingong'], self.progress)
        self.assertEqual(persisted.wallets, before.wallets)
        self.assertEqual(persisted.items, before.items)
        self.assertNotIn('dungeons', persisted.travel)

    def test_failed_instance_disconnect_returns_home_and_recovers_death_on_each_map(self):
        from types import SimpleNamespace as NS
        from tianbofu_dungeon import TianbofuDungeon

        for map_id, node_id, camp_pos in ((43001, 1, 1), (41001, 17, 5)):
            with self.subTest(map_id=map_id):
                mall = self.reopen()
                proposed = copy.deepcopy(mall.store.state)
                context = copy.deepcopy(self.context)
                context.update(map_id=map_id, plane_id=map_id, phase='complete', dead=[])
                context['location']['map_id'] = map_id
                context['yulingong'].update(node_id=node_id, camp_pos=camp_pos, wave=0)
                if map_id == 41001:
                    context['yulingong']['wood'] = dict(
                        phase='failed', score=0, rings=5, captured=[], baby_buffs=0, reward_tier=None)
                else:
                    del context['yulingong']['wood']
                proposed.travel['instance'] = context
                for index in (0, 1):
                    proposed.powers[index] = (0, proposed.powers[index][1])
                mall.store._commit(proposed)
                restored = self.reopen()
                self.assertEqual(restored.store.state.travel['instance'], context)
                self.assertEqual(restored.store.state.powers[0][0], 0)

                travel = self.reconnect(restored, 'failed-death-reconnect')

                self.assertIsNone(restored.store.state.travel['instance'])
                self.assertEqual(travel.location, self.origin)
                self.assertEqual(restored.store.state.travel['location'], self.origin)
                self.assertEqual(travel.disconnected_instance, context)
                self.assertEqual(restored.store.state.powers[0][0], 0)
                coordinator = NS(active=(None, None, restored), travel=travel, profile={})
                runtime = TianbofuDungeon(coordinator, NS(), self.emit, supported_maps={43001})
                self.assertIn(43001, runtime.maps)

                runtime.recover_disconnected_death()

                persisted = self.reopen().store.state
                for index in (0, 1):
                    maximum = proposed.powers[index][1]
                    self.assertEqual(persisted.powers[index], (maximum, maximum),
                                     f'地图{map_id}死亡断线返程后资源{index}没有恢复，运行时地图={sorted(runtime.maps)}')
                self.assertIsNone(persisted.travel['instance'])
                self.assertEqual(persisted.travel['location'], self.origin)
                self.assertEqual(persisted.travel['yulingong'], self.progress)
                self.assertEqual(persisted.wallets, proposed.wallets)
                self.assertEqual(persisted.items, proposed.items)
                self.assertEqual(persisted.travel.get('dungeons'), proposed.travel.get('dungeons'))
                self.assertEqual(persisted.receipts, proposed.receipts)
                self.assertNotIn('reward_until', travel.disconnected_instance['yulingong'].get('wood', {}))

    def test_active_instance_disconnect_preserves_death_without_repeating_entry_reward(self):
        from types import SimpleNamespace as NS
        from tianbofu_dungeon import TianbofuDungeon

        for map_id, node_id, camp_pos in ((43001, 1, 1), (41001, 17, 5)):
            with self.subTest(map_id=map_id):
                mall = self.reopen()
                proposed = copy.deepcopy(mall.store.state)
                context = copy.deepcopy(self.context)
                context.update(map_id=map_id, plane_id=map_id, phase='active', dead=[])
                context['location']['map_id'] = map_id
                context['yulingong'].update(node_id=node_id, camp_pos=camp_pos, wave=0,
                                            fixed_reward_claimed=True)
                if map_id == 41001:
                    context['yulingong']['wood'] = dict(
                        phase='capture', score=0, rings=5, captured=[], baby_buffs=0, reward_tier=None)
                else:
                    del context['yulingong']['wood']
                proposed.travel['instance'] = context
                for index in (0, 1):
                    proposed.powers[index] = (0, proposed.powers[index][1])
                mall.store._commit(proposed)
                restored = self.reopen()
                travel = self.reconnect(restored, 'active-death-reconnect')
                expected = copy.deepcopy(proposed)
                expected.travel['instance']['session'] = 'active-death-reconnect'
                self.assertEqual(restored.store.state, expected)
                self.assertEqual(travel.restored_instance_id, context['id'])
                self.assertEqual(travel.location, context['location'])
                self.assertEqual(travel.disconnected_instance, context)
                coordinator = NS(active=(None, None, restored), travel=travel, profile={})
                runtime = TianbofuDungeon(coordinator, NS(), self.emit, supported_maps={43001})
                saved = self.path.read_bytes()
                self.events.clear()

                runtime.recover_disconnected_death()

                self.assertEqual(restored.store.state, expected)
                self.assertEqual(restored.live_powers, expected.powers)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.reopen().store.state, expected)
                self.assertEqual(self.events, [])
                self.assertNotIn('dungeons', restored.store.state.travel)
                self.assertNotIn('reward_until',
                                 restored.store.state.travel['instance']['yulingong'].get('wood', {}))

    def test_reconnect_write_failure_leaves_memory_and_disk_retryable(self):
        original = self.path.read_bytes()
        for now, nonce, resumes in ((self.now + 10, 'resume-after-failure', True),
                                    (self.deadline, 'return-after-failure', False)):
            with self.subTest(resumes=resumes):
                self.path.write_bytes(original)
                self.now = now
                restored = self.reopen()
                before = copy.deepcopy(restored.store.state)
                digest = restored.store.persisted_sha256
                restore_count = restored.restore_count
                self.events.clear()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('模拟重连写盘失败')) as replace:
                    with self.assertRaisesRegex(OSError, '模拟重连写盘失败'):
                        self.reconnect(restored, nonce)
                replace.assert_called_once()
                self.assertEqual(restored.store.state, before)
                self.assertEqual(restored.store.persisted_sha256, digest)
                self.assertEqual(restored.restore_count, restore_count)
                self.assertEqual(self.path.read_bytes(), original)
                self.assertEqual(self.events, [])
                self.assert_no_temporary_save()
                self.assertEqual(self.reopen().store.state, before)

                travel = self.reconnect(restored, nonce)
                persisted = self.reopen().store.state
                self.assertEqual(persisted.travel, restored.store.state.travel)
                self.assertEqual(persisted.wallets, before.wallets)
                self.assertEqual(persisted.items, before.items)
                self.assertEqual(persisted.travel['yulingong'], self.progress)
                if resumes:
                    self.assertEqual(travel.restored_instance_id, self.context['id'])
                    self.assertEqual(persisted.travel['instance']['session'], nonce)
                    self.assertEqual(persisted.travel['instance']['yulingong']['wood']['reward_until'],
                                     self.deadline)
                else:
                    self.assertIsNone(persisted.travel['instance'])
                    self.assertEqual(travel.location, self.origin)



if __name__ == '__main__':
    unittest.main()
