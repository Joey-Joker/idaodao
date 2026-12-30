"""宠物请求重发、技能书和寿命边界；只使用临时角色档。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import identity_hunting_pet_catalog as catalog
import identity_hunting_pet_protocol as wire
from identity_pet_management_protocol import delete_body, info_sync
from native_identity_pets import adoption_record
from native_items import NormalItem
from native_purchase_store import PurchaseStore
from pet_passive import max_effect
from static.identity import test_native_identity_pets as fixtures
from static.identity.test_native_identity_contracts import ACTOR, request


class PetRepairTests(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.Pets()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.f = self.case.f
        self.rt = self.case.rt
        self.pet, _ = self.case.adopt()
        self.rid = self.pet['rid']
        self.key = str(self.rid)
        self.flow = 30000

    def raw(self, body):
        self.flow += 1
        return request(0x48db, body, self.flow)

    def send(self, raw):
        return self.rt.handle_request(0x48db, raw)

    def skill(self, skill):
        return self.raw(struct.pack('>BiQiiiQ', 4, 1, self.rid, 0, skill, 0, ACTOR))

    def status(self, typ, enabled):
        return self.raw(struct.pack('>BQiB', 9, self.rid, typ, enabled))

    def ack(self, packets):
        return next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48dc)

    def test_old_cancel_replay_preserves_new_follow_and_current_snapshot(self):
        self.send(self.skill(90011))
        cancel = self.skill(90041)
        self.send(cancel)
        self.send(self.skill(90011))
        saved = self.f.path.read_bytes()
        packets = self.send(cancel)
        self.assertEqual(struct.unpack_from('>i', self.ack(packets), 25)[0], 90011)
        self.assertIn(info_sync(self.rt.state['owned'][self.key]), packets)
        self.assertEqual(self.rt.state['following']['rid'], self.rid)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_old_follow_replay_does_not_restore_spent_vitality(self):
        follow = self.skill(90011)
        self.send(follow)
        self.f.clock.now += 60
        self.rt.poll_replies()
        pet = self.rt.state['owned'][self.key]
        self.assertEqual(pet['vitality']['current'], 355)
        saved = self.f.path.read_bytes()
        packets = self.send(follow)
        self.assertIn(wire.vitality_notify(self.rid, pet['vitality']), packets)
        self.assertIn(info_sync(pet), packets)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_old_status_after_release_does_not_restore_deleted_pet(self):
        enabled = self.status(1, 1)
        self.send(enabled)
        self.send(self.raw(delete_body(self.rid)))
        saved = self.f.path.read_bytes()
        packets = self.send(enabled)
        self.assertLess(struct.unpack_from('>i', self.ack(packets), 12)[0], 0)
        self.assertIn(wire.pet_bag([]), packets)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_dead_pet_can_disable_previously_enabled_status(self):
        self.send(self.status(1, 1))
        self.f.clock.now = 1700000000.
        proposed = deepcopy(self.f.store.state)
        pet = proposed.identity['activities']['pets']['owned'][self.key]
        pet.update(birth_time=int(self.f.clock()) - int(catalog.row(pet['type_id'])['original']['iLifeTime']),
                   frozen_time=int(self.f.clock()))
        self.f.store._commit(proposed)
        packets = self.send(self.status(1, 0))
        self.assertEqual(struct.unpack_from('>i', self.ack(packets), 12)[0], 0)
        self.assertFalse(self.rt.state['owned'][self.key]['status_mask'] & 1)
        saved = self.f.path.read_bytes()
        self.assertLess(struct.unpack_from('>i', self.ack(self.send(self.status(1, 1))), 12)[0], 0)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_existing_passive_and_service_books_learn_consume_and_reload(self):
        supported = (10001, 10021, 10051, 10061, 10071, 10081, 10091, 10101)
        for skill_id in supported:
            with self.subTest(skill=skill_id):
                resource = next(r for r in catalog.catalog().values()
                                if skill_id in r['arrays']['mCommSkillArray'])
                pet = adoption_record(resource, 3, 'book-' + str(skill_id), int(self.f.clock()))
                pet['common_skills'] = []
                pet['status_mask'] = 1
                key = str(pet['rid'])
                state = self.rt.state
                state['owned'] = {key: pet}
                state['origins'] = {key: {'fixture': True}}
                proposed = deepcopy(self.f.store.state)
                proposed.identity['activities']['pets'] = state
                proposed.bag_slots = 32
                book = int(catalog.skills()[skill_id]['iLearnCostItemID'])
                proposed.items = [NormalItem(book, 80000000 + skill_id, 2, 0, flags=1)]
                self.f.store._commit(proposed)
                raw = self.raw(struct.pack('>BQi', 3, pet['rid'], skill_id))
                packets = self.send(raw)
                self.assertEqual(struct.unpack_from('>i', self.ack(packets), 12)[0], 0)
                self.assertEqual(self.f.store.state.items[0].count, 1)
                self.assertIn(skill_id, {s['skill_id'] for s in self.rt.state['owned'][key]['common_skills']})
                if skill_id == 10001:
                    self.assertEqual(self.f.store.state.bag_slots, 36)
                elif skill_id in (10051, 10071, 10081, 10091, 10101):
                    self.assertEqual(max_effect(self.f.store.state, catalog.skills()[skill_id]['eSkillType']),
                                     int(catalog.skills()[skill_id]['iEffectParam1']))
                loaded = PurchaseStore(self.f.path, ACTOR, self.f.policies, wall_clock=self.f.clock)
                self.assertEqual(loaded.state, self.f.store.state)
                saved = self.f.path.read_bytes()
                self.send(raw)
                self.assertEqual(self.f.path.read_bytes(), saved)

    def test_good_luck_upgrades_charge_original_costs_and_respect_pet_cap(self):
        resource = next(r for r in catalog.catalog().values()
                        if 10091 in r['arrays']['mCommSkillArray']
                        and r['arrays']['mCommSkillMaxLvArray'][r['arrays']['mCommSkillArray'].index(10091)] >= 4)
        pet = adoption_record(resource, 3, 'good-luck-upgrades', int(self.f.clock()))
        pet['common_skills'] = []
        pet['status_mask'] = 1
        key = str(pet['rid'])
        state = self.rt.state
        state['owned'] = {key: pet}
        state['origins'] = {key: {'fixture': True}}
        proposed = deepcopy(self.f.store.state)
        proposed.identity['activities']['pets'] = state
        proposed.items = [NormalItem(30106006, 90000001, 1, 0, flags=1)]
        proposed.wallets['silver'] = 2000000
        proposed.wallets['bound_silver'] = 0
        self.f.store._commit(proposed)

        for skill_id, effect, balance in ((10091, 500, 2000000), (10092, 1000, 1820000),
                                          (10093, 2000, 1460000), (10094, 3000, 380000)):
            raw = self.raw(struct.pack('>BQi', 3, pet['rid'], skill_id))
            packets = self.send(raw)
            self.assertEqual(struct.unpack_from('>i', self.ack(packets), 12)[0], 0)
            current = self.rt.state['owned'][key]
            self.assertEqual([entry['skill_id'] for entry in current['common_skills']], [skill_id])
            self.assertEqual(max_effect(self.f.store.state, 'PST_DOUBLE_AFFIX_PRODUCE'), effect)
            self.assertEqual(self.f.store.state.wallets['silver'], balance)
            loaded = PurchaseStore(self.f.path, ACTOR, self.f.policies, wall_clock=self.f.clock)
            self.assertEqual(loaded.state, self.f.store.state)
            saved = self.f.path.read_bytes()
            self.send(raw)
            self.assertEqual(self.f.path.read_bytes(), saved)

        before = deepcopy(self.f.store.state)
        level_five = self.raw(struct.pack('>BQi', 3, pet['rid'], 10095))
        self.assertLess(struct.unpack_from('>i', self.ack(self.send(level_five)), 12)[0], 0)
        self.assertEqual(self.f.store.state, before)

    def test_passive_book_save_failure_does_not_consume_or_enable_effect(self):
        resource = next(r for r in catalog.catalog().values() if 10001 in r['arrays']['mCommSkillArray'])
        pet = adoption_record(resource, 3, 'book-failure', int(self.f.clock()))
        pet['common_skills'] = []
        pet['status_mask'] = 1
        state = self.rt.state
        state['owned'] = {str(pet['rid']): pet}
        state['origins'] = {str(pet['rid']): {'fixture': True}}
        proposed = deepcopy(self.f.store.state)
        proposed.identity['activities']['pets'] = state
        proposed.items = [NormalItem(30106001, 89999999, 1, 0, flags=1)]
        self.f.store._commit(proposed)
        raw = self.raw(struct.pack('>BQi', 3, pet['rid'], 10001))
        saved = self.f.path.read_bytes()
        before = deepcopy(self.f.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('pet book disk failure')):
            self.assertLess(struct.unpack_from('>i', self.ack(self.send(raw)), 12)[0], 0)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(struct.unpack_from('>i', self.ack(self.send(raw)), 12)[0], 0)
        self.assertEqual(self.f.store.state.bag_slots, 36)


if __name__ == '__main__':
    unittest.main()
