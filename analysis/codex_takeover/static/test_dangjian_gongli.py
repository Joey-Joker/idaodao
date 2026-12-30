"""Native power achievement, voucher checkout and fragment consumption."""

from copy import deepcopy
import json
import struct
import unittest
from unittest.mock import patch

import native_inventory_store
from native_purchase_store import VERSION
from native_ratings import apply_ratings
from native_role_store import save_roles
from test_career_session_integration import op
import test_career_session_integration as session_fixture
from test_mall_voucher_exchange import request, result
from test_native_mall import request as checkout
import test_native_market as market_fixture


class DangjianGongliTests(unittest.TestCase):
    def setUp(self):
        self.fixture = session_fixture.CareerSessionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.role = dict(self.fixture.session.roles.roles[0], career=5, level=200)
        save_roles(self.fixture.root/'offline_roles.json', [self.role])
        self.session = self.login()
        self.actor = self.role['actor_id']
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.flow = 430

    def login(self):
        session = self.fixture.fresh()
        self.fixture.login(session)
        self.fixture.select(session,self.role)
        return session

    def send(self, mid, body, *, session=None):
        self.flow += 1
        return (session or self.session).handle_request(mid, request(self.actor, mid, self.flow, body))

    def ready(self, session):
        return self.send(0xd47, struct.pack('>III', session.travel.location['map_id'], 0, 0), session=session)

    def publish_rating(self, rating):
        profile = apply_ratings(self.session.profile, dict(self.session.profile['_ratings'], gongli=rating))
        return self.session.sync_shenbing_profile(profile)

    def claim(self, achievement):
        return self.send(0x1d6d, struct.pack('>I',achievement))

    def buy(self, shop, shelf, count=1):
        return self.send(0x37de, struct.pack('>BQIiI', 2, 0, shop, shelf, count))

    def open(self, shop):
        return self.send(0x37de, struct.pack('>BQI', 1, 0, shop))

    def item(self, template):
        return next(i for i in self.store.state.items if i.template_id==template)

    def use(self, template, count=1):
        return self.send(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, self.item(template).position, 0, 0, count, 0, 0, 77))

    def test_all_three_milestones_unlock_original_vouchers_and_dunwu_use(self):
        state = deepcopy(self.store.state)
        state.wallets['bound_points'] = 4000000
        state.cultivation['xinfa'] = dict(bag={'0':dict(id=401, exp=0, level=10, cycle=1, primary=[0]*8)},
                                         pages={'0':{'0':0}}, page=0, page_names=['心法一'])
        self.store._commit(state)
        self.mall._restore()
        self.publish_rating(99999)
        self.ready(self.session)
        self.open(4038)
        self.assertEqual(result(self.session.handle_request(
            0x3a6b, checkout([(1400, 910, 910*3800, 1)], tick=390, actor=self.actor)), 0x3a6c), 0)
        self.assertEqual(self.store.state.wallets['bound_points'], 542000)
        instant = self.store.mono_clock()
        self.store.mono_clock = self.session.gifts.clock = lambda: instant
        for count in [99]*9+[19]:
            instant += 1
            self.assertEqual(result(self.use(2490097, count), 0x3e81, 13), 0)
        self.assertEqual(self.store.state.wallets['dangjian'], 91000)

        for aid, rid, required, shelf, count in (
            (7740, 6150, 100000, 11153, 40), (7741, 6151, 110000, 11154, 40), (7742, 6152, 120000, 11155, 20)
        ):
            with self.subTest(achievement=aid):
                self.publish_rating(required-1)
                saved = self.store.path.read_bytes()
                self.assertLess(result(self.claim(aid), 0x1d6e, 16), 0)
                self.assertLess(market_fixture.error(self.buy(4038, shelf)), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
                refreshed = self.publish_rating(required)
                packet = next(p for p in refreshed if op(p)==0x1d79)
                self.assertEqual(struct.unpack_from('>iI', packet, 12), (1,rid))
                self.assertLess(market_fixture.error(self.buy(4038, shelf)), 0)
                with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture disk full')):
                    self.assertLess(result(self.claim(aid), 0x1d6e, 16), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
                packets = self.claim(aid)
                self.assertEqual(result(packets, 0x1d6e, 16), 0)
                self.assertNotIn(0x11f6, [op(p) for p in packets])
                self.assertIn(aid, self.store.state.gongli_achievements)
                bought = self.buy(4038, shelf, count)
                self.assertEqual(market_fixture.error(bought), 0)
                self.assertEqual({r['shelf_id']:r['bought'] for r in self.session.market.limit_rows()}[shelf], count)
                saved = self.store.path.read_bytes()
                self.assertEqual(result(self.claim(aid), 0x1d6e, 16), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)

        self.publish_rating(0)
        self.assertEqual(self.store.state.wallets['dangjian'], 1000)
        self.assertEqual((self.item(1801609).count,self.item(1801609).flags), (100,1))
        saved = self.store.path.read_bytes()
        self.assertLess(market_fixture.error(self.buy(4038, 11153)), 0)
        self.assertLess(market_fixture.error(self.buy(4038, 11154)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.open(4287)
        offer = self.session.market.offers[16371]
        self.assertEqual((offer.currency,offer.unit_price,offer.template_id), ('item.1801609',100,450014001))
        self.assertEqual(market_fixture.error(self.buy(4287, 16371)), 0)
        self.assertFalse(any(i.template_id==1801609 for i in self.store.state.items))
        self.assertEqual(result(self.use(offer.template_id), 0x3e81, 13), 0)
        material, = [i for i in self.store.state.items if i.subtype==13]
        self.assertEqual((material.flags,material.count), (1,1))
        self.assertEqual(result(self.send(0x4360,struct.pack('>i',material.position)), 0x4361, 20), 0)
        imported, = self.store.state.xinfa_fragments
        cold = self.login()
        initial = self.ready(cold)
        achievement = next(p for p in initial if op(p)==0x1d6b)
        self.assertEqual(struct.unpack_from('>III',achievement,12), (0,0,3))
        self.assertEqual(dict(struct.iter_unpack('>II',achievement[24:-8])), self.store.state.gongli_achievements)
        loaded = cold.active[2].store.state
        self.assertEqual(loaded.xinfa_fragments,[imported])
        self.assertEqual(loaded.wallets['dangjian'],1000)
        self.assertEqual(loaded.gongli_achievements,self.store.state.gongli_achievements)

    def test_v58_reloads_and_mixed_completion_preserves_charm_atomically(self):
        state = deepcopy(self.store.state)
        state.fashion_owned = {1758:0,1511:0}
        state.wallets['dangjian'] = 900
        self.store._commit(state)
        old = json.loads(self.store.path.read_bytes())
        old['version'] = 58
        old['social'].pop('donation',None)
        self.store.path.write_text(json.dumps(old),encoding='utf-8')
        self.session = self.login()
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.assertEqual(self.store.state.gongli_achievements,{})
        self.publish_rating(100000)
        initial = self.ready(self.session)
        self.assertIn(struct.pack('>iI',1,6150), [p[12:] for p in initial if op(p)==0x1d79])
        complete = self.send(0x1d77, struct.pack('>i4I',4,23520,7740,7740,7741))
        rows = list(struct.iter_unpack('>IiI',complete[0][16:-12]))
        self.assertEqual([(aid,error) for aid,error,_ in rows],
                         [(23520,0),(7740,0),(7740,0),(7741,-120008)])
        self.assertEqual(struct.unpack_from('>QQ',complete[1],12),(125,125))
        self.assertEqual(self.store.state.gongli_achievements,{7740:rows[1][2]})
        self.assertEqual(json.loads(self.store.path.read_bytes())['version'],VERSION)
        self.open(4038)
        self.publish_rating(0)
        purchase_body = struct.pack('>BQIiI',2,0,4038,11153,1)
        wire = request(self.actor,0x37de,900,purchase_body)
        self.assertEqual(market_fixture.error(self.session.handle_request(0x37de,wire)),0)
        before = self.store.path.read_bytes()
        self.assertEqual(market_fixture.error(self.session.handle_request(0x37de,wire)),0)
        self.assertEqual(self.store.path.read_bytes(),before)
