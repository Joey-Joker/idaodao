"""Native seller requests against the actual identity adapter and a temporary PurchaseStore."""
from copy import deepcopy
from dataclasses import replace
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from identity_hunting_pet_catalog import row
from native_identity_pets import adoption_record
from native_items import NormalItem, EquipmentItem, build_update
from native_pet_shop import PortableShop, SALE_ATTRIBUTE
from native_pet_shop_sales import ACTIVITY
from native_purchase_store import PurchaseError, PurchaseStore
from static.identity.test_native_identity_hunting_adapter import HuntingAdapter


OUTPUT = 0x2000000000


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class ShopSalesTests(unittest.TestCase):
    def setUp(self):
        HuntingAdapter.setUpClass()
        self.fixture = HuntingAdapter()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.host = self.fixture.host
        self.actor = self.host.mall.actor
        self.store = self.fixture.store
        self.host.c.calendar = SimpleNamespace(weekly=SimpleNamespace(packets=lambda _: []))
        self.session = self
        self.sequence = 7000
        self.seed(bound_silver=1000000)

    def seed(self, *items, **balances):
        proposed = deepcopy(self.store.state)
        proposed.items.extend(items)
        proposed.wallets.update(balances)
        self.store._commit(proposed)

    def enter(self):
        store = PurchaseStore(self.store.path, self.actor, self.store.policies, wall_clock=self.fixture.clock)
        self.store = self.host.mall.store = store
        self.host.tx.nonce = 'shop-reconnected'
        self.host.pet_shop = PortableShop(self.host)

    def scene_ready(self):
        return self.host.attribute_packets()

    def request(self, mid, body):
        self.sequence += 1
        return struct.pack('>IIQQI', 28 + len(body), mid, self.sequence, self.actor, mid) + body

    def send(self, mid, body):
        return self.handle_request(mid, self.request(mid, body))

    def handle_request(self, mid, packet):
        if mid == 0x48db:
            return self.host.pets.handle_request(mid, packet)
        return self.host.pet_shop.handle_request(mid, packet)

    def adopt_shop_pet(self):
        pet = adoption_record(row(30101251), 3, 'pet-shop-test', int(self.fixture.clock()))
        self.assertIn({'skill_id': 10061, 'max_level': 1}, pet['common_skills'])
        proposed = deepcopy(self.store.state)
        state = self.host.pets.state
        key = str(pet['rid'])
        state['owned'][key] = pet
        state['origins'][key] = {'fixture': True}
        proposed.identity['activities']['pets'] = state
        self.store._commit(proposed)
        return pet['rid']

    def enable_shop_pet(self):
        rid = self.adopt_shop_pet()
        replies = self.send(0x48db, struct.pack('>BQiB', 9, rid, 1, 1))
        self.assertEqual(self.entitlement(replies, SALE_ATTRIBUTE), 1)
        return rid

    def entitlement(self, replies, index):
        packet = next(p for p in replies if opcode(p) == 0xc63)
        return struct.unpack_from('>i', packet, 12 + 4 * index)[0]

    def shop_open(self):
        self.send(0x37de, struct.pack('>BQI', 1, 0, 10))

    def buy_request(self, shelf, count=1):
        return self.request(0x37de, struct.pack('>BQIiI', 2, 0, 10, shelf, count))

    def error(self, packets):
        return struct.unpack_from('>i', self.trade_reply(packets, 2), 41)[0]

    def sell_request(self, pos):
        return self.request(0x37de, struct.pack('>BQIIB', 3, 0, 2, pos, 0))

    def buyback_request(self, index):
        return self.request(0x37de, struct.pack('>BQIB', 4, 0, index, 0))

    def trade_reply(self, packets, action):
        return next(p for p in packets if opcode(p) == 0x37dd and p[12] == action)

    def original_decode(self, packet):
        from static.mall.emulate_empty_actor import CPU, STREAM

        cpu = CPU(packet[12:])
        cpu.reg.update(rdx=opcode(packet), r8=STREAM)
        self.assertEqual(cpu.run(0x3a66cf0), (0, len(packet)-12))
        return cpu

    def test_retired_membership_voucher_sales_and_buyback_use_bound_points(self):
        self.enable_shop_pet()
        self.shop_open()
        amount = {9554002: 1350, 9554003: 4050, 9554004: 16200}
        start = 1200
        guid = self.store.state.next_guid
        items = [NormalItem(template, guid + offset, 1, offset) for offset, template in enumerate(amount)]
        self.seed(*items, bound_points=start)

        bound = start
        for item in items:
            raw = self.sell_request(item.position)
            packets = self.session.handle_request(0x37de, raw)
            cpu = self.original_decode(self.trade_reply(packets, 3))
            self.assertEqual(cpu.read(OUTPUT + 17, 4), 0)
            self.assertNotIn(item, self.store.state.items)
            bound += amount[item.template_id]
            self.assertEqual(self.store.state.wallets['bound_points'], bound)
        self.enter()
        self.shop_open()
        self.send(0x37e3, b'\0')
        packets = self.session.handle_request(0x37de, self.buyback_request(0))
        cpu = self.original_decode(self.trade_reply(packets, 4))
        self.assertEqual(cpu.read(OUTPUT + 17, 4), 0)
        self.assertEqual(self.store.state.items, [items[0]])
        self.assertEqual(self.store.state.wallets['bound_points'], bound - amount[items[0].template_id])

    def test_sell_repurchase_preserve_same_stack_after_reload_and_replay(self):
        rid = self.adopt_shop_pet()
        replies = self.send(0x48db, struct.pack('>BQiB', 9, rid, 1, 1))
        self.assertEqual(self.entitlement(replies, SALE_ATTRIBUTE), 1)
        self.shop_open()
        self.seed(bound_silver=1500)
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3003, 3))), 0)
        item, = self.store.state.items
        raw = self.sell_request(item.position)
        replies = self.session.handle_request(0x37de, raw)
        cpu = self.original_decode(self.trade_reply(replies, 3))
        self.assertEqual(cpu.read(OUTPUT+17, 4), 0)
        self.assertEqual(cpu.read(OUTPUT+0x3a0, 1), 1)
        self.assertEqual(self.store.state.items, [])
        self.assertEqual(self.store.state.wallets['bound_silver'], 3)
        saved = self.store.path.read_bytes()
        self.session.handle_request(0x37de, raw)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.enter()
        self.assertEqual(self.entitlement(self.scene_ready(), SALE_ATTRIBUTE), 1)
        self.shop_open()
        ids, = self.send(0x37e1, b'\0')
        cpu = self.original_decode(ids)
        self.assertEqual((cpu.read(OUTPUT+9, 4), cpu.read(OUTPUT+13, 8)), (1, item.guid))
        detail, = self.send(0x37e3, b'\0')
        cpu = self.original_decode(detail)
        self.assertEqual((cpu.read(OUTPUT+5, 4), cpu.read(OUTPUT+15, 8)), (1, item.guid))
        raw = self.buyback_request(0)
        replies = self.session.handle_request(0x37de, raw)
        cpu = self.original_decode(self.trade_reply(replies, 4))
        self.assertEqual(cpu.read(OUTPUT+17, 4), 0)
        self.assertEqual(self.store.state.items, [item])
        self.assertEqual(self.store.state.wallets['bound_silver'], 0)
        self.assertEqual(self.store.state.identity['activities'][ACTIVITY], [])
        saved = self.store.path.read_bytes()
        self.session.handle_request(0x37de, raw)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_full_bag_wallet_cap_and_persistence_failure_leave_sale_state_consistent(self):
        self.enable_shop_pet()
        self.shop_open()
        item = NormalItem(30102001, 7771, 2, 14, flags=1)
        self.seed(item, bound_silver=500000000000)
        raw = self.sell_request(item.position)
        saved = self.store.path.read_bytes()
        reply = self.trade_reply(self.session.handle_request(0x37de, raw), 3)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.seed(bound_silver=0)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture sale write failure')):
            reply = self.trade_reply(self.session.handle_request(0x37de, raw), 3)
            self.assertEqual(struct.unpack_from('>i', reply, 29)[0], -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(struct.unpack_from('>i', self.trade_reply(self.session.handle_request(0x37de, raw), 3), 29)[0], 0)
        self.seed(*(NormalItem(9554051, 0x558800+i, 1, i) for i in range(self.store.state.bag_slots)))
        saved = self.store.path.read_bytes()
        raw = self.buyback_request(0)
        reply = self.trade_reply(self.session.handle_request(0x37de, raw), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        proposed = deepcopy(self.store.state)
        proposed.items.pop()
        proposed.wallets['bound_silver'] = 0
        self.store._commit(proposed)
        self.host.mall._restore()
        saved = self.store.path.read_bytes()
        reply = self.trade_reply(self.session.handle_request(0x37de, raw), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.seed(bound_silver=2)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture buyback write failure')):
            reply = self.trade_reply(self.session.handle_request(0x37de, raw), 4)
            self.assertEqual(struct.unpack_from('>i', reply, 29)[0], -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        reply = self.trade_reply(self.session.handle_request(0x37de, raw), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        actual, = (i for i in self.store.state.items if i.guid == item.guid)
        self.assertEqual(actual, replace(item, position=31))

    def test_buyback_keeps_twenty_in_original_index_order(self):
        self.enable_shop_pet()
        self.shop_open()
        self.seed(*(NormalItem(30102001, 0x335800+i, 1, i, flags=1) for i in range(21)))
        for i in range(21):
            raw = self.sell_request(i)
            reply = self.trade_reply(self.session.handle_request(0x37de, raw), 3)
            self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        rows = self.store.state.identity['activities'][ACTIVITY]
        self.assertEqual([r['guid'] for r in rows], list(range(0x335801, 0x335815)))
        self.assertIn(0x335801, self.store.inventory_guids(self.store.state))
        proposed = deepcopy(self.store.state)
        proposed.items.append(NormalItem(30102001, 0x335801, 1, 0, flags=1))
        with self.assertRaisesRegex(PurchaseError, 'Invalid sold item identity'):
            self.store._commit(proposed)
        reply = self.trade_reply(self.session.handle_request(0x37de, self.buyback_request(0)), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        self.assertEqual(self.store.state.items[0].guid, 0x335801)

    def test_equipment_money_type_and_any_bag_item_sale(self):
        self.enable_shop_pet()
        self.shop_open()
        equipment = EquipmentItem(4017438, 0x336622, 0, 0, flags=1)
        bag = NormalItem(9554051, 0x336633, 1, 1, flags=1)
        self.seed(equipment, bag, bound_points=0)
        reply = self.trade_reply(self.session.handle_request(0x37de, self.sell_request(equipment.position)), 3)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        self.assertEqual(self.store.state.wallets['bound_points'], 10000)
        reply = self.trade_reply(self.session.handle_request(0x37de, self.sell_request(bag.position)), 3)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        self.assertEqual(self.store.state.wallets['bound_silver'], 1000001)
        self.assertNotIn(bag, self.store.state.items)
        reply = self.trade_reply(self.session.handle_request(0x37de, self.buyback_request(0)), 4)
        self.assertEqual(struct.unpack_from('>i', reply, 29)[0], 0)
        self.assertEqual(self.store.state.wallets['bound_points'], 0)
        self.assertIn(equipment, self.store.state.items)

    def repair_reply(self, packets, action, *, materials=None):
        reply = self.trade_reply(packets, action)
        self.original_decode(reply)
        error, cost, size = struct.unpack_from('>iIi', reply, 21)
        self.assertEqual(len(reply), 33 + size * 8)
        ids = struct.unpack_from(f'>{size}i', reply, 33)
        counts = struct.unpack_from(f'>{size}I', reply, 33 + size * 4)
        self.assertEqual(dict(zip(ids, counts, strict=True)), materials or {})
        return error, cost

    def test_single_repair_updates_exact_guid_pays_bound_first_and_reloads(self):
        self.enable_shop_pet()
        self.shop_open()
        item = EquipmentItem(6001119, 0x336650, 0, 1000, flags=1)
        self.seed(item, bound_silver=1000, silver=400)
        raw = self.request(0x37de, struct.pack('>BQIII', 5, 0, 10, 2, 0))
        replies = self.handle_request(0x37de, raw)
        self.assertEqual(self.repair_reply(replies, 5), (0, 1250))
        repaired = replace(item, durability=2000)
        self.assertIn(build_update([repaired]), replies)
        self.assertEqual(self.store.state.items, [repaired])
        self.assertEqual(self.store.state.wallets['bound_silver'], 0)
        self.assertEqual(self.store.state.wallets['silver'], 150)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.repair_reply(self.handle_request(0x37de, raw), 5), (0, 1250))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.enter()
        self.shop_open()
        self.assertEqual(self.store.state.items, [repaired])
        self.assertEqual(self.repair_reply(self.handle_request(0x37de, raw), 5), (-1, 0))
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_body_repair_uses_both_original_equipment_pages_and_wallet(self):
        self.enable_shop_pet()
        self.shop_open()
        bag = EquipmentItem(6001119, 0x336651, 0, 1000, flags=1)
        pve = EquipmentItem(6003006, 0x336652, 2, 1000, container=1, flags=1)
        pvp = EquipmentItem(6005040, 0x336653, 6, 1000, container=8, flags=1)
        minimum = EquipmentItem(6003001, 0x336654, 3, 999, container=1, flags=1)
        healthy = EquipmentItem(6001119, 0x336655, 7, 2000, container=1, flags=1)
        proposal = deepcopy(self.store.state)
        proposal.items.append(bag)
        proposal.equipped.extend((pve, pvp, minimum, healthy))
        proposal.wallets['bound_silver'] = 118
        proposal.wallets['silver'] = 0
        self.store._commit(proposal)
        raw = self.request(0x37de, struct.pack('>BQI', 6, 0, 10))
        saved = self.store.path.read_bytes()
        self.assertEqual(self.repair_reply(self.handle_request(0x37de, raw), 6), (-1, 0))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.seed(silver=1)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture repair write failure')):
            self.assertEqual(self.repair_reply(self.handle_request(0x37de, raw), 6), (-1, 0))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state.equipped, proposal.equipped)
        replies = self.handle_request(0x37de, raw)
        self.assertEqual(self.repair_reply(replies, 6), (0, 119))
        repaired = [replace(pve, durability=1500), replace(pvp, durability=1500),
                    replace(minimum, durability=1000)]
        self.assertIn(build_update(repaired), replies)
        self.assertEqual(self.store.state.items, [bag])
        self.assertIn(healthy, self.store.state.equipped)
        self.assertEqual(self.store.state.wallets['bound_silver'], 0)
        self.assertEqual(self.store.state.wallets['silver'], 0)
        self.enter()
        for item in repaired:
            self.assertIn(item, self.store.state.equipped)

    def test_repair_missing_material_mode_owner_and_shop_are_uncharged(self):
        self.enable_shop_pet()
        material = EquipmentItem(6101181, 0x336656, 0, 1500, flags=1)
        permanent = EquipmentItem(4025051, 0x336657, 1, 1000, flags=1)
        self.seed(material, permanent, NormalItem(180931, 0x336658, 1, 2, flags=1))
        saved = self.store.path.read_bytes()
        body = struct.pack('>BQIII', 5, 0, 10, 2, 0)
        self.assertEqual(self.repair_reply(self.send(0x37de, body), 5), (-1, 0))
        self.shop_open()
        self.assertEqual(self.repair_reply(self.send(0x37de, body), 5), (-1, 0))
        self.assertEqual(self.repair_reply(self.send(0x37de, body[:-1]+b'\1'), 5), (-1, 0))
        self.assertEqual(self.send(0x37de, body+b'\0'), [])
        raw = self.request(0x37de, body)
        foreign = raw[:16] + (self.actor+1).to_bytes(8, 'big') + raw[24:]
        self.assertEqual(self.handle_request(0x37de, foreign), [])
        self.assertIsNone(self.send(0x37de, struct.pack('>BQIII', 5, 1, 10, 2, 0)))
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_material_single_ceil_and_bound_first_with_atomic_stack_updates(self):
        self.enable_shop_pet()
        self.shop_open()
        item = EquipmentItem(6101181, 0x336659, 0, 1599, flags=1)
        bound = NormalItem(180931, 0x33665a, 1, 2, flags=1)
        unbound = NormalItem(180931, 0x33665b, 5, 1)
        self.seed(item, bound, unbound, bound_silver=15000, silver=10000)
        raw = self.request(0x37de, struct.pack('>BQIII', 5, 0, 10, 2, 0))
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture repair write failure')):
            self.assertEqual(self.repair_reply(self.handle_request(0x37de, raw), 5), (-1, 0))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state.items, [item, bound, unbound])
        replies = self.handle_request(0x37de, raw)
        self.assertEqual(self.repair_reply(replies, 5, materials={180931: 2}), (0, 20050))
        repaired = replace(item, durability=2000)
        remaining = replace(unbound, count=4)
        self.assertIn(build_update([repaired, remaining], clear=[(2, 2)]), replies)
        self.assertEqual(self.store.state.items, [repaired, remaining])
        self.assertEqual(self.store.state.wallets['bound_silver'], 0)
        self.assertEqual(self.store.state.wallets['silver'], 4950)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.repair_reply(self.handle_request(0x37de, raw), 5, materials={180931: 2}),
                         (0, 20050))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.enter()
        self.assertEqual(self.store.state.items, [repaired, remaining])
        self.assertEqual(self.store.state.wallets['silver'], 4950)

    def test_material_body_totals_per_equipment_and_only_normal_if_materials_short(self):
        self.enable_shop_pet()
        self.shop_open()
        first = EquipmentItem(6101181, 0x33665c, 0, 1999, container=1, flags=1)
        second = EquipmentItem(6101182, 0x33665d, 1, 2399, container=1, flags=1)
        ordinary = EquipmentItem(6003006, 0x33665e, 2, 750, container=1, flags=1)
        material = NormalItem(180931, 0x33665f, 1, 0, flags=1)
        proposal = deepcopy(self.store.state)
        proposal.equipped.extend((first, second, ordinary))
        proposal.items.append(material)
        proposal.wallets['bound_silver'] = 199
        proposal.wallets['silver'] = 0
        self.store._commit(proposal)
        body = struct.pack('>BQI', 6, 0, 10)
        self.assertEqual(self.repair_reply(self.send(0x37de, body), 6), (0, 108))
        self.assertIn(first, self.store.state.equipped)
        self.assertIn(second, self.store.state.equipped)
        self.assertEqual(self.store.state.items, [material])
        self.assertEqual(self.store.state.wallets['bound_silver'], 91)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.repair_reply(self.send(0x37de, body), 6), (-1, 0))
        self.assertEqual(self.store.path.read_bytes(), saved)

        proposal.items[0] = replace(material, count=2)
        proposal.wallets['bound_silver'] = 198
        self.store._commit(proposal)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.repair_reply(self.send(0x37de, body), 6), (-1, 0))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.seed(bound_silver=199)
        replies = self.send(0x37de, body)
        self.assertEqual(self.repair_reply(replies, 6, materials={180931: 2}), (0, 199))
        repaired = [replace(first, durability=2000), replace(second, durability=2400),
                    replace(ordinary, durability=1500)]
        self.assertIn(build_update(repaired, clear=[(2, 0)]), replies)
        self.assertEqual(self.store.state.items, [])
        self.assertEqual(self.store.state.wallets['bound_silver'], 0)
        self.enter()
        for item in repaired:
            self.assertIn(item, self.store.state.equipped)

    def learn_reply(self, packets, rid, *, skill=10061):
        from static.mall.emulate_empty_actor import CPU, STREAM

        reply = next(packet for packet in packets if opcode(packet) == 0x48dc)
        error, tag, received, learned = struct.unpack('>iBQi', reply[12:])
        self.assertEqual((tag, received, learned), (3, rid, skill))
        cpu = CPU(reply[12:])
        cpu.reg.update(rdx=0x48dc, r8=STREAM)
        self.assertEqual(cpu.run(0x39a39b0), (0, 17))
        return error

    def test_learn_shop_only_consumes_one_bound_book_and_saves_enabled_skill(self):
        peacock = adoption_record(row(30101161), 3, 'learn-one', int(self.fixture.clock()))
        rid = peacock['rid']
        key = str(rid)
        proposed = deepcopy(self.store.state)
        state = self.host.pets.state
        state['owned'][key] = peacock
        state['origins'][key] = {'fixture': True}
        proposed.identity['activities']['pets'] = state
        self.store._commit(proposed)
        self.send(0x48db, struct.pack('>BQiB', 9, rid, 1, 1))
        self.assertEqual(self.entitlement(self.scene_ready(), SALE_ATTRIBUTE), 0)
        body = struct.pack('>BQi', 3, rid, 10061)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.learn_reply(self.send(0x48db, body), rid), -135034)
        self.assertEqual(self.store.path.read_bytes(), saved)
        bound = NormalItem(30106010, 0x336660, 2, 1, flags=1)
        unbound = NormalItem(30106010, 0x336661, 1, 0)
        self.seed(unbound, bound)
        raw = self.request(0x48db, body)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture learn write failure')):
            self.assertEqual(self.learn_reply(self.handle_request(0x48db, raw), rid), -135003)
        self.assertEqual(self.store.path.read_bytes(), saved)
        replies = self.handle_request(0x48db, raw)
        self.assertEqual(self.learn_reply(replies, rid), 0)
        self.assertEqual(self.entitlement(replies, SALE_ATTRIBUTE), 1)
        self.assertEqual(self.store.state.items, [unbound, replace(bound, count=1)])
        self.assertIn({'skill_id': 10061, 'max_level': 1}, self.host.pets.state['owned'][key]['common_skills'])
        saved = self.store.path.read_bytes()
        self.assertEqual(self.learn_reply(self.handle_request(0x48db, raw), rid), 0)
        self.assertEqual(self.learn_reply(self.send(0x48db, body), rid), -135016)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.enter()
        self.assertEqual(self.entitlement(self.scene_ready(), SALE_ATTRIBUTE), 1)
        self.shop_open()
        self.assertEqual(self.error(self.handle_request(0x37de, self.buy_request(3003))), 0)

    def test_learning_rejects_ineligible_owner_full_slots_and_dead_pet_before_debit(self):
        now = int(self.fixture.clock())
        cat = adoption_record(row(30101001), 3, 'wrong-species', now)
        peacock = adoption_record(row(30101161), 3, 'learn-full', now)
        peacock['common_skills'].extend([{'skill_id': 10001, 'max_level': 4}, {'skill_id': 10051, 'max_level': 4}])
        panda = adoption_record(row(30101171), 3, 'dead-learner', now)
        self.fixture.clock.now += int(row(30101171)['original']['iLifeTime'])
        panda['frozen_time'] = int(self.fixture.clock())
        state = self.host.pets.state
        for pet in (cat, peacock, panda):
            key = str(pet['rid'])
            state['owned'][key] = pet
            state['origins'][key] = {'fixture': True}
        proposed = deepcopy(self.store.state)
        proposed.identity['activities']['pets'] = state
        proposed.items = [NormalItem(30106010, 0x336662, 2, 0, flags=1),
                          NormalItem(30106009, 0x336663, 1, 1, flags=1)]
        self.store._commit(proposed)
        saved = self.store.path.read_bytes()
        for rid, skill, code in ((cat['rid'], 10061, -135014), (peacock['rid'], 10061, -135013),
                                 (panda['rid'], 10061, -135010), (1234, 10061, -135009),
                                 (peacock['rid'], 10021, -135013), (cat['rid'], 10021, -135014)):
            body = struct.pack('>BQi', 3, rid, skill)
            self.assertEqual(self.learn_reply(self.send(0x48db, body), rid, skill=skill), code)
            self.assertEqual(self.store.path.read_bytes(), saved)
        raw = self.request(0x48db, struct.pack('>BQi', 3, peacock['rid'], 10061))
        wrong_owner = raw[:16] + (self.actor+1).to_bytes(8, 'big') + raw[24:]
        self.assertEqual(self.handle_request(0x48db, wrong_owner), [])
        self.assertEqual(self.store.path.read_bytes(), saved)
