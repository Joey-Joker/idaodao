"""商城宠物活力交错事务；所有角色写入限系统临时目录。"""
import copy
import hashlib
import json
from itertools import chain, repeat
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static.identity import test_native_identity_pets as fixtures
from static.identity.test_native_identity_contracts import ACTOR, request
from native_identity_pets import NativePets
from native_items import NormalItem
from native_purchase_store import PurchaseStore
import native_inventory_store as store_io
import native_identity_pet_items as pet_items

FOOD = 30105002


class PetItemAuditTests(unittest.TestCase):
    def setUp(self):
        pet_items.rules.cache_clear()
        self.addCleanup(pet_items.rules.cache_clear)

    def test_real_rules_validate_all_dependencies_and_original_item_parameters(self):
        audit = json.loads(pet_items.SOURCE.read_bytes())
        self.assertEqual(pet_items.rules(), audit['rules'])
        for name, digest in audit['sources'].items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(), digest)
        items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
        for tag in ('10', '11'):
            rule = pet_items.rules()[tag]
            item = items[str(rule['template_id'])]
            for name in ('ext_param_type', 'type_param', 'level_min'):
                self.assertEqual(rule[name], item[name])

    def test_real_rules_still_reject_a_changed_dependency(self):
        audit = json.loads(pet_items.SOURCE.read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root/'static/identity/pet_item_native_audit_20261112.json'
            source.parent.mkdir(parents=True)
            source.write_bytes(pet_items.SOURCE.read_bytes())
            for name in audit['sources']:
                target = root/name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT/name).read_bytes())
            target = root/'identity_hunting_pet_catalog.py'
            target.write_bytes(target.read_bytes() + b'\n# fixture change\n')
            with patch.object(pet_items, 'SOURCE', source):
                with self.assertRaisesRegex(ValueError, 'original pet item source changed: identity_hunting_pet_catalog.py'):
                    pet_items.rules()


