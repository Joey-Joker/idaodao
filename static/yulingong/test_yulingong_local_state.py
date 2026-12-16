"""版本256本地进度、旧档迁移和成功加载计数；只使用临时存档。"""
import copy
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static')]

import native_purchase_store as purchase_store
import travel_state
import yulingong_affixes as affixes
import yulingong_fire as fire
import yulingong_imprints as imprints
import yulingong_smelter as smelter
import yulingong_state as state
from native_travel import Travel
from static import test_native_shenbing as fixture
from yulingong_catalog import node_at, resources


ORIGIN = dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0.)


def challenge_context(*, training=False, double_drop=0, phase='active'):
    return dict(id=123, plane_id=43001, map_id=43001, origin=copy.deepcopy(ORIGIN),
                location=dict(ORIGIN, map_id=43001), created=1000, phase=phase,
                session='local-state-test', hp={}, dead=[], casts=[],
                yulingong=dict(level=1, camp_pos=1, node_pos=1, node_id=1,
                               training=training, double_drop=double_drop, wave=0))


def packet_hex(size=16):
    return (struct.pack('>III', size, 0x4398, 0x4398) + bytes(size - 12)).hex()


class YulingongLocalStateTests(unittest.TestCase):
    def test_versions_and_initial_keep_local_optional(self):
        self.assertEqual(state.LOCAL_SAVE_VERSION, 256)
        self.assertGreaterEqual(purchase_store.VERSION, state.CAMPAIGN_SAVE_VERSION)
        value = state.initial(1000)
        self.assertEqual(value, dict(stamina=100, stamina_at=1000, cleared_nodes=[],
                                     forge_total_score=0))
        state.validate(value)
        self.assertNotIn('local', value)

    def test_local_progress_returns_independent_nested_defaults_without_writing(self):
        for travel in ({}, {'yulingong': state.initial(1000)}):
            with self.subTest(travel=travel):
                before = copy.deepcopy(travel)
                first = state.local_progress(travel)
                second = state.local_progress(travel)
                self.assertEqual(first, dict(nodes={}, camps={},
                                             forge=dict(pending=None, items={}, roll=0),
                                             receipts={}))
                first['nodes']['1'] = {}
                first['camps']['1:0'] = {}
                first['forge']['items']['1'] = {}
                first['receipts']['a' * 64] = []
                self.assertEqual(second, state.local_progress(travel))
                self.assertEqual(travel, before)

    def test_ensure_local_installs_and_reuses_the_same_nested_state(self):
        travel = {}
        local = state.ensure_local(travel)
        self.assertIs(local, travel['yulingong']['local'])
        self.assertIs(state.ensure_local(travel), local)
        self.assertIs(state.local_progress(travel), local)
        local['forge']['roll'] = 7
        self.assertEqual(state.ensure_local(travel)['forge']['roll'], 7)
        self.assertNotIn('local', state.initial())

    def test_local_is_rejected_before_256_and_legacy_forge_gate_is_strict(self):
        for version in (253, 254, 255, 256):
            with self.subTest(version=version):
                value = state.initial(1000)
                if version < 255:
                    del value['forge_total_score']
                state.validate(value, source_version=version)
                with_local = copy.deepcopy(value)
                with_local['local'] = state.local_progress({})
                if version < 256:
                    with self.assertRaises(ValueError):
                        state.validate(with_local, source_version=version)
                else:
                    state.validate(with_local, source_version=version)
                invalid = copy.deepcopy(value)
                if version < 255:
                    invalid['forge_total_score'] = 0
                else:
                    del invalid['forge_total_score']
                with self.assertRaises(ValueError):
                    state.validate(invalid, source_version=version)

    def test_local_validation_calls_all_three_real_child_validators(self):
        travel = {}
        local = state.ensure_local(travel)
        with patch.object(affixes, 'validate_nodes', wraps=affixes.validate_nodes) as nodes, \
                patch.object(imprints, 'validate_camps', wraps=imprints.validate_camps) as camps, \
                patch.object(smelter, 'validate_forge', wraps=smelter.validate_forge) as forge:
            state.validate(travel['yulingong'])
        nodes.assert_called_once_with(local['nodes'])
        camps.assert_called_once_with(local['camps'])
        forge.assert_called_once_with(local['forge'])

    def test_invalid_local_shapes_and_child_schemas_are_rejected(self):
        valid = state.local_progress({})
        invalid_values = [None, [], {}, dict(valid, extra=1),
                          dict(valid, nodes={'1': {}}),
                          dict(valid, camps={'1:0': {}}),
                          dict(valid, forge=dict(pending=None, items={}, roll=True)),
                          dict(valid, receipts=[])]
        for local in invalid_values:
            with self.subTest(local=local):
                with self.assertRaises(ValueError):
                    state.validate(dict(state.initial(), local=local))

    def test_validation_does_not_swallow_child_io_errors(self):
        value = dict(state.initial(), local=state.local_progress({}))
        with patch.object(smelter, 'validate_forge', side_effect=OSError('local schema read')):
            with self.assertRaisesRegex(OSError, 'local schema read'):
                state.validate(value)

    def test_receipt_packet_lists_and_capacity_boundary(self):
        value = dict(state.initial(), local=state.local_progress({}))
        receipts = value['local']['receipts']
        receipts.update({f'{i:064x}': [packet_hex(), packet_hex()] for i in range(256)})
        before = copy.deepcopy(value)
        state.validate(value)
        self.assertEqual(value, before)
        receipts[f'{256:064x}'] = [packet_hex()]
        with self.assertRaises(ValueError):
            state.validate(value)

    def test_receipts_reject_bad_hashes_hex_headers_and_unbounded_packets(self):
        packet = packet_hex()
        bad_receipts = [
            {'a' * 63: [packet]}, {'A' * 64: [packet]}, {1: [packet]},
            {'a' * 64: packet}, {'a' * 64: [bytes.fromhex(packet)]},
            {'a' * 64: ['xyz']}, {'a' * 64: [packet[:-1]]},
            {'a' * 64: ['00']}, {'a' * 64: [packet_hex(65537)]},
            {'a' * 64: [(struct.pack('>IIIi', 15, 0x4398, 0x4398, 0)).hex()]},
            {'a' * 64: [(struct.pack('>IIIi', 16, 0x4398, 0x4399, 0)).hex()]},
        ]
        for index, receipts in enumerate(bad_receipts):
            with self.subTest(case=index):
                local = dict(state.local_progress({}), receipts=receipts)
                with self.assertRaises(ValueError):
                    state.validate(dict(state.initial(), local=local))

    def test_253_254_255_migration_preserves_input_and_does_not_add_local_or_fire(self):
        expected_score = sum(int(resources()['node_catalog'][str(n)]['FirstPassForgeScore'])
                             for n in (1, 2))
        for version in (253, 254, 255):
            with self.subTest(version=version):
                travel = travel_state.default_progress()
                travel.update(location=copy.deepcopy(ORIGIN), instance=challenge_context(),
                              yulingong=dict(state.initial(1000), cleared_nodes=[1, 2],
                                             forge_total_score=71))
                if version < 255:
                    del travel['yulingong']['forge_total_score']
                before = copy.deepcopy(travel)
                migrated = travel_state.migrate_progress(travel, version,
                                                         actor=fixture.ACTOR, player_hp=180)
                self.assertEqual(travel, before)
                self.assertEqual(migrated['yulingong']['forge_total_score'],
                                 expected_score if version < 255 else 71)
                self.assertNotIn('local', migrated['yulingong'])
                self.assertNotIn('fire', migrated['instance']['yulingong'])
                again = travel_state.migrate_progress(migrated, 256,
                                                      actor=fixture.ACTOR, player_hp=180)
                self.assertEqual(again, migrated)
                again['instance']['dead'].append(1)
                self.assertEqual(migrated['instance']['dead'], [])

    def test_previous_instance_without_fire_is_preserved_during_migration(self):
        for version in (253, 254, 255, 256):
            with self.subTest(version=version):
                previous = challenge_context()
                travel = dict(location=copy.deepcopy(ORIGIN), history={}, instance=None,
                              pending=dict(token='a' * 64, scope='instance_exit',
                                           previous_instance=previous, costs={},
                                           origin=copy.deepcopy(previous['location']),
                                           target=copy.deepcopy(ORIGIN), teleport_id=0, skip_cd=0))
                migrated = travel_state.migrate_progress(travel, version,
                                                         actor=fixture.ACTOR, player_hp=180)
                self.assertEqual(migrated['pending']['previous_instance'], previous)
                self.assertNotIn('fire', previous['yulingong'])
                self.assertNotIn('yulingong', migrated)

    def test_nonwood_event_context_does_not_require_wood_or_fire(self):
        context = challenge_context()
        scene = dict(resources()['maps']['1']['43001'], event_id=999999)
        with patch('yulingong_catalog.scene', return_value=scene):
            travel_state.instance(context, source_version=256)
        self.assertNotIn('wood', context['yulingong'])
        self.assertNotIn('fire', context['yulingong'])

    def test_optional_fire_and_affixes_use_256_validators(self):
        context = challenge_context()
        context['yulingong'].update(fire=fire.initial(43001, 1000), affixes=[])
        with patch.object(fire, 'validate', wraps=fire.validate) as validate_fire:
            travel_state.instance(context, source_version=256)
        validate_fire.assert_called_once_with(context['yulingong']['fire'], context)
        for name in ('fire', 'affixes'):
            with self.subTest(field=name):
                legacy = challenge_context()
                legacy['yulingong'][name] = copy.deepcopy(context['yulingong'][name])
                with self.assertRaises(ValueError):
                    travel_state.instance(legacy, source_version=255)
                invalid = challenge_context()
                invalid['yulingong'][name] = {} if name == 'fire' else [-1]
                with self.assertRaises(ValueError):
                    travel_state.instance(invalid, source_version=256)

    def test_old_context_does_not_import_fire_validator(self):
        import builtins

        original_import = builtins.__import__

        def forbid_fire(name, *args, **kwargs):
            if name == 'yulingong_fire':
                self.fail('旧context没有fire字段，不应导入离火校验模块')
            return original_import(name, *args, **kwargs)

        with patch('builtins.__import__', side_effect=forbid_fire):
            travel_state.instance(challenge_context(), source_version=255)

    def test_pending_stamina_accepts_base_and_double_cost_and_rejects_mismatches(self):
        cost = int(node_at(1, 1, 1)['Tili'])
        for double in (0, 1):
            with self.subTest(double=double):
                context = challenge_context(double_drop=double, phase='loading')
                travel = dict(location=copy.deepcopy(ORIGIN), history={}, instance=context,
                              pending=dict(token='b' * 64, scope='instance_enter',
                                           previous_instance=None, costs={},
                                           origin=copy.deepcopy(ORIGIN),
                                           target=copy.deepcopy(context['location']),
                                           teleport_id=0, skip_cd=0,
                                           yulingong_stamina=cost * (1 + double)))
                travel_state.validate(travel, source_version=256)
                for amount in (cost * (2 - double), 0, True):
                    with self.subTest(amount=amount):
                        invalid = copy.deepcopy(travel)
                        invalid['pending']['yulingong_stamina'] = amount
                        with self.assertRaises(ValueError):
                            travel_state.validate(invalid, source_version=256)
                travel['instance']['yulingong']['training'] = True
                with self.assertRaises(ValueError):
                    travel_state.validate(travel, source_version=256)


class YulingongLocalStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'local-role.json'
        self.mall = fixture.TestMall(self.path)
        # Travel自身的备份与真实角色无关；本测试只验证临时Store的事务和重载。
        self.backup = patch('gm_core.backup_store')
        self.backup.start()
        self.addCleanup(self.backup.stop)

    def reopen(self):
        return fixture.TestMall(self.path)

    def test_256_local_state_survives_commit_and_reload(self):
        proposed = copy.deepcopy(self.mall.store.state)
        local = state.ensure_local(proposed.travel)
        local['nodes']['1'] = dict(attempts=2, refreshes=1, quality=0, affixes=[])
        local['camps']['1:0'] = dict(imprints=[[1, 1]], candidates=[], selected=0,
                                    spent=100, roll=1)
        local['forge']['roll'] = 3
        local['receipts']['a' * 64] = [packet_hex(), packet_hex()]
        self.mall.store._commit(proposed)
        saved = self.path.read_bytes()
        self.assertEqual(json.loads(saved)['version'], purchase_store.VERSION)
        self.assertEqual(self.reopen().store.state.travel, proposed.travel)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_real_253_254_255_saves_migrate_once_without_adding_local(self):
        proposed = copy.deepcopy(self.mall.store.state)
        proposed.travel['yulingong'] = dict(state.initial(1000), cleared_nodes=[1, 2],
                                             forge_total_score=71)
        self.mall.store._commit(proposed)
        original = json.loads(self.path.read_bytes())
        score = sum(int(resources()['node_catalog'][str(n)]['FirstPassForgeScore'])
                    for n in (1, 2))
        for version in (253, 254, 255):
            with self.subTest(version=version):
                document = copy.deepcopy(original)
                document['version'] = version
                if version < 255:
                    del document['travel']['yulingong']['forge_total_score']
                self.path.write_text(json.dumps(document), encoding='utf8')
                old_bytes = self.path.read_bytes()
                restored = self.reopen().store
                expected = dict(proposed.travel['yulingong'],
                                forge_total_score=score if version < 255 else 71)
                self.assertEqual(restored.state.travel['yulingong'], expected)
                self.assertEqual(self.path.read_bytes(), old_bytes)
                restored._commit(copy.deepcopy(restored.state))
                self.assertEqual(json.loads(self.path.read_bytes())['version'], purchase_store.VERSION)
                self.assertEqual(self.reopen().store.state.travel['yulingong'], expected)
                self.assertNotIn('local', expected)

    def test_256_save_without_local_remains_without_local_on_reload(self):
        proposed = copy.deepcopy(self.mall.store.state)
        proposed.travel['yulingong'] = state.initial(1000)
        self.mall.store._commit(proposed)
        before = self.path.read_bytes()
        restored = self.reopen()
        self.assertEqual(restored.store.state.travel['yulingong'], state.initial(1000))
        self.assertNotIn('local', restored.store.state.travel['yulingong'])
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_local_is_rejected_on_reload_without_rewriting_save(self):
        proposed = copy.deepcopy(self.mall.store.state)
        state.ensure_local(proposed.travel)
        self.mall.store._commit(proposed)
        document = json.loads(self.path.read_bytes())
        document['travel']['yulingong']['local']['nodes']['1'] = dict(attempts=True)
        self.path.write_text(json.dumps(document), encoding='utf8')
        before = self.path.read_bytes()
        with self.assertRaises(purchase_store.PurchaseError):
            self.reopen()
        self.assertEqual(self.path.read_bytes(), before)

    def new_travel(self, mall=None, nonce='local-loaded'):
        return Travel(mall or self.mall, fixture.ROLE, nonce, lambda *_a, **_k: None,
                      lambda *_a, **_k: [], copy.deepcopy(ORIGIN))

    def begin_loading(self, *, training=False, with_fire=False):
        travel = self.new_travel()
        context = challenge_context(training=training, phase='loading')
        if with_fire:
            context['yulingong']['fire'] = fire.initial(43001, 10)
        cost = int(node_at(1, 1, 1)['Tili'])

        def reserve(proposed):
            proposed.travel['yulingong'] = dict(state.initial(1000),
                                                stamina=100 if training else 100 - cost)

        travel.change_instance(context['location'], context, 'b' * 64,
                               prepare_entry=reserve, yulingong_stamina=0 if training else cost)
        self.assertNotIn('local', self.mall.store.state.travel['yulingong'])
        return travel

    def test_successful_loaded_counts_once_across_duplicate_and_reconnect(self):
        travel = self.begin_loading()
        self.assertEqual(affixes.node_info(self.mall.store.state.travel, 1)['attempts'], 0)
        self.assertTrue(travel.loaded(43001, 2))
        self.assertIsNone(self.mall.store.state.travel['pending'])
        self.assertNotIn('fire', self.mall.store.state.travel['instance']['yulingong'])
        self.assertEqual(affixes.node_info(self.mall.store.state.travel, 1)['attempts'], 1)
        saved = self.path.read_bytes()
        self.assertTrue(travel.loaded(43001, 2))
        self.assertEqual(self.path.read_bytes(), saved)
        reopened = self.reopen()
        reconnect = self.new_travel(reopened, 'local-reconnect')
        self.assertTrue(reconnect.loaded(43001, 3))
        self.assertNotIn('fire', reopened.store.state.travel['instance']['yulingong'])
        self.assertEqual(affixes.node_info(reopened.store.state.travel, 1)['attempts'], 1)
        self.assertEqual(affixes.node_info(self.reopen().store.state.travel, 1)['attempts'], 1)

    def test_training_loaded_never_creates_local_or_counts(self):
        travel = self.begin_loading(training=True)
        self.assertTrue(travel.loaded(43001, 2))
        self.assertTrue(travel.loaded(43001, 2))
        self.assertNotIn('local', self.mall.store.state.travel['yulingong'])
        self.assertEqual(affixes.node_info(self.reopen().store.state.travel, 1)['attempts'], 0)

    def test_wrong_map_and_cancelled_loading_never_count_and_refund_stamina(self):
        travel = self.begin_loading()
        before = self.path.read_bytes()
        self.assertFalse(travel.loaded(10012, 2))
        self.assertEqual(self.path.read_bytes(), before)
        travel.cancel_pending()
        self.assertIsNone(self.mall.store.state.travel['instance'])
        self.assertIsNone(self.mall.store.state.travel['pending'])
        self.assertEqual(self.mall.store.state.travel['yulingong']['stamina'], 100)
        self.assertNotIn('local', self.mall.store.state.travel['yulingong'])
        self.assertEqual(affixes.node_info(self.reopen().store.state.travel, 1)['attempts'], 0)

    def test_unconfirmed_loading_reconnect_refunds_without_counting(self):
        self.begin_loading()
        reopened = self.reopen()
        self.new_travel(reopened, 'loading-reconnect')
        self.assertIsNone(reopened.store.state.travel['pending'])
        self.assertIsNone(reopened.store.state.travel['instance'])
        self.assertEqual(reopened.store.state.travel['yulingong']['stamina'], 100)
        self.assertNotIn('local', reopened.store.state.travel['yulingong'])
        self.assertEqual(affixes.node_info(self.reopen().store.state.travel, 1)['attempts'], 0)

    def test_failed_loaded_commit_keeps_count_zero_and_retry_counts_once(self):
        travel = self.begin_loading()
        before = copy.deepcopy(self.mall.store.state)
        before_bytes = self.path.read_bytes()
        with patch.object(self.mall.store, '_commit', side_effect=OSError('loaded write failed')):
            with self.assertRaisesRegex(OSError, 'loaded write failed'):
                travel.loaded(43001, 2)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), before_bytes)
        self.assertNotIn('local', self.mall.store.state.travel['yulingong'])
        self.assertTrue(travel.loaded(43001, 2))
        self.assertEqual(affixes.node_info(self.reopen().store.state.travel, 1)['attempts'], 1)

    def test_fire_arrival_uses_loaded_time_and_reconnect_preserves_it(self):
        travel = self.begin_loading(with_fire=True)
        self.mall.store.wall_clock = lambda: 1100
        self.assertTrue(travel.loaded(43001, 2))
        context = self.mall.store.state.travel['instance']
        self.assertEqual(context['created'], 1100)
        self.assertEqual(context['yulingong']['fire']['updated_at'], 1100)
        before = copy.deepcopy(context['yulingong']['fire'])
        reopened = self.reopen()
        reopened.store.wall_clock = lambda: 1200
        reconnect = self.new_travel(reopened, 'fire-reconnect')
        self.assertTrue(reconnect.loaded(43001, 3))
        self.assertEqual(reopened.store.state.travel['instance']['yulingong']['fire'], before)


if __name__ == '__main__':
    unittest.main()
