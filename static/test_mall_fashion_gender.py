"""Replay the four gender-gated fashion purchases through the game session."""
import copy
import struct
import unittest
from collections import Counter
from unittest.mock import patch

import test_career_session_integration as fixture
from fashion_protocol import build_set_wire
from native_role_store import save_roles
from native_system_chat import SYSTEM_NOTICE
from role_fashion_projection import project_role_fashion
from test_native_mall import request as purchase


PRODUCTS = {
    2804: (21800, 0, 2490241),
    2805: (21800, 1, 2490241),
    8809: (12800, 0, 8102260),
    8810: (12800, 1, 8102260),
}
FASHIONS = {
    2490241: [(6000346, 1867, 0, 16), (6000347, 1868, 2, 18),
              (6000348, 1869, 3, 19), (6000349, 1870, 6, 22)],
    8102260: [(8102260, 4126, 4, 20)],
}


def result(replies, opcode, offset=12):
    packet = next(packet for packet in replies if fixture.op(packet) == opcode)
    return struct.unpack_from('>i', packet, offset)[0]


class GenderFashionPurchaseTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)

    def enter(self, gender, product):
        base = self.case.session.roles.roles[0]
        model = struct.pack('>i', gender).hex() + base['model'][8:]
        role = dict(base, actor_id=base['actor_id'] + 10 * product + gender,
                    career=5, level=130, model=model)
        save_roles(self.case.root / 'offline_roles.json', [role])
        session = self.case.fresh()
        self.case.login(session)
        self.case.select(session, role)
        return session, role

    @staticmethod
    def packet(role, opcode, sequence, body):
        return struct.pack('>IIQQI', 28 + len(body), opcode, sequence, role['actor_id'], opcode) + body

    def test_all_eight_allowed_purchases_open_collect_wear_and_reload(self):
        for product, (price, currency, template) in PRODUCTS.items():
            for gender in (1, 2):
                with self.subTest(product=product, gender=gender):
                    session, role = self.enter(gender, product)
                    mall = session.active[2]
                    before = copy.deepcopy(mall.store.state)
                    payload = purchase([(product, 1, price, currency)], actor=role['actor_id'])
                    reply = session.handle_request(0x3a6b, payload)
                    self.assertEqual(result(reply, 0x3a6c), 0)
                    wallet = ('points', 'bound_points')[currency]
                    self.assertEqual(mall.store.state.wallets, {**before.wallets, wallet: before.wallets[wallet] - price})
                    item = next(item for item in mall.store.state.items if item.template_id == template)
                    self.assertEqual(item.flags, currency)
                    saved = mall.store.path.read_bytes()
                    self.assertEqual(result(session.handle_request(0x3a6b, payload), 0x3a6c), 0)
                    self.assertEqual(mall.store.path.read_bytes(), saved)

                    if template == 2490241:
                        opening = self.packet(role, 0x3e80, 20, struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 77))
                        self.assertEqual(result(session.handle_request(0x3e80, opening), 0x3e81, 13), 0)
                        self.assertFalse(any(item.template_id == template for item in mall.store.state.items))
                        self.assertEqual(Counter(i.template_id for i in mall.store.state.items if i.guid >= before.next_guid),
                                         Counter(tid for tid, *_ in FASHIONS[template]))
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(result(session.handle_request(0x3e80, opening), 0x3e81, 13), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)

                    slots = [0] * 35
                    for tick, (tid, fid, slot, _) in enumerate(FASHIONS[template], 30):
                        item = next(item for item in mall.store.state.items if item.template_id == tid)
                        collect = self.packet(role, 0x48a, tick, struct.pack('>BBHi', 1, 2, item.position, 77))
                        self.assertEqual(result(session.handle_request(0x48a, collect), 0x48b), 0)
                        self.assertEqual(mall.store.state.fashion_owned[fid], 0)
                        slots[slot] = fid
                    wire = build_set_wire(slots, name='芳姿')
                    configure = self.packet(role, 0x48a, 40, b'\x02\x01' + wire + struct.pack('>i', 77))
                    activate = self.packet(role, 0x48a, 41, b'\x03\x01' + bytes(4))
                    self.assertEqual(result(session.handle_request(0x48a, configure), 0x48b), 0)
                    self.assertEqual(result(session.handle_request(0x48a, activate), 0x48b), 0)
                    cold = self.case.fresh()
                    self.case.login(cold)
                    self.case.select(cold, role)
                    state = cold.active[2].store.state
                    projection = project_role_fashion(state)['equipment']
                    for tid, fid, _, equipment_position in FASHIONS[template]:
                        self.assertEqual(projection[equipment_position], tid)
                        self.assertEqual(state.fashion_owned[fid], 0)
                    self.assertEqual(state.wallets, mall.store.state.wallets)

    def test_male_purchase_rejects_entire_cart_before_charge(self):
        for product, (price, currency, _) in PRODUCTS.items():
            with self.subTest(product=product):
                session, role = self.enter(0, product)
                mall = session.active[2]
                mall.persist()
                saved = mall.store.path.read_bytes()
                before = copy.deepcopy(mall.store.state)
                payload = purchase([(80, 1, 4800, 0), (product, 1, price, currency)], actor=role['actor_id'])
                reply = session.handle_request(0x3a6b, payload)
                self.assertEqual(result(reply, 0x3a6c), -68520)
                self.assertTrue(any(fixture.op(p) == SYSTEM_NOTICE and '仅限成女、少女玩家购买'.encode() in p for p in reply))
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_disk_failure_has_no_purchase_receipt_or_debit(self):
        session, role = self.enter(2, 2805)
        mall = session.active[2]
        mall.persist()
        saved = mall.store.path.read_bytes()
        before = copy.deepcopy(mall.store.state)
        payload = purchase([(2805, 1, 21800, 1)], actor=role['actor_id'])
        with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
            with self.assertRaises(OSError):
                session.handle_request(0x3a6b, payload)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(result(session.handle_request(0x3a6b, payload), 0x3a6c), 0)
