"""原表绑定恢复的121礼盒与8件旧外装；事务全部使用系统临时档。"""
from collections import Counter
from copy import copy, deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
import json
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

from gift_catalog import load_catalog, parse_fixed
from native_gifts import Gifts
from native_item_lifetime import initial_fields, activate
from native_items import EquipmentItem, NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from role_fashion_projection import project_role_fashion
from native_cultivation import Cultivation
from native_growth_profile import compose_profile
from native_equipment_catalog import catalog as equipment_catalog
from career_profiles import load_profiles
from progression_state import scaled_powers
import native_equipment

ACTOR = 281475032260659
BASELINE = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase49_original_fixed_binding_baseline_20261130.json'


def request(tick=1, slot=7, batch=1):
    body = struct.pack('>BBHBIHHHi', 3, 2, slot, 0, 0, batch, 0, 0, 77)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3E80, 0, tick, ACTOR, 0x3E80) + body


def result(packets):
    ack = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x3E81)
    return struct.unpack_from('>i', ack, 13)[0]


class OriginalFixedBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.original = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.mall_catalog = MallCatalog()
        cls.catalog = load_catalog()

    def setUp(self):
        self.temporary = TemporaryDirectory(prefix='phase49_fixed_bindings_')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def connect(self, box, flags=0, *, suffix='', count=1, full=False, wall=lambda: 1796036000, mono=lambda: 100.):
        rule = next(row for row in self.baseline['candidates'] if row['id'] == box)
        catalog = copy(self.mall_catalog)
        required = {box, 2002018, *(grant['template_id'] for grant in rule['grants'])}
        catalog.policies = {tid: self.mall_catalog.policies[tid] for tid in required}
        items = [NormalItem(box, 5, count, 7, flags=flags)]
        if full:
            items += [NormalItem(2002018, 100 + pos, 9999, pos) for pos in range(32) if pos != 7]
        bag = NS(items={(item.container, item.position): item for item in items},
                 effect_handler=NS(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=mono))
        owner = NS(actor=ACTOR, save_path=self.root / f'{box}-{flags}{suffix}.json',
                   bag=bag, transfers=NS(stack_limits={}))
        with patch('native_mall.PurchaseStore', side_effect=lambda *args, **kwargs: PurchaseStore(*args, wall_clock=wall, **kwargs)):
            mall = Mall(owner, 'phase49', lambda *args, **kwargs: None, catalog=catalog)
        role = dict(actor_id=ACTOR, career=5, level=max(1, rule['min_level']), model=bytes(4).hex())
        return mall, Gifts(mall, role, 'phase49-fixed-bindings', lambda *args, **kwargs: None,
                           catalog=self.catalog, clock=mono)

    def test_all_121_candidates_have_original_fixed_rules(self):
        expected = set(map(str, self.baseline['candidate_ids']))
        self.assertEqual(len(expected), 121)
        self.assertFalse(expected - self.catalog['items'].keys(), 'original-binding boxes are still unsupported')
        self.assertFalse(expected & self.catalog['unsupported'].keys())
        for key in sorted(expected):
            with self.subTest(box=key):
                row = self.catalog['items'][key]
                original = self.original[key]
                self.assertEqual(row['script'], original['other_effect'])
                self.assertEqual(row['binding'], self.policies[key]['binding'])
                expected_grants = parse_fixed(original['other_effect'])
                for grant in expected_grants:
                    grant['binding'] = self.policies[str(grant['template_id'])]['binding']
                self.assertEqual(row['grants'], expected_grants)
                self.assertEqual((row['min_level'], row['max_level']), (original['min_level'], original['max_level']))

    def test_all_boxes_bound_and_unbound_open_once_then_cold_replay(self):
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    mall, gifts = self.connect(box, flags)
                    mall.persist()
                    wallets = dict(mall.store.state.wallets)
                    raw = request()
                    self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                    rule = self.catalog['items'][str(box)]
                    expected = Counter()
                    for grant in rule['grants']:
                        bound = grant['bound']
                        if bound is None:
                            bound = bool(flags & 1) or rule['binding'] in (1, 2)
                        expected[(grant['template_id'], int(bool(bound) or grant['binding'] == 2))] += grant['count']
                    actual = Counter()
                    for item in mall.store.state.items:
                        actual[(item.template_id, item.flags)] += 1 if isinstance(item, EquipmentItem) else item.count
                        policy = self.policies[str(item.template_id)]
                        self.assertIn(policy['expire_type'], (0, 3))
                        self.assertEqual((item.expire_time, item.expire_duration),
                                         (0, policy['expire_duration'] if policy['expire_type'] else 0))
                    self.assertEqual(actual, expected)
                    self.assertEqual(mall.store.state.wallets, wallets)
                    saved = mall.store.path.read_bytes()
                    self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    cold, cold_gifts = self.connect(box, flags)
                    self.assertEqual(cold.store.state, mall.store.state)
                    self.assertEqual(result(cold_gifts.handle_request(0x3E80, raw)), 0)
                    self.assertEqual(cold.store.path.read_bytes(), saved)

    def test_failed_save_preserves_source_binding_timers_and_receipt(self):
        for box in (1000837, 1001202, 2490083):
            with self.subTest(box=box):
                mall, gifts = self.connect(box)
                mall.persist()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase49 isolated disk failure')):
                    self.assertEqual(result(gifts.handle_request(0x3E80, request())), -120008)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(result(gifts.handle_request(0x3E80, request())), 0)

    def test_multi_reward_full_bag_rolls_back_and_single_reward_reuses_source_slot(self):
        for box, succeeds in ((1000837, False), (1001295, True)):
            with self.subTest(box=box):
                mall, gifts = self.connect(box, full=True)
                mall.persist()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                error = result(gifts.handle_request(0x3E80, request()))
                self.assertEqual(error == 0, succeeds)
                if succeeds:
                    self.assertEqual(len(mall.store.state.items), 32)
                    self.assertFalse(any(item.template_id == box for item in mall.store.state.items))
                else:
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_fixed_boxes_reject_unapproved_batch_without_consuming(self):
        mall, gifts = self.connect(1000837, count=2)
        mall.persist()
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(gifts.handle_request(0x3E80, request(batch=2))), -120008)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_all_five_use_clocks_preserve_original_duration_and_do_not_restart(self):
        for row in self.baseline['timed_reward_rows']:
            with self.subTest(template=row['id']):
                duration = row['duration']
                self.assertEqual(initial_fields(row['id'], 1000), (0, duration))
                item = EquipmentItem(row['id'], 5, 0, 0, expire_duration=duration)
                started = activate(item, 2000)
                self.assertEqual((started.expire_time, started.expire_duration), (2000 + duration, 0))
                self.assertEqual(activate(started, 3000), started)
                with self.assertRaisesRegex(ValueError, 'item_expired'):
                    activate(started, 2000 + duration)

    def test_thirty_day_mount_opens_collects_projects_and_expires_after_cold_login(self):
        from native_fashion import Fashion
        from fashion_protocol import build_set_wire
        now = [1000]
        mono = lambda: 100. + now[0] - 1000
        mall, gifts = self.connect(1001202, wall=lambda: now[0], mono=mono)
        self.assertEqual(result(gifts.handle_request(0x3E80, request())), 0)
        item, = mall.store.state.items
        self.assertEqual((item.template_id, item.expire_time, item.expire_duration), (4013029, 0, 2592000))
        role = dict(actor_id=ACTOR, career=5, level=130, model=bytes(4).hex())
        fashion = Fashion(mall, role, lambda *args, **kwargs: None)
        body = struct.pack('>BBHi', 1, 2, item.position, 17)
        raw = struct.pack('>IIIIQI', 28 + len(body), 0x48A, 0, 2, ACTOR, 0x48A) + body
        packets = fashion.handle_request(0x48A, raw)
        ack = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x48B)
        self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
        self.assertEqual(mall.store.state.fashion_owned[2621], 2593000)
        self.assertFalse(mall.store.state.items)
        ids = [0] * 35
        ids[29 - 16] = 2621
        fashion.commit(sets={1: build_set_wire(ids).hex()}, active=1)
        cold, _ = self.connect(1001202, wall=lambda: now[0], mono=mono)
        self.assertEqual(cold.store.state.fashion_owned[2621], 2593000)
        self.assertEqual(project_role_fashion(cold.store.state, now=2592999)['equipment'][29], 4013027)
        self.assertEqual(project_role_fashion(cold.store.state, now=2593000)['equipment'][29], 0)


    def test_eight_original_outfits_open_wear_bind_project_and_cold_login_on_both_pages(self):
        targets = set(self.baseline['new_physical_targets'])
        boxes = [row for row in self.baseline['candidates'] if any(grant['template_id'] in targets for grant in row['grants'])]
        seen = set()
        equipment = equipment_catalog()
        base = load_profiles(130)[5]
        for rule in boxes:
            for container in (1, 8):
                with self.subTest(box=rule['id'], container=container):
                    now = [1000]
                    mono = lambda: 100. + now[0] - 1000
                    mall, gifts = self.connect(rule['id'], suffix=f'-page{container}', wall=lambda: now[0], mono=mono)
                    role = dict(actor_id=ACTOR, career=5, level=130, model=bytes(4).hex())
                    def prepare(progress, *, equipped):
                        profile = compose_profile(base, mall.store.state, cultivation=progress, equipped=equipped)
                        return profile, scaled_powers(mall.store.state.powers, profile)
                    events = []
                    engine = Cultivation(mall, role, 'phase49-outfits', lambda event, **details: events.append((event, details)),
                        adapters={'equipment': native_equipment}, prepare_profile=prepare, post_commit=lambda profile: [])
                    self.assertEqual(result(gifts.handle_request(0x3E80, request())), 0)
                    for index, item in enumerate(list(mall.store.state.items), 1):
                        self.assertIn(item.template_id, targets)
                        seen.add(item.template_id)
                        row = equipment.row(item.template_id)
                        sex = next(value for value in row['sex_demand'] if value in (1, 2, 3))
                        engine.role['model'] = (sex - 1).to_bytes(4, 'big').hex()
                        slot = row['allowed_slots'][0]
                        body = struct.pack('>BBHBHHi', 1, 2, item.position, container, slot, 0, 77)
                        raw = struct.pack('>IIQQI', 28 + len(body), 0x3E80, index, ACTOR, 0x3E80) + body
                        self.assertEqual(result(engine.handle_request(0x3E80, raw)), 0, events)
                        worn = next(value for value in mall.store.state.equipped if value.guid == item.guid)
                        self.assertEqual(worn.flags, 1)
                        deadline = now[0] + row['expire_duration'] if row['expire_type'] else 0
                        self.assertEqual((worn.expire_time, worn.expire_duration), (deadline, 0))
                        self.assertEqual(project_role_fashion(mall.store.state, now=now[0])['equipment'][slot], item.template_id)
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(result(engine.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    cold = PurchaseStore(mall.store.path, ACTOR, mall.store.policies, wall_clock=lambda: now[0], mono_clock=mono)
                    self.assertEqual(cold.state.equipped, mall.store.state.equipped)
                    if any(item.expire_time for item in cold.state.equipped):
                        now[0] = min(item.expire_time for item in cold.state.equipped)
                        self.assertTrue(engine.expire_items())
                        self.assertFalse(mall.store.state.equipped)
        self.assertEqual(seen, targets)


if __name__ == '__main__':
    unittest.main()
