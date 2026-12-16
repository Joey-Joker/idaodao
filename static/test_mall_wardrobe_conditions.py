"""Buy the reviewed outfits through the normal mall, use them and recheck ownership."""
import copy
import struct
import unittest
from collections import Counter

import static.movement.test_mount_speed as riding
import static.movement.test_timed_mount_fashion as mounted_wardrobe
import test_career_session_integration as session_fixture
import test_native_mall as mall_fixture
from fashion_protocol import build_set_wire
from native_fashion import Fashion
from native_mall_catalog import CatalogError
from native_role_store import save_roles
from role_fashion_projection import project_role_fashion
from test_mall_fashion_gender import result


def packet(actor, message, tick, body):
    return struct.pack('>IIQQI', 28 + len(body), message, tick, actor, message) + body


def wardrobe_command(fashion, action, tick, body):
    request = packet(fashion.mall.actor, 0x48a, tick, bytes([action]) + body)
    return result(fashion.handle_request(0x48a, request), 0x48b)


class WardrobePurchaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mall_fixture.MallTests.setUpClass()
        cls.catalog = mall_fixture.MallTests.catalog

    def attach(self):
        case = mall_fixture.MallTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        return case, case.attach(ordinary_history=False)

    def test_each_wardrobe_purchase_uses_completed_achievement_not_owned_fashions(self):
        from achievement_progress import completed
        for key, rule in self.catalog.wardrobe_rules.items():
            product = int(key)
            with self.subTest(product=product):
                case, mall = self.attach()
                role = dict(actor_id=mall.actor, career=5, level=130, model='00000000')
                fashion = Fashion(mall, role, lambda *a, **kw: None)
                price = self.catalog.products[product]['price']
                buy = mall_fixture.request([(product, 1, price, 2)])
                before = copy.deepcopy(mall.store.state)
                replies = mall.handle_request(0x3a6b, buy)
                self.assertEqual(result(replies, 0x3a6c), 0)
                self.assertEqual(mall.store.state.wallets, {**before.wallets, 'score': before.wallets['score'] - price})
                expected = Counter({i['template_id']: i['count'] for i in self.catalog.products[product]['items']})
                promotion = self.catalog.promotions.get(product)
                if promotion and promotion['bonus_item']:
                    expected[promotion['bonus_item']] += promotion['bonus_count']
                delivered = {i.template_id: i for i in mall.store.state.items if i.guid >= before.next_guid}
                self.assertEqual(Counter({k: getattr(i, 'count', 1) for k, i in delivered.items()}), expected)

                slots = [0] * 35
                appearance_items = {}
                for tick, (tid, item) in enumerate(delivered.items(), 41):
                    fids = fashion.catalog['by_item'].get(str(tid))
                    if not fids:
                        continue
                    fid, = fids
                    slot = fashion.definitions[fid]['allowed_set_slots'][0]
                    self.assertEqual(slots[slot], 0)
                    slots[slot] = fid
                    appearance_items[slot + 16] = tid
                    self.assertEqual(wardrobe_command(fashion, 1, tick, struct.pack('>BHi', 2, item.position, 77)), 0)
                    self.assertEqual(mall.store.state.fashion_owned[fid], 0)
                self.assertTrue(set(rule['fashion_ids']) <= set(mall.store.state.fashion_owned))
                self.assertEqual(wardrobe_command(fashion, 2, 80, b'\x01' + build_set_wire(slots) + bytes(4)), 0)
                self.assertEqual(wardrobe_command(fashion, 3, 81, b'\x01' + bytes(4)), 0)
                cold = case.attach(ordinary_history=False)
                projection = project_role_fashion(cold.store.state)['equipment']
                self.assertEqual({pos: projection[pos] for pos in appearance_items}, appearance_items)

                state = copy.deepcopy(cold.store.state)
                state.wallets['score'] += price
                cold.store._commit(state)
                saved = cold.store.path.read_bytes()
                state = copy.deepcopy(cold.store.state)
                self.assertNotIn(rule['achievement'], completed(state))
                self.assertEqual(result(cold.handle_request(0x3a6b, buy), 0x3a6c), 0)
                mixed = mall_fixture.request([(80, 1, 4800, 0), (product, 1, price, 2)], tick=20)
                replies = cold.handle_request(0x3a6b, mixed)
                self.assertEqual(result(replies, 0x3a6c), 0)
                self.assertEqual(cold.store.state.wallets['score'], state.wallets['score'] - price)
                self.assertEqual(cold.store.state.wallets['points'], state.wallets['points'] - 4800)
                self.assertNotEqual(cold.store.path.read_bytes(), saved)

    def test_is_achv_complete_uses_the_mapped_completion_record(self):
        for key, rule in self.catalog.wardrobe_rules.items():
            product = int(key)
            fields = dict(commodity_id=product, count=1, price=self.catalog.products[product]['price'], price_type=2)
            achievement = rule['achievement']
            with self.subTest(product=product):
                self.assertTrue(self.catalog.quote(fields, completed_achievements={}))
                with self.assertRaisesRegex(CatalogError, 'fashion_already_owned'):
                    self.catalog.quote(fields, completed_achievements={achievement: 1})
        product = self.catalog.products[1363]
        fields = dict(commodity_id=1363, count=1, price=product['price'], price_type=2)
        achievement = self.catalog.wardrobe_rules['1363']['achievement']
        self.assertTrue(self.catalog.quote(fields, completed_achievements={}))
        with self.assertRaisesRegex(CatalogError, 'fashion_already_owned'):
            self.catalog.quote(fields, completed_achievements={achievement: 1})

    def test_achievement_completion_not_wardrobe_projection_controls_purchase(self):
        product = self.catalog.products[1363]
        achievement = self.catalog.wardrobe_rules['1363']['achievement']
        fields = dict(commodity_id=1363, count=1, price=product['price'], price_type=2)
        self.assertTrue(self.catalog.quote(fields, completed_achievements={}))
        with self.assertRaisesRegex(CatalogError, 'actor_achievement_required'):
            self.catalog.quote(fields)
        with self.assertRaisesRegex(CatalogError, 'fashion_already_owned'):
            self.catalog.quote(fields, completed_achievements={achievement: 123})

    def test_completed_achievement_in_saved_role_blocks_purchase_without_debit(self):
        case, mall = self.attach()
        product = 1363
        achievement = self.catalog.wardrobe_rules[str(product)]['achievement']
        state = copy.deepcopy(mall.store.state)
        state.wardrobe_achievements[achievement] = 123
        mall.store._commit(state)
        saved = mall.store.path.read_bytes()
        wallets = copy.deepcopy(mall.store.state.wallets)
        row = self.catalog.products[product]
        replies = mall.handle_request(0x3a6b, mall_fixture.request(
            [(product, 1, row['price'], row['currency_id'])], tick=701))
        self.assertEqual(mall_fixture.MallTests.error(case, replies), -68520)
        self.assertEqual(case.events[-1][1]['reason'], 'fashion_already_owned')
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_three_supplied_action_books_are_learned_in_full_session(self):
        case = session_fixture.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=130)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.wallets['score'] = 2000000
        mall.store._commit(state)
        mall._restore()
        for tick, (product, tid, skill) in enumerate(((215, 20160014, 900184), (1404, 20160011, 900195),
                                                      (3467, 20162032, 20162028)), 10):
            buy = mall_fixture.request([(product, 1, self.catalog.products[product]['price'], 2)],
                                       tick=tick, actor=role['actor_id'])
            self.assertEqual(result(session.handle_request(0x3a6b, buy), 0x3a6c), 0)
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            use = packet(role['actor_id'], 0x3e80, tick + 20,
                         struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 77))
            reply = session.handle_request(0x3e80, use)
            self.assertEqual(result(reply, 0x3e81, 13), 0,
                             [e for e in case.events if e[0] and 'rejected' in e[0][0]][-1:])
            self.assertIn(tid, mall.store.state.skill_books['literal']['items'])
            self.assertIn(skill, session.profile['skills'])
            self.assertFalse(any(i.template_id == tid for i in mall.store.state.items))
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertTrue({900184, 900195, 20162028} <= set(cold.profile['skills']))


