"""三种待核宠物：真实入口、重登、保存失败与尚缺消费者的证据。"""
import copy
import hashlib
import json
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static.identity import test_native_identity_hunting_adapter as fixtures
from static.identity.test_native_identity_contracts import ACTOR, request
from native_identity import Identity
from native_items import EquipmentItem, NormalItem, equipment_union
from native_purchase_store import PurchaseStore
import identity_hunting_pet_catalog as catalog
import identity_pet_cage_catalog as cages
import native_identity_pet_items as pet_items
import native_inventory_store as store_io
from pet_passive import max_effect

PENDING = ROOT/'static/mall/current_item_use_pending_six_agents_20261125.json'
EXPECTED = {
    30101241: {10091: 4, 10101: 4},
    30101291: {10071: 4, 10101: 4},
    30101331: {10001: 4, 10061: 1, 90002: 1},
}
OBSERVATIONS = {}
WRITE_TARGETS = set()


class OriginalRules(unittest.TestCase):
    def test_current_pending_templates_and_unmodified_real_rules(self):
        rows = [r for r in json.loads(PENDING.read_bytes())['items']
                if r['use'] == 'pet_adoption_supported_passive_effects_pending']
        self.assertEqual({r['id']: r['skill_consumers_pending'] for r in rows},
                         {30101241: [10091], 30101291: [10071], 30101331: [90002]})
        for tid, expected in EXPECTED.items():
            resource = catalog.row(tid)
            pool = dict(zip(resource['arrays']['mCommSkillArray'],
                            resource['arrays']['mCommSkillWeightArray']))
            self.assertEqual({sid for sid, weight in pool.items() if weight}, set(expected))
            self.assertEqual(int(resource['original']['iAssignCommSkillNum']), len(expected))
            cage = cages.cage(tid)
            self.assertEqual(cage['pet_id'], tid)
            self.assertEqual(cage['raw']['other_effect'],
                             f"ActorAddPet({tid}, {cage['gender_rule']})")
        skills = catalog.skills()
        self.assertEqual((skills[10091]['eSkillType'], skills[10091]['iEffectParam1']),
                         ('PST_DOUBLE_AFFIX_PRODUCE', '500'))
        self.assertEqual((skills[10071]['eSkillType'], skills[10071]['iEffectParam1']),
                         ('PST_PITCH_ADDI_SECONDS', '1800'))
        self.assertEqual((skills[90002]['eSkillType'], skills[90002]['iEffectParam1'],
                          skills[90002]['iEffectParam2']), ('PST_SHOW', '20', '2500300'))
        pet_items.rules.cache_clear()
        self.addCleanup(pet_items.rules.cache_clear)
        audit = json.loads(pet_items.SOURCE.read_bytes())
        self.assertEqual(pet_items.rules(), audit['rules'])
        for name, digest in audit['sources'].items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(), digest)
        OBSERVATIONS['original_rules'] = {
            'templates': [r['id'] for r in rows],
            'real_rules_dependencies': audit['sources'],
            'food_parameter': pet_items.rules()['10']['type_param'],
            'life_parameter': pet_items.rules()['11']['type_param'],
        }


