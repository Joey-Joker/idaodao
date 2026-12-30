"""神池问影·神明册 S1-S7 升阶 (48A action 17 / 48B) 协议与事务回归。"""
import copy
import hashlib
import json
import re
import shutil
import struct
import sys
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'static/mall'))

from fashion_protocol import (SET_UPGRADE, build_set_upgrade_result, build_set_wire,
                              decode_set_upgrade_request)
from native_fashion import Fashion
from native_fashion_shenchi_upgrade import SHIHUIZHIJIN, recipes, validate
from native_items import NormalItem, build_update
from native_purchase_store import ItemPolicy, PurchaseStore

ACTOR = 0x10000034fa033
LUA = HERE / 'static/dungeons/event_chain/common_logic/Common_169888652.lua'
LUA_SHA = '467f74dcf27671ea3883d19ae5dec5296688bf38582021e50726928e05da441a'
FASHION_SETS = HERE / 'static/charm/fashion_sets.json'
FASHION_CATALOG = HERE / 'static/mall/fashion_resources/fashion_catalog.json'


def request(fashion_set_id, client_data=777):
    body = struct.pack('>Bii', SET_UPGRADE, fashion_set_id, client_data)
    return struct.pack('>IIIIQI', 28 + len(body), 0x48a, 0, 1, ACTOR, 0x48a) + body


def result_fields(packet):
    return struct.unpack_from('>iBiii', packet, 12)


class ShenchiUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = HERE / ('fashion-shenchi-' + uuid.uuid4().hex[:12])
        self.tmp.mkdir()
        self.path = self.tmp / 'role.json'
        self.policies = {SHIHUIZHIJIN: ItemPolicy('normal', 9999, allowed_flags=(0, 1))}
        self.store = PurchaseStore(self.path, ACTOR, self.policies)
        self.reset_state(source_parts=(8281, 8282, 8283, 8284), material=200)
        self.events = []
        effect = SimpleNamespace(powers=copy.deepcopy(self.store.state.powers), ready_at={})
        self.bag = SimpleNamespace(items={}, effect_handler=effect)
        self.items = SimpleNamespace(bag=self.bag, actor=ACTOR, equipment=[])
        self.restore = self.make_restore()
        self.mall = SimpleNamespace(store=self.store, items=self.items, _restore=self.restore,
                                    snapshot_packets=lambda: [build_update(self.store.state.items)])
        self.fashion = Fashion(self.mall, {'actor_id': ACTOR, 'model': bytes(4).hex(),
                                           'career': 0, 'level': 100},
                               lambda kind, **fields: self.events.append((kind, fields)))
        self.restore()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def make_restore(self):
        def restore():
            self.bag.items = {(item.container, item.position): item for item in self.store.state.items}
        return restore

    def reset_state(self, *, source_parts, material):
        state = self.store.state
        state.fashion_owned = {fid: 0 for fid in source_parts}
        state.fashion_sets = {1: build_set_wire().hex()}
        state.fashion_active = 1
        state.fashion_set_upgrades = {}
        state.items = [NormalItem(SHIHUIZHIJIN, 1, material, 0)] if material else []
        self.store._commit(state)

    def test_protocol_codec_and_native_cpu_decoders(self):
        packet = request(1067, 777)
        self.assertEqual(len(packet), 37)
        self.assertEqual(decode_set_upgrade_request(packet, ACTOR),
                         dict(action=17, fashion_set_id=1067, client_data=777))
        for malformed in (packet[:-1], packet + b'\0',
                          packet[:16] + struct.pack('>Q', ACTOR + 1) + packet[24:],
                          packet[:28] + bytes((7,)) + packet[29:],
                          packet[:24] + struct.pack('>I', 0x48b) + packet[28:]):
            with self.assertRaises(ValueError):
                decode_set_upgrade_request(malformed, ACTOR)

        response = build_set_upgrade_result(1067, 1068, 777)
        self.assertEqual(len(response), 29)
        self.assertEqual(struct.unpack_from('>III', response, 0), (29, 0x48b, 0x48b))
        self.assertEqual(result_fields(response), (0, 17, 1067, 1068, 777))
        self.assertEqual(result_fields(build_set_upgrade_result(1067, 0, 777, error=-120008)),
                         (-120008, 17, 1067, 0, 777))

        from emulate_empty_actor import CPU, OUTPUT
        payload = packet[28:]
        cpu = CPU(payload)
        self.assertEqual(cpu.run(0x3af99c0), (0, len(payload)))
        self.assertEqual(cpu.read(OUTPUT + 0x25e, 4), 777)
        body = response[12:]
        cpu = CPU(body)
        self.assertEqual(cpu.run(0x3afa730), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT, 4), 0)
        self.assertEqual(cpu.read(OUTPUT + 4, 1), 17)
        self.assertEqual(cpu.read(OUTPUT + 5, 4), 1067)
        self.assertEqual(cpu.read(OUTPUT + 9, 4), 1068)
        self.assertEqual(cpu.read(OUTPUT + 0x262, 4), 777)
        failure = build_set_upgrade_result(1067, 0, 777, error=-120008)[12:]
        cpu = CPU(failure)
        self.assertEqual(cpu.run(0x3afa730), (0, len(failure)))
        self.assertEqual(cpu.read(OUTPUT, 4), (-120008) & 0xffffffff)
        self.assertEqual(cpu.read(OUTPUT + 4, 1), 17)

    def test_s1_s7_recipe_table_matches_original_lua_and_fashion_sets(self):
        source = LUA.read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(), LUA_SHA)
        text = source.decode('utf8').split('FittingUnlockConfig =', 1)[1].split('UnlockFashionCfg =', 1)[0]
        pattern = re.compile(
            r'unlockId\s*=\s*(\d+).*?unlockNum\s*=\s*(\d+).*?cfg\s*=\s*\{.*?'
            r'\{fashionID=(\d+),\s*isSet=(true|false).*?\},\s*'
            r'\{fashionID=(\d+),\s*isSet=(true|false)', re.S)
        lua_rows = pattern.findall(text)
        self.assertEqual(len(lua_rows), 14)
        expected = {}
        for material, count, source_id, source_set, target_id, target_set in lua_rows:
            self.assertEqual(int(material), SHIHUIZHIJIN)
            expected[int(source_id)] = dict(
                source_is_set=source_set == 'true', target=int(target_id),
                target_is_set=target_set == 'true', count=int(count), material=int(material))
        actual = recipes()
        self.assertEqual(set(actual), set(expected))
        for source_id, rule in expected.items():
            row = actual[source_id]
            self.assertEqual((row['source_is_set'], row['target'], row['target_is_set'], row['count']),
                             (rule['source_is_set'], rule['target'], rule['target_is_set'], rule['count']))
            self.assertEqual(row['material'], 3000767)
        sets = {row['nFashionSetID']: tuple(row['szEquipsArray']) for row in json.loads(FASHION_SETS.read_bytes())}
        catalog = json.loads(FASHION_CATALOG.read_bytes())['fashions']
        for source_id, row in actual.items():
            for is_set, set_id, parts in (
                    (row['source_is_set'], source_id, row['source_parts']),
                    (row['target_is_set'], row['target'], row['target_parts'])):
                if is_set:
                    self.assertEqual(len(parts), 4)
                    self.assertEqual(parts, sets[set_id])
                    self.assertTrue(all(str(fid) in catalog for fid in parts))
                else:
                    self.assertEqual(len(parts), 1)
        self.assertEqual(len(actual), 14)
        self.assertEqual({r['season'] for r in actual.values()}, set(range(1, 8)))

    def test_set_upgrade_consumes_material_unlocks_bitset_and_persists(self):
        packet = request(1067, 777)
        result = self.fashion.handle_request(0x48a, packet)
        mids = [int.from_bytes(p[4:8], 'big') for p in result]
        self.assertIn(0x3e82, mids)
        self.assertIn(0x48b, mids)
        self.assertIn(0x48c, mids)
        reply = next(p for p in result if int.from_bytes(p[4:8], 'big') == 0x48b)
        self.assertEqual(result_fields(reply), (0, 17, 1067, 1068, 777))
        state = self.store.state
        self.assertEqual([item.count for item in state.items if item.template_id == SHIHUIZHIJIN], [185])
        self.assertEqual({fid: state.fashion_owned[fid] for fid in (8287, 8288, 8289, 8290)},
                         {8287: 0, 8288: 0, 8289: 0, 8290: 0})
        self.assertEqual(state.fashion_set_upgrades[1067], hashlib.sha256(packet).hexdigest())
        wardrobe = next(p for p in result if int.from_bytes(p[4:8], 'big') == 0x48c)
        for fid in (8287, 8288, 8289, 8290):
            self.assertTrue(wardrobe[12 + fid // 8] & (1 << (fid % 8)))
        self.assertNotIn(8281, state.fashion_set_upgrades)
        self.assertTrue(any(kind == 'fashion_set_upgrade_committed' for kind, _ in self.events))
        reloaded = PurchaseStore(self.path, ACTOR, self.policies).state
        self.assertEqual(reloaded.fashion_set_upgrades, state.fashion_set_upgrades)
        self.assertEqual({fid: reloaded.fashion_owned.get(fid) for fid in (8287, 8288, 8289, 8290)},
                         {8287: 0, 8288: 0, 8289: 0, 8290: 0})
        self.assertEqual([item.count for item in reloaded.items if item.template_id == SHIHUIZHIJIN], [185])

    def test_identical_replay_after_restart_does_not_consume_twice(self):
        packet = request(1067, 777)
        self.fashion.handle_request(0x48a, packet)
        raw = self.path.read_bytes()
        self.store.state = PurchaseStore(self.path, ACTOR, self.policies).state
        self.restore()
        result = self.fashion.handle_request(0x48a, packet)
        reply = next(p for p in result if int.from_bytes(p[4:8], 'big') == 0x48b)
        self.assertEqual(result_fields(reply), (0, 17, 1067, 1068, 777))
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual([item.count for item in self.store.state.items
                          if item.template_id == SHIHUIZHIJIN], [185])
        self.assertTrue(any(kind == 'fashion_set_upgrade_replayed' for kind, _ in self.events))

    def test_insufficient_material_missing_source_and_owned_target_reject_atomically(self):
        # Insufficient material.
        self.assertEqual([(i.template_id, i.count) for i in self.store.state.items], [(SHIHUIZHIJIN, 200)])
        state = self.store.state
        state.items = [NormalItem(SHIHUIZHIJIN, 1, 14, 0)]
        state.fashion_owned = {8281: 0, 8282: 0, 8283: 0, 8284: 0}
        self.store._commit(state)
        raw = self.path.read_bytes()
        before = copy.deepcopy(self.store.state)
        result = self.fashion.handle_request(0x48a, request(1067, 777))
        self.assertEqual(result_fields(result[0]), (-120008, 17, 1067, 0, 777))
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.store.state, before)

        # Missing one component of the base set.
        self.reset_state(source_parts=(8281, 8282, 8283), material=200)
        raw = self.path.read_bytes()
        before = copy.deepcopy(self.store.state)
        result = self.fashion.handle_request(0x48a, request(1067, 777))
        self.assertEqual(result_fields(result[0]), (-120008, 17, 1067, 0, 777))
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.store.state, before)

        # Target component already permanently owned.
        self.reset_state(source_parts=(8281, 8282, 8283, 8284), material=200)
        self.store.state.fashion_owned[8287] = 0
        self.store._commit(self.store.state)
        raw = self.path.read_bytes()
        before = copy.deepcopy(self.store.state)
        result = self.fashion.handle_request(0x48a, request(1067, 777))
        self.assertEqual(result_fields(result[0]), (-120008, 17, 1067, 0, 777))
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.store.state, before)

    def test_all_fourteen_s1_s7_recipes_transact(self):
        for source_id, recipe in recipes().items():
            self.reset_state(source_parts=recipe['source_parts'], material=100)
            self.restore()
            packet = request(source_id, 900)
            result = self.fashion.handle_request(0x48a, packet)
            reply = next(p for p in result if int.from_bytes(p[4:8], 'big') == 0x48b)
            self.assertEqual(result_fields(reply), (0, 17, source_id, recipe['target'], 900))
            self.assertEqual([item.count for item in self.store.state.items], [100 - recipe['count']])
            for fid in recipe['target_parts']:
                self.assertEqual(self.store.state.fashion_owned.get(fid), 0)
            self.assertEqual(self.store.state.fashion_set_upgrades[source_id],
                             hashlib.sha256(packet).hexdigest())
        self.assertEqual(len(recipes()), 14)
        validate({})

    def test_save_failure_leaves_materials_and_live_state_unchanged(self):
        from unittest.mock import patch
        raw = self.path.read_bytes()
        before = copy.deepcopy(self.store.state)
        bag = dict(self.fashion.items.bag.items)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            result = self.fashion.handle_request(0x48a, request(1067, 777))
            self.assertEqual(result_fields(result[0]), (-120008, 17, 1067, 0, 777))
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.fashion.items.bag.items, bag)

    def test_shenchi_mounts_also_upgrade_via_action_7(self):
        from fashion_protocol import UPGRADE
        from native_fashion_upgrade import shenchi_mount_recipes
        self.assertEqual(len(shenchi_mount_recipes()), 7)
        self.reset_state(source_parts=(8299,), material=30)
        packet = struct.pack('>IIQQIBii', 37, 0x48a, 0, ACTOR, 0x48a, UPGRADE, 8299, 777)
        packets = self.fashion.handle_request(0x48a, packet)
        self.assertEqual(self.store.state.fashion_owned.get(8300), 0)
        self.assertEqual([item.count for item in self.store.state.items], [5])
        # Replay must not double-consume materials
        self.fashion.handle_request(0x48a, packet)
        self.assertEqual([item.count for item in self.store.state.items], [5])
        self.assertTrue(any(struct.unpack_from('>I', p, 4)[0] == 0x48b for p in packets))


if __name__ == '__main__':
    unittest.main()