class MallPetConsumers(unittest.TestCase):
    def setUp(self):
        writer = store_io.atomic_replace
        temp_root = Path(tempfile.gettempdir()).resolve()

        def guarded(source, target):
            self.assertTrue(Path(target).resolve().is_relative_to(temp_root))
            return writer(source, target)

        guard = patch.object(store_io, 'atomic_replace', side_effect=guarded)
        guard.start()
        self.addCleanup(guard.stop)
        self.case = fixtures.Pets()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.f = self.case.f
        self.rt = self.case.rt
        self.f.c.travel.current_location = lambda: dict(x=0, y=0, z=7)

    def adopt(self, template=30101331, flow=500):
        proposed = copy.deepcopy(self.f.store.state)
        proposed.items = [NormalItem(template, 3333333 + flow, 1, 0, flags=1)]
        self.f.store._commit(proposed)
        raw = request(0x3e80, self.case.open[28:], flow)
        self.rt.handle_request(0x3e80, raw)
        self.pet = next(row for row in self.rt.state['owned'].values()
                        if row['type_id'] == template)
        self.rid = self.pet['rid']
        return self.pet

    def row(self):
        return self.rt.state['owned'][str(self.rid)]

    def show(self, flow=700):
        body = struct.pack('>BiQiii4i', 4, 1, self.rid, 0, 90002, 1, 100, 0, 7, 0)
        return self.rt.handle_request(0x48db, request(0x48db, body, flow))

    def error(self, packets):
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48dc)
        return int.from_bytes(reply[12:16], 'big', signed=True)

    def select_show(self):
        self.rt.handle_request(0x48db, request(0x48db,
            b'\x09' + struct.pack('>QiB', self.rid, 2, 1), 601))

    def crossing_clock(self):
        self.f.clock.now = 1060.0
        return patch.object(self.f.host, 'clock',
                            side_effect=chain((1059.999,), repeat(1060.0)))

    def reload(self):
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies,
                             wall_clock=self.f.clock, mono_clock=self.f.store.mono_clock)
        self.assertEqual(cold.state, self.f.store.state)
        self.f.store.state = cold.state
        self.f.store.persisted_sha256 = cold.persisted_sha256
        self.rt = self.case.rt = NativePets(self.f.host)
        self.rt.initial()

    def test_show_settles_due_follow_before_advancing_vitality_clock(self):
        self.adopt()
        self.select_show()
        player = copy.deepcopy(self.f.store.state.identity['vitality'])
        self.case.skill(self.rid)
        self.f.clock.now += 61
        self.assertEqual(self.error(self.show()), 0)
        self.assertEqual(self.row()['vitality']['current'], 350)
        self.assertEqual(self.rt.state['following']['next_cost'], 1120)
        self.rt.poll_replies()
        self.f.clock.now += 59
        self.rt.poll_replies()
        self.assertEqual(self.row()['vitality']['current'], 346)
        self.assertEqual(self.f.store.state.identity['vitality'],
                         dict(player, last_update=int(self.f.clock())))

    def test_show_crossing_due_second_uses_request_time_then_poll_charges_once(self):
        self.adopt()
        self.select_show()
        self.case.skill(self.rid)
        with self.crossing_clock():
            self.assertEqual(self.error(self.show()), 0)
        self.assertEqual(self.row()['vitality']['current'], 355)
        self.assertEqual(self.row()['vitality']['last_update'], 1059)
        self.assertEqual(self.rt.state['following']['next_cost'], 1060)
        self.rt.poll_replies()
        self.assertEqual(self.row()['vitality']['current'], 350)
        self.assertEqual(self.rt.state['following']['next_cost'], 1120)
        saved = self.f.path.read_bytes()
        self.rt.poll_replies()
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_cancel_crossing_due_second_uses_request_time_without_late_charge(self):
        self.adopt()
        self.case.skill(self.rid)
        with self.crossing_clock():
            self.assertEqual(self.error(self.case.skill(self.rid, 90041, flow=750)), 0)
        self.assertFalse(self.rt.state['following'])
        self.assertEqual(self.row()['vitality']['current'], 360)
        self.assertEqual(self.row()['vitality']['last_update'], 1059)
        self.assertEqual(self.row()['frozen_time'], 1059)
        saved = self.f.path.read_bytes()
        self.rt.poll_replies()
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_poll_crossing_due_second_keeps_its_own_settlement_clock(self):
        self.adopt()
        self.case.skill(self.rid)
        with self.crossing_clock():
            self.assertTrue(self.rt.poll_replies())
        self.assertEqual(self.row()['vitality']['current'], 355)
        self.assertEqual(self.row()['vitality']['last_update'], 1060)
        self.assertEqual(self.rt.state['following']['next_cost'], 1120)

    def test_show_follow_failure_retry_replay_and_cold_login_are_atomic(self):
        self.adopt()
        self.select_show()
        self.case.skill(self.rid)
        self.f.clock.now += 61
        before = copy.deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('show write failure')):
            with self.assertRaises(OSError):
                self.show()
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.error(self.show()), 0)
        self.assertEqual(self.row()['vitality']['current'], 350)
        saved = self.f.path.read_bytes()
        self.show()
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.reload()
        self.assertFalse(self.rt.state['following'])
        self.assertEqual(self.row()['vitality']['current'], 350)
        saved = self.f.path.read_bytes()
        self.show()
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_cancel_settles_due_follow_once_and_persists_across_login(self):
        self.adopt()
        self.case.skill(self.rid)
        self.f.clock.now += 61
        self.assertEqual(self.error(self.case.skill(self.rid, 90041, flow=702)), 0)
        self.assertEqual(self.row()['vitality']['current'], 355)
        self.assertFalse(self.rt.state['following'])
        saved = self.f.path.read_bytes()
        self.case.skill(self.rid, 90041, flow=702)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.reload()
        self.assertEqual(self.row()['vitality']['current'], 355)
        saved = self.f.path.read_bytes()
        self.case.skill(self.rid, 90041, flow=702)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_cancel_failure_preserves_due_cost_then_retry_charges_once(self):
        self.adopt()
        self.case.skill(self.rid)
        self.f.clock.now += 120
        before = copy.deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('cancel write failure')):
            with self.assertRaises(OSError):
                self.case.skill(self.rid, 90041, flow=703)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.case.skill(self.rid, 90041, flow=703)
        self.assertEqual(self.row()['vitality']['current'], 351)

    def test_cancel_after_scene_change_does_not_charge_unverified_follow_time(self):
        self.adopt()
        self.case.skill(self.rid)
        self.f.clock.now += 61
        self.f.c.npcs.scene = 'another-scene'
        self.case.skill(self.rid, 90041, flow=704)
        self.assertFalse(self.rt.state['following'])
        self.assertEqual(self.row()['vitality']['current'], 360)

    def test_lantern_food_exact300_full_rejection_replay_and_cold_login(self):
        pet_items.rules.cache_clear()
        for index, template in enumerate((30108030, 30108031)):
            with self.subTest(template=template):
                self.adopt(template, flow=710+index)
                proposed = copy.deepcopy(self.f.store.state)
                row = proposed.identity['activities']['pets']['owned'][str(self.rid)]
                row['vitality'].update(current=0, last_update=int(self.f.clock()), next_restore=2**32-1)
                proposed.items = [NormalItem(FOOD, 73333331+index, 3, 3, flags=1)]
                self.f.store._commit(proposed)
                player = copy.deepcopy(self.f.store.state.identity['vitality'])
                body = struct.pack('>BQii', 10, self.rid, FOOD, 1)
                raw = request(0x48db, body, 720+index)
                self.assertEqual(self.error(self.rt.handle_request(0x48db, raw)), 0)
                self.assertEqual(self.row()['vitality']['current'], 300)
                saved = self.f.path.read_bytes()
                self.rt.handle_request(0x48db, raw)
                self.assertEqual(self.f.path.read_bytes(), saved)
                self.reload()
                saved = self.f.path.read_bytes()
                self.rt.handle_request(0x48db, raw)
                self.assertEqual(self.f.path.read_bytes(), saved)
                self.assertEqual(self.error(self.rt.handle_request(0x48db, request(0x48db, body, 730+index))), 0)
                self.assertEqual(self.row()['vitality']['current'], 360)
                self.assertEqual(self.f.store.state.items[0].count, 1)
                saved = self.f.path.read_bytes()
                self.assertLess(self.error(self.rt.handle_request(0x48db, request(0x48db, body, 740+index))), 0)
                self.assertEqual(self.f.path.read_bytes(), saved)
                self.assertEqual(self.f.store.state.identity['vitality'], player)


if __name__ == '__main__':
    unittest.main()
