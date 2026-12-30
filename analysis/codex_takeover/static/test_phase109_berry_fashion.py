from copy import copy, deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from achievement_events import record_changes
from fashion_protocol import build_set_wire
from gift_catalog import load_catalog
from gm_core import execute
from native_equipment_catalog import catalog as equipment_catalog
from native_gifts import Gifts
from native_items import EquipmentItem, build_update, build_used
from native_mall_catalog import MallCatalog
from money_protocol import build_money_sync
from role_fashion_projection import project_role_fashion
import equipment_protocol
import native_equipment
import serialized_appearance_catalog as serialized
from static import test_phase108_xinfa_bundles as previous
from static import test_phase95_family_title_bundles as family
from static.test_native_fashion_advance import wardrobe_request
from static.test_phase49_original_fixed_bindings import result
from static.test_native_select_gifts import request

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase109_berry_fashion_baseline_20261202.json'
BOX, ITEM, FASHION = 1801566, 8103855, 4156


class BerryRules(unittest.TestCase):
    setUp = previous.XinfaBundleRules.setUp
    connect = previous.XinfaBundleRules.connect
    test_level_batch_full_bag_boundaries_and200ms = previous.XinfaBundleRules.test_level_one_batch_bag_thresholds_and_original200ms
    test_source_save_failure_same_bytes_retry = previous.XinfaBundleRules.test_source_save_failure_and_same_bytes_retry
    test_strict_script_and_both_item_lifetimes = previous.XinfaBundleRules.test_strict_scripts_and_all_five_source_reward_lifetimes

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_one_original_rule_all3826_prior_rules_and_both233_field_records(self):
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3827, 2626))
        expected = self.baseline['expected_rules']
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']), set(expected))
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids'])-set(expected))
        self.assertEqual(self.rules['items'][str(BOX)], expected[str(BOX)])
        self.assertEqual(expected[str(BOX)]['binding_token_normalization'], 'numeric_bind_get_2_to_true')
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(len(self.baseline['original_rows']), 2)
        self.assertTrue(all(len(v['row']) == 233 for v in self.baseline['original_rows'].values()))
        self.assertEqual(self.baseline['original_fashions'][str(ITEM)]['allowed_set_slots'], [4,22])

    def test_both_bindings_default_single_full_wallet_wire_hot_cold(self):
        for flags in (0,1):
            for batch in (0,1):
                with self.subTest(flags=flags, batch=batch):
                    mall, gifts, _ = self.connect(BOX, flags=flags, label=f'{flags}-{batch}')
                    mall.money_template = build_money_sync(mall.actor, range(1000,1038), negative=range(38),
                        weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)])
                    before = deepcopy(mall.store.state)
                    wire = mall.money()
                    raw = request(batch=batch, slot=7, actor=mall.actor, indices=(), amounts=())
                    replies = gifts.handle_request(0x3E80, raw)
                    self.assertEqual(result(replies), 0, self.events[-2:])
                    item, = mall.store.state.items
                    self.assertIs(type(item), EquipmentItem)
                    self.assertEqual((item.template_id,item.flags,item.expire_time,item.expire_duration,item.durability), (ITEM,1,0,0,0))
                    self.assertEqual(mall.money(), wire)
                    self.assertFalse(any(int.from_bytes(p[4:8],'big') == 0x6CD for p in replies))
                    self.assertTrue(build_used(BOX,1,flags) in replies)
                    for field, value in vars(before).items():
                        if field not in {'items','receipts','gift_ready_at','next_guid'}:
                            self.assertEqual(getattr(mall.store.state,field), value, field)
                    after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    self.assertEqual(result(gifts.handle_request(0x3E80,raw)), 0)
                    self.assertEqual(mall.store.state, after)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    cold, handler, _ = self.connect(BOX, flags=flags, label=f'{flags}-{batch}')
                    self.assertEqual(cold.store.state, after)
                    self.assertEqual(result(handler.handle_request(0x3E80,raw)), 0)
                    self.assertEqual(cold.store.path.read_bytes(), saved)

    def test_equipment_loader_adds_only_one_original_row_and_checks_resource_hash(self):
        current = type(equipment_catalog())()
        load = serialized.load_items
        with patch.object(serialized, 'load_items', side_effect=lambda source, sha, **kw:{} if source == serialized.BERRY_GIFT_SOURCE else load(source, sha, **kw)):
            before = type(current)()
        self.assertEqual(current._items, before._items)
        self.assertEqual(set(current._legacy_items)-set(before._legacy_items), {str(ITEM)})
        for key, row in before._legacy_items.items():
            self.assertEqual(current._legacy_items[key], row, key)
        expected = dict(self.baseline['original_equipment'][str(ITEM)],
            quality=self.baseline['original_rows'][str(ITEM)]['row']['enumQuality'])
        self.assertEqual(current.row(ITEM), expected)
        self.assertEqual(current.flags_after_equip(ITEM, 0), 1)
        read = Path.read_bytes
        with patch.object(Path, 'read_bytes', lambda p:b'{}' if p == serialized.BERRY_GIFT_SOURCE else read(p)):
            with self.assertRaisesRegex(ValueError, 'Serialized appearance resource changed'):
                type(current)()

    def test_quality_preserves_every_fixed_and_serialized_original_enum(self):
        current = equipment_catalog()
        for key, row in {**current._items, **current._legacy_items}.items():
            if 'raw_hex' in row:
                self.assertEqual(current.quality(int(key)), struct.unpack_from('<i', bytes.fromhex(row['raw_hex']), 0x10)[0], key)
        for source in (serialized.SOURCE, serialized.CLOUD_SOURCE, serialized.FIXED_GIFT_SOURCE,
                serialized.FIXED_GIFT_TIMED_SOURCE, serialized.BERRY_GIFT_SOURCE):
            for key, row in json.loads(source.read_bytes()).items():
                self.assertEqual(current.quality(int(key)), row['enumQuality'], key)
        self.assertEqual(current.quality(ITEM), 4)