class PetPassiveFollowup(unittest.TestCase):
    def setUp(self):
        writer = store_io.atomic_replace
        temp_root = Path(tempfile.gettempdir()).resolve()

        def guarded(source, target):
            target_path = Path(target).resolve()
            self.assertTrue(target_path.is_relative_to(temp_root), str(target_path))
            WRITE_TARGETS.add(str(target_path))
            return writer(source, target)

        guard = patch.object(store_io, 'atomic_replace', side_effect=guarded)
        guard.start()
        self.addCleanup(guard.stop)
        fixtures.HuntingAdapter.setUpClass()
        self.f = fixtures.HuntingAdapter()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.c.travel.current_location = lambda: dict(x=0, y=0, z=7)
        self.flow = 2000
        pet_items.rules.cache_clear()
        self.addCleanup(pet_items.rules.cache_clear)

    def packet(self, mid, body):
        self.flow += 1
        return request(mid, body, self.flow)

    def send(self, mid, raw):
        return self.f.host.handle_request(mid, raw)

    def row(self, rid):
        return self.f.host.pets.state['owned'][str(rid)]

    def seed_cage(self, tid):
        draft = copy.deepcopy(self.f.store.state)
        slot = next(i for i in range(draft.bag_slots)
                    if all(item.position != i for item in draft.items))
        draft.items.append(NormalItem(tid, 7000000+self.flow, 1, slot, flags=1))
        self.f.store._commit(draft)
        return self.packet(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, slot, 0, 0, 1, 0, 0, 77))

    def adopt(self, tid):
        raw = self.seed_cage(tid)
        before = set(self.f.host.pets.state['owned'])
        packets = self.send(0x3e80, raw)
        ack = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>BiIi', ack, 12), (3, 0, tid, 77))
        key, = set(self.f.host.pets.state['owned'])-before
        return int(key), raw

    def status(self, rid, typ, flag):
        return self.packet(0x48db, struct.pack('>BQiB', 9, rid, typ, int(flag)))

    def error(self, packets):
        ack = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48dc)
        return int.from_bytes(ack[12:16], 'big', signed=True)

    def unchanged_on_disk_failure(self, mid, raw):
        before = copy.deepcopy(self.f.store.state)
        disk = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('followup disk failure')):
            with self.assertRaisesRegex(OSError, 'followup disk failure'):
                self.send(mid, raw)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), disk)

    def reload(self):
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies, wall_clock=self.f.clock,
                             mono_clock=self.f.store.mono_clock)
        expected = copy.deepcopy(self.f.store.state)
        expected.items.sort(key=lambda item: (item.container, item.position))
        self.assertEqual(cold.state, expected)
        self.f.store = cold
        self.f.c.active[2].store = cold
        self.f.host = Identity(self.f.c, lambda e, **k: self.f.events.append((e, k)),
                               clock=self.f.clock, rng=random.Random(0))
        return self.f.host.pets.initial()

    def test_three_actual_adoptions_failure_retry_replay_and_cold_skills(self):
        observed = {}
        for tid, expected in EXPECTED.items():
            with self.subTest(template=tid):
                raw = self.seed_cage(tid)
                self.unchanged_on_disk_failure(0x3e80, raw)
                packets = self.send(0x3e80, raw)
                ack = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
                self.assertEqual(struct.unpack_from('>BiIi', ack, 12), (3, 0, tid, 77))
                pet, = [p for p in self.f.host.pets.state['owned'].values() if p['type_id'] == tid]
                rid = pet['rid']
                self.assertEqual({s['skill_id']: s['max_level'] for s in pet['common_skills']}, expected)
                self.assertEqual(pet['status_mask'], 0)
                self.assertFalse(any(i.template_id == tid for i in self.f.store.state.items))
                self.reload()
                self.assertEqual(self.row(rid), pet)
                disk = self.f.path.read_bytes()
                self.send(0x3e80, raw)
                self.assertEqual(self.f.path.read_bytes(), disk)
                self.assertEqual(self.row(rid), pet)
                observed[str(tid)] = dict(skills=pet['common_skills'], failure_atomic=True,
                                          cold_persistent=True, replay_no_write=True)
        OBSERVATIONS['adoptions'] = observed

    def test_tiger_and_fox_activation_and_deactivation_are_atomic_and_persistent(self):
        observed = {}
        for tid, effect, value in ((30101241, 'PST_DOUBLE_AFFIX_PRODUCE', 500),
                                   (30101291, 'PST_PITCH_ADDI_SECONDS', 1800)):
            with self.subTest(template=tid):
                rid, _ = self.adopt(tid)
                self.assertEqual(max_effect(self.f.store.state, effect), 0)
                self.assertEqual(self.error(self.send(0x48db, self.status(rid, 2, True))), 0)
                self.assertEqual(max_effect(self.f.store.state, effect), 0)
                enable = self.status(rid, 1, True)
                self.unchanged_on_disk_failure(0x48db, enable)
                self.assertEqual(max_effect(self.f.store.state, effect), 0)
                self.assertEqual(self.error(self.send(0x48db, enable)), 0)
                self.assertEqual(max_effect(self.f.store.state, effect), value)
                self.reload()
                self.assertEqual(max_effect(self.f.store.state, effect), value)
                disable = self.status(rid, 1, False)
                self.unchanged_on_disk_failure(0x48db, disable)
                self.assertEqual(max_effect(self.f.store.state, effect), value)
                self.assertEqual(self.error(self.send(0x48db, disable)), 0)
                self.reload()
                self.assertEqual(max_effect(self.f.store.state, effect), 0)
                observed[str(tid)] = dict(effect=effect, selected_only=0, enabled=value,
                                          after_disable_and_reload=0, failure_atomic=True)
        OBSERVATIONS['passive_projection'] = observed

    def test_two_adopted_foxes_use_original_max_rule_after_cold_login(self):
        first, _ = self.adopt(30101291)
        second, _ = self.adopt(30101291)
        for rid in (first, second):
            self.assertEqual(self.error(self.send(0x48db, self.status(rid, 1, True))), 0)
        self.reload()
        self.assertEqual(max_effect(self.f.store.state, 'PST_PITCH_ADDI_SECONDS'), 1800)
        self.assertEqual(max_effect(self.f.store.state, 'PST_XIUWEI_ADD_RATE'), 1)
        self.assertEqual(self.error(self.send(0x48db, self.status(first, 1, False))), 0)
        self.assertEqual(max_effect(self.f.store.state, 'PST_PITCH_ADDI_SECONDS'), 1800)
        self.assertEqual(self.error(self.send(0x48db, self.status(second, 1, False))), 0)
        self.assertEqual(max_effect(self.f.store.state, 'PST_PITCH_ADDI_SECONDS'), 0)
        OBSERVATIONS['fox_max_rule'] = dict(two_enabled=1800, one_enabled=1800, none_enabled=0,
                                            independent_ningxin_percent=1)

    def test_tiger_real_manufacture_documents_base_item_without_luck_consumer(self):
        rid, _ = self.adopt(30101241)
        draft = copy.deepcopy(self.f.store.state)
        draft.items = [NormalItem(530231, 8000001, 2, 0)]
        draft.wallets['silver'] = 200000
        self.f.store._commit(draft)
        # 制造资格来自现有离线开放规则；不在测试里注入配方或好运结果。
        self.assertIn(7007, self.f.host.state['craft']['skills']['7']['recipes'])
        body = struct.pack('>ii', 7007, 1)+struct.pack('>iii', 1, 0, 1)+bytes(8)
        observed = []
        for enabled in (False, True):
            if enabled:
                self.assertEqual(self.error(self.send(0x48db, self.status(rid, 1, True))), 0)
                self.reload()
            effect = max_effect(self.f.store.state, 'PST_DOUBLE_AFFIX_PRODUCE')
            raw = self.packet(0x45cf, body)
            self.unchanged_on_disk_failure(0x45cf, raw)
            before = {i.guid for i in self.f.store.state.items}
            replies = self.send(0x45cf, raw)
            ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x45d0)
            self.assertEqual(struct.unpack_from('>ii', ack, 12), (7007, 0))
            item, = [i for i in self.f.store.state.items if i.guid not in before]
            self.assertIs(type(item), EquipmentItem)
            self.assertEqual(item.template_id, 6106003)
            observed.append(dict(enabled=enabled, projected_luck=effect,
                                 template_id=item.template_id, equipment_payload=equipment_union(item).hex()))
            disk = self.f.path.read_bytes()
            self.send(0x45cf, raw)
            self.assertEqual(self.f.path.read_bytes(), disk)
        self.assertEqual([r['projected_luck'] for r in observed], [0, 500])
        self.assertEqual(observed[0]['equipment_payload'], observed[1]['equipment_payload'])
        self.assertEqual(self.f.store.state.wallets['silver'], 0)
        self.reload()
        self.assertEqual(len([i for i in self.f.store.state.items if type(i) is EquipmentItem]), 2)
        OBSERVATIONS['tiger_real_crafts'] = observed

    def test_real_food_and_life_rules_preserve_each_adopted_skill_and_activation(self):
        rules = pet_items.rules()
        self.f.clock.now = 1700000100.
        observed = {}
        for tid in EXPECTED:
            with self.subTest(template=tid):
                rid, _ = self.adopt(tid)
                self.assertEqual(self.error(self.send(0x48db, self.status(rid, 1, True))), 0)
                draft = copy.deepcopy(self.f.store.state)
                pet = draft.identity['activities']['pets']['owned'][str(rid)]
                pet['birth_time'] = int(self.f.clock())-rules['11']['type_param']-1
                pet['frozen_time'] = int(self.f.clock())
                pet['vitality'].update(current=0, last_update=int(self.f.clock()), next_restore=2**32-1)
                draft.items = [NormalItem(rules['10']['template_id'], 9000001, 1, 0, flags=1),
                               NormalItem(rules['11']['template_id'], 9000002, 1, 1, flags=1)]
                self.f.store._commit(draft)
                skills = copy.deepcopy(pet['common_skills'])
                requests = []
                for tag in (10, 11):
                    raw = self.packet(0x48db, struct.pack('>BQi', tag, rid, rules[str(tag)]['template_id'])
                                      +(struct.pack('>i', 1) if tag == 10 else b''))
                    requests.append(raw)
                    before, disk = copy.deepcopy(self.f.store.state), self.f.path.read_bytes()
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('pet item disk failure')):
                        self.assertLess(self.error(self.send(0x48db, raw)), 0)
                    self.assertEqual(self.f.store.state, before)
                    self.assertEqual(self.f.path.read_bytes(), disk)
                    self.assertEqual(self.error(self.send(0x48db, raw)), 0)
                self.assertEqual(self.row(rid)['vitality']['current'], 300)
                self.assertEqual(self.row(rid)['birth_time'], int(self.f.clock())-1)
                self.assertEqual(self.row(rid)['common_skills'], skills)
                self.assertEqual(self.row(rid)['status_mask'] & 1, 1)
                self.reload()
                disk = self.f.path.read_bytes()
                for raw in requests:
                    self.assertEqual(self.error(self.send(0x48db, raw)), 0)
                self.assertEqual(self.f.path.read_bytes(), disk)
                self.assertEqual(self.row(rid)['common_skills'], skills)
                self.assertFalse(self.f.store.state.items)
                observed[str(tid)] = dict(food_vitality=300, remaining_age_seconds=1,
                                          skills_and_activation_preserved=True, failure_atomic=True,
                                          cold_replay_no_write=True, rules_injected=False)
        OBSERVATIONS['real_consumable_interaction'] = observed

    def test_gongsun_real_show_persists_owner_transaction_but_does_not_prove_nearby_dance(self):
        rid, _ = self.adopt(30101331)
        self.assertEqual(self.error(self.send(0x48db, self.status(rid, 2, True))), 0)
        raw = self.packet(0x48db, struct.pack('>BiQiii4i', 4, 1, rid, 0, 90002, 1, 100, 0, 7, 0))
        self.unchanged_on_disk_failure(0x48db, raw)
        self.assertNotIn('pet_show_ready_at_ms', self.f.host.state['activities'])
        replies = self.send(0x48db, raw)
        ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x48dc)
        self.assertEqual(struct.unpack_from('>iBQii4i', ack, 12), (0, 4, rid, 90002, 1, 100, 0, 7, 0))
        tags = [p[12] for p in replies if int.from_bytes(p[4:8], 'big') == 0x48dd]
        self.assertEqual(tags, [12, 13])
        self.assertEqual(self.row(rid)['vitality']['current'], 355)
        self.assertEqual(self.f.host.state['activities']['pet_show_ready_at_ms'], 1020000)
        self.f.clock.now += 19
        initial = self.reload()
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x4269 for p in initial))
        disk = self.f.path.read_bytes()
        replay = self.send(0x48db, raw)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x48dc for p in replay))
        self.assertEqual(self.f.path.read_bytes(), disk)
        self.assertEqual(self.row(rid)['vitality']['current'], 355)
        self.assertEqual({s['skill_id'] for s in self.row(rid)['common_skills']}, {10001, 10061, 90002})
        OBSERVATIONS['gongsun_show'] = dict(owner_ack_error=0, pet_vitality=355,
            cooldown_ready_ms=1020000, owner_response_pet_notify_tags=tags,
            observer_tag6_in_owner_response=False, cold_cooldown_restored=True,
            cold_replay_no_write=True, failure_atomic=True, nearby_visuals_tested=False)


if __name__ == '__main__':
    unittest.main()