class WardrobeMountPurchaseTests(unittest.TestCase):
    setUpClass = classmethod(riding.MountSpeedTests.setUpClass.__func__)
    start = riding.MountSpeedTests.start
    speed_packets = riding.MountSpeedTests.speed_packets
    mount = riding.MountSpeedTests.mount
    wardrobe = mounted_wardrobe.TimedMountFashionTests.wardrobe

    def test_two_purchased_mounts_and_bonus_saddle_publish_original_speed(self):
        from native_career_speed_owner import KEY
        for product, expected in ((2182, 890), (4152, 960)):
            with self.subTest(product=product):
                fixture, engine, _ = self.start(5, 1108001, movement=True)
                fashion = self.wardrobe(fixture)
                mall = fashion.mall
                state = copy.deepcopy(mall.store.state)
                state.wallets.update(points=1000000, bound_points=1000000, score=1000000)
                mall.store._commit(state)
                mall._restore()
                raw = mall_fixture.request([(product, 1, 800000, 2)], actor=mall.actor)
                self.assertEqual(result(mall.handle_request(0x3a6b, raw), 0x3a6c), 0,
                                 [e for e in fixture.events if e[0] == 'mall_purchase'][-1:])
                self.assertEqual(mall.store.state.wallets['score'], 200000)
                slots = [0] * 35
                templates = (4013020,) if product == 2182 else (4017347, 4017350)
                for tick, tid in enumerate(templates, 60):
                    item = next(i for i in mall.store.state.items if i.template_id == tid)
                    fid, = fashion.catalog['by_item'][str(tid)]
                    slots[fashion.definitions[fid]['allowed_set_slots'][0]] = fid
                    self.assertEqual(wardrobe_command(fashion, 1, tick, struct.pack('>BHi', 2, item.position, 77)), 0)
                self.assertEqual(wardrobe_command(fashion, 2, 80, b'\x01' + build_set_wire(slots) + bytes(4)), 0)
                self.assertEqual(wardrobe_command(fashion, 3, 81, b'\x01' + bytes(4)), 0)
                self.assertTrue(self.speed_packets(self.mount(fixture, engine)))
                self.assertEqual(engine.state['status'][KEY]['mount']['speed'], expected)