class BerrySessions(unittest.TestCase):
    enter = family.FamilyTitleSessions.enter
    make_fixture = family.FamilyTitleSessions.make_fixture
    cold = family.FamilyTitleSessions.cold
    packet = family.FamilyTitleSessions.packet
    unchanged = family.FamilyTitleSessions.unchanged

    def source(self, fixture, session, mall, flags):
        before = deepcopy(mall.store.state)
        fixture.tick += 1
        execute(mall, dict(action='grant', template_id=BOX, count=1, bound=flags), f'{fixture.tick:032x}')
        fixture.mono[0] += 1
        raw = fixture.use(session, mall, BOX)
        added, = [i for i in mall.store.state.items if i.guid not in {v.guid for v in before.items}]
        self.assertIs(type(added), EquipmentItem)
        self.assertEqual((added.template_id, added.flags, added.expire_time, added.expire_duration), (ITEM, 1, 0, 0))
        self.assertEqual(mall.store.state.wallets, before.wallets)
        return added, (session.gifts.nonce, raw)

    def move_raw(self, fixture, source, destination, *, count=0):
        return self.packet(fixture, 0x3E80, struct.pack('>BBHBHHi', 1, *source, *destination, count, fixture.tick))

    def move(self, fixture, session, mall, item, destination):
        raw = self.move_raw(fixture, (item.container, item.position), destination)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        command = equipment_protocol.decode_request(0x3E80, raw, fixture.actor)
        plan = native_equipment.quote(dict(session.cultivation.role, inventory=[vars(i) for i in before.items],
            equipped=[vars(i) for i in before.equipped], bag_slots=before.bag_slots), before.cultivation['equipment'], command, fixture.wall[0])
        expected = deepcopy(before)
        (expected.items if item.container == 2 else expected.equipped).remove(item)
        target = replace(item, container=destination[0], position=destination[1], flags=1)
        self.assertFalse(any((i.container,i.position) == destination for i in (*expected.items,*expected.equipped)))
        (expected.items if destination[0] == 2 else expected.equipped).append(target)
        token = 'cv_'+sha256(session.cultivation.nonce.encode()+b'\0equipment\0'+raw).hexdigest()
        responses = [build_update([target], clear=[(item.container,item.position)]), *plan['response']]
        expected.cultivation_history[token] = dict(system='equipment', command=command, response=[p.hex() for p in responses])
        _, expected.powers = session.prepare_identity_profile(expected)
        record_changes(before, expected, mall.store)
        with patch('native_purchase_store.os.replace', side_effect=OSError('phase109 physical save')) as failed:
            with self.assertRaises(OSError):
                session.handle_request(0x3E80, raw)
        self.assertTrue(failed.called)
        self.unchanged(mall, before, saved)
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)
        return target, (session.cultivation.nonce, raw)

    def wardrobe(self, fixture, session, mall, action, body, *, item=None):
        fixture.tick += 1
        raw = wardrobe_request(fixture.actor, action, body, fixture.tick)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        expected = deepcopy(before)
        if action == 1:
            expected.items.remove(item)
            expected.fashion_owned[FASHION] = 0
        elif action == 2:
            expected.fashion_sets[body[0]] = body[1:-4].hex()
        else:
            self.assertEqual(action, 3)
            expected.fashion_active = body[0]
        record_changes(before, expected, mall.store)
        with patch('native_purchase_store.os.replace', side_effect=OSError('phase109 wardrobe save')) as failed:
            if action == 1:
                packets = session.handle_request(0x48A, raw)
                ack, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == action]
                self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
            else:
                with self.assertRaises(OSError):
                    session.handle_request(0x48A, raw)
        self.assertTrue(failed.called)
        self.unchanged(mall, before, saved)
        packets = session.handle_request(0x48A, raw)
        ack, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == action]
        self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
        self.assertEqual(mall.store.state, expected)
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        session.handle_request(0x48A, raw)
        self.unchanged(mall, after, saved)
        return raw

    def recover(self, session, mall, sources, moves):
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        for nonce, raw in sources:
            original = Gifts(mall, session.gifts.role, nonce, session.gifts.emit, catalog=session.gifts.catalog)
            self.assertIsNone(session.gifts.replay_request(raw))
            self.assertEqual(result(original.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
        for nonce, raw in moves:
            original = copy(session.cultivation)
            original.nonce = nonce
            self.assertEqual(result(original.handle_ordinary_equipment(raw)), 0)
            self.unchanged(mall, before, saved)

    def test_actual_both_source_flags_three_bodies_both_physical_pages_and_waists_wardrobe_io_cold(self):
        for gender in range(3):
            fixture, session, mall, _ = self.make_fixture(family=False)
            session.close()
            fixture.role['model'] = (struct.pack('>I', gender)+bytes.fromhex(fixture.role['model'])[4:]).hex()
            session, mall = self.enter(fixture)
            base = deepcopy(mall.store.state)
            for flags in (0,1):
                with self.subTest(gender=gender, flags=flags):
                    mall.store._commit(deepcopy(base))
                    mall._restore()
                    item, opening = self.source(fixture, session, mall, flags)
                    sources, history = [opening], []
                    for container in (1,8):
                        for slot in (20,38):
                            item, receipt = self.move(fixture, session, mall, item, (container,slot))
                            history.append(receipt)
                            self.assertEqual(project_role_fashion(mall.store.state, now=fixture.wall[0])['equipment'][slot], ITEM)
                            if slot == 20:
                                session, mall = self.cold(fixture, session, mall)
                                self.assertIn(item, mall.store.state.equipped)
                            position = next(p for p in range(mall.store.state.bag_slots) if p not in {i.position for i in mall.store.state.items})
                            item, receipt = self.move(fixture, session, mall, item, (2,position))
                            history.append(receipt)
                    collect = self.wardrobe(fixture, session, mall, 1, struct.pack('>BHi', 2, item.position, 109), item=item)
                    for slot in (4,22):
                        self.wardrobe(fixture, session, mall, 3, struct.pack('>Bi', 0, 109))
                        ids = [0]*35
                        ids[slot] = FASHION
                        self.wardrobe(fixture, session, mall, 2, bytes([1])+build_set_wire(ids)+struct.pack('>i', 109))
                        self.wardrobe(fixture, session, mall, 3, struct.pack('>Bi', 1, 109))
                        self.assertEqual(project_role_fashion(mall.store.state, now=fixture.wall[0])['equipment'][slot+16], ITEM)
                    session, mall = self.cold(fixture, session, mall)
                    self.assertEqual(mall.store.state.fashion_owned[FASHION], 0)
                    self.assertEqual(project_role_fashion(mall.store.state, now=fixture.wall[0])['equipment'][38], ITEM)
                    duplicate, opening = self.source(fixture, session, mall, flags)
                    sources.append(opening)
                    raw = wardrobe_request(fixture.actor, 1, struct.pack('>BHi', 2, duplicate.position, 110), fixture.tick+1)
                    fixture.tick += 1
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    packets = session.handle_request(0x48A, raw)
                    ack, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == 1]
                    self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
                    self.unchanged(mall, before, saved)
                    session, mall = self.cold(fixture, session, mall)
                    self.recover(session, mall, sources, history)
            session.close()

    def test_actual_item_wrong_physical_slot_quantity_and_wrong_wardrobe_container_preserved(self):
        fixture, session, mall, _ = self.make_fixture(family=False)
        item, _ = self.source(fixture, session, mall, 0)
        for slot, quantity in ((21,0), (20,2)):
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            raw = self.move_raw(fixture, (2,item.position), (1,slot), count=quantity)
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
        raw = wardrobe_request(fixture.actor, 1, struct.pack('>BHi', 1, item.position, 109), fixture.tick+1)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        packets = session.handle_request(0x48A, raw)
        ack, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == 1]
        self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
        self.unchanged(mall, before, saved)
        session.close()
