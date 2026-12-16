"""Original wardrobe renewal requests from the mall and treasure voucher routes."""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from fashion_protocol import RENEW, build_set_wire
from native_fashion_renew import VOUCHER, recipes
from native_purchase_store import Offer
from role_fashion_projection import project_role_fashion
from static import test_campaign_coin_exchange as exchange
from static import test_career_session_integration as roles
from static import test_huanyi_pity_gift as pity_wire
from static import test_native_market as market
from static import test_sisi_niuyin_gifts as fixture
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.test_native_fashion_advance import wardrobe_request


class FashionRenewVoucherTests(unittest.TestCase):
    setUp = fixture.SisiNiuyinTests.setUp
    enter = fixture.SisiNiuyinTests.enter
    buy = fixture.SisiNiuyinTests.buy

    def request(self, target, renew_id, seq):
        return wardrobe_request(self.actor, RENEW, struct.pack('>iii', target, renew_id, seq+9000), seq)

    def reply(self, raw):
        packets = self.session.handle_request(0x48a, raw)
        ack = next(p for p in packets if roles.op(p) == 0x48b and p[16] == RENEW)
        return struct.unpack_from('>iBiii', ack, 12), ack

    def test_star_renewal_learns_prerequisite_and_grants_book_once(self):
        from achievement_protocol import build_requirement_refresh
        from housing_furniture import warehouse_packet
        from literal_skill_books import unlocked
        from native_fashion_renew import MOON_BOOK, STAR_BOOK, STAR_RENEW
        from test_mall_voucher_exchange import request
        from static import test_native_gifts as gifts

        def use(tid, sequence):
            item, = [item for item in self.store.state.items if item.template_id == tid]
            raw = gifts.request(sequence, item.position, self.actor)
            packets = self.session.handle_request(0x3e80, raw)
            self.assertEqual(gifts.error([next(packet for packet in packets if roles.op(packet) == 0x3e81)]), 0)
            return packets

        order = self.request(0, STAR_RENEW, 8001)
        self.assertEqual(self.buy(8002, [(9812, 6, 60000, 2), (9818, 1, 32800, 0)]), 0)
        self.assertEqual(pity_wire.stock(self.store.state)[MOON_BOOK], 1)
        saved = self.store.path.read_bytes()
        self.assertLess(self.reply(order)[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        learned_moon = use(MOON_BOOK, 8004)
        self.assertIn(build_requirement_refresh([26978, 26990]), learned_moon)
        self.assertTrue({20201284, 20201285} <= set(unlocked(self.store.state.skill_books)))
        self.assertNotIn(20201281, unlocked(self.store.state.skill_books))
        self.assertEqual(pity_wire.stock(self.store.state)[VOUCHER], 6)

        saved = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('isolated star renewal write failure')):
            self.assertEqual(self.reply(order)[0], (-120008, RENEW, 0, 0, 17001))
        self.assertEqual(self.store.path.read_bytes(), saved)
        fields, ack = self.reply(order)
        self.assertEqual(fields, (0, RENEW, 0, 0, 17001))
        self.assertEqual(CPU(order[28:]).run(0x3af99c0), (0, 13))
        self.assertEqual(CPU(ack[12:]).run(0x3afa730), (0, 17))
        self.assertEqual(pity_wire.stock(self.store.state)[VOUCHER], 3)
        reward, = [item for item in self.store.state.items if item.template_id == STAR_BOOK]
        self.assertEqual((reward.count, reward.flags), (1, 1))
        saved = self.store.path.read_bytes()
        self.assertEqual(self.reply(order)[0], fields)
        self.assertLess(self.reply(self.request(0, STAR_RENEW, 8005))[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        learned_star = use(STAR_BOOK, 8006)
        self.assertIn(build_requirement_refresh([26979, 26989]), learned_star)
        self.enter()
        self.assertTrue({20201281, 20201282, 20201284, 20201285} <= set(unlocked(self.store.state.skill_books)))
        self.assertEqual(pity_wire.stock(self.store.state).get(STAR_BOOK, 0), 0)
        self.assertEqual(pity_wire.stock(self.store.state)[VOUCHER], 3)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.reply(order)[0], fields)
        self.assertLess(self.reply(self.request(0, STAR_RENEW, 8007))[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)

        claim = request(self.actor, 0x1d77, 8008, struct.pack('>iIII', 3, 7749, 7750, 26735))
        claimed = self.session.handle_request(0x1d77, claim)
        done = next(packet for packet in claimed if roles.op(packet) == 0x1d78)
        self.assertEqual([(aid, result) for aid, result, _ in struct.iter_unpack('>IiI', done[16:52])],
                         [(7749, 0), (7750, 0), (26735, 0)])
        charm = next(packet for packet in claimed if roles.op(packet) == 0x11f6)
        self.assertEqual(struct.unpack_from('>Q', charm, 12)[0], 20)
        saved = self.store.path.read_bytes()
        self.session.handle_request(0x1d77, claim)
        self.assertEqual(self.store.path.read_bytes(), saved)
        for sequence, (book, furniture) in enumerate(((182612, 3427), (182613, 3428)), 8009):
            self.assertEqual(pity_wire.stock(self.store.state)[book], 1)
            packets = use(book, sequence)
            self.assertIn(warehouse_packet({furniture: 0}, full=False), packets)

        state = deepcopy(self.store.state)
        before_silver = state.wallets.get('bound_silver', 0)
        state.wallets['bound_silver'] = before_silver + 1200
        for item, count in ((550013, 14), (550002, 2)):
            self.store._deliver(state, Offer('fixture.star_moon_craft_materials', item, count, 'points', 0, 1), 1)
        self.store._commit(state)
        self.session.active[2]._restore()
        craft = request(self.actor, 0x7279, 8011, struct.pack('>IIIIIB', 2, 3427, 3428, 1, 1, 0))
        produced = self.session.handle_request(0x7279, craft)
        self.assertIn(warehouse_packet({3427: 1, 3428: 1}, full=False), produced)
        self.assertEqual(self.store.state.wallets['bound_silver'], before_silver)
        self.assertFalse({550013, 550002} & set(pity_wire.stock(self.store.state)))
        self.enter()
        self.assertEqual(self.store.state.furniture, {3427: 1, 3428: 1})
        self.assertEqual(set(self.store.state.wardrobe_achievements), {7749, 7750, 26735})

    def test_real_checkout_and_all_thirty_one_original_wardrobe_renewals(self):
        score = self.store.state.wallets['score']
        self.assertEqual(self.buy(5000, [(9812, 30, 300000, 2)]), 0, self.case.events[-1:])
        self.assertEqual(self.store.state.wallets['score'], score-300000)

        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.renew-feathers', 1801119, 160, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        self.session.handle_request(0x37de, exchange.request(self.actor, 1, 4215))
        for seq, shelf in ((5002, 16348), (5003, 16349)):
            raw = exchange.request(self.actor, 2, 4215, shelf=shelf, count=5, sequence=seq)
            self.assertEqual(market.error(self.session.handle_request(0x37de, raw)), 0)
        self.assertEqual(pity_wire.stock(self.store.state)[VOUCHER], 35)

        original = recipes()
        first_id = 101202
        source, target, cost = original[first_id]
        original_request = self.request(target, first_id, 5004)
        saved = self.store.path.read_bytes()
        for raw in (original_request, self.request(target+1, first_id, 5005)):
            self.assertLess(self.reply(raw)[0][0], 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned[source] = 0
        self.store._commit(proposed)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated renew write failure')):
            self.assertEqual(self.reply(original_request)[0], (-120008, RENEW, target, 0, 14004))
        self.assertEqual(self.store.path.read_bytes(), saved)
        fields, ack = self.reply(original_request)
        self.assertEqual(fields, (0, RENEW, target, 0, 14004))
        request_decoder = CPU(original_request[28:])
        self.assertEqual(request_decoder.run(0x3af99c0), (0, 13))
        self.assertEqual((request_decoder.read(OUTPUT+1, 4), request_decoder.read(OUTPUT+5, 4)), (target, first_id))
        self.assertEqual(CPU(ack[12:]).run(0x3afa730), (0, 17))
        self.assertEqual(pity_wire.stock(self.store.state)[VOUCHER], 35-cost)
        self.enter()
        saved = self.store.path.read_bytes()
        self.assertEqual(self.reply(original_request)[0], fields)
        self.assertLess(self.reply(self.request(target, first_id, 5006))[0][0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)

        # Exercise each remaining original wardrobe prerequisite and cost on the test role.
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer('fixture.renew-vouchers', VOUCHER, 277, 'points', 0, 1), 1)
        for base, _, _ in original.values():
            proposed.fashion_owned[base] = 0
        self.store._commit(proposed)
        self.session.active[2]._restore()
        for seq, (renew_id, (base, variant, count)) in enumerate(original.items(), 5010):
            if renew_id == first_id:
                continue
            before = pity_wire.stock(self.store.state)[VOUCHER]
            self.assertEqual(self.reply(self.request(variant, renew_id, seq))[0], (0, RENEW, variant, 0, seq+9000))
            self.assertEqual(pity_wire.stock(self.store.state)[VOUCHER], before-count)
            self.assertEqual((self.store.state.fashion_owned[base], self.store.state.fashion_owned[variant]), (0, 0))
        self.assertEqual(pity_wire.stock(self.store.state)[VOUCHER], 0)
        self.assertEqual(set(self.store.state.fashion_renews), set(original))
        slots = [0]*35
        slots[self.session.fashion.definitions[target]['allowed_set_slots'][0]] = target
        outfit = wardrobe_request(self.actor, 2, b'\x01'+build_set_wire(slots)+bytes(4), 5100)
        ack = next(p for p in self.session.handle_request(0x48a, outfit) if roles.op(p)==0x48b)
        self.assertEqual(struct.unpack_from('>i', ack, 12), (0,))
        self.enter()
        self.assertIn(target, project_role_fashion(self.store.state)['fashion_ids'])
        self.assertTrue(all(self.store.state.fashion_owned[variant] == 0 for _, variant, _ in original.values()))
