"""Growth actions through the original wardrobe and gift transactions on temporary saves."""
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

from fashion_advance_catalog import resources
from fashion_protocol import build_set_wire
from native_fashion import Fashion
from native_items import NormalItem
from native_purchase_store import Offer
from native_role_store import save_roles
from role_fashion_projection import project_role_fashion
from static import test_campaign_coin_exchange as exchange
from static import test_career_session_integration as roles
from static import test_native_gifts as gifts
from static import test_native_market as market
from static.mall.emulate_empty_actor import CPU, OUTPUT


def wardrobe_request(actor, action, body, tick):
    message = struct.pack('>B', action) + body
    return struct.pack('>IIIIQI', len(message) + 28, 0x48a, 0, tick, actor, 0x48a) + message


def advance_request(actor, fid, *, tick, action=9, callback=851):
    return wardrobe_request(actor, action, struct.pack('>ii', fid, callback), tick)


def result(packets, action):
    packet = next(p for p in packets if roles.op(p) == 0x48b and p[16] == action)
    return struct.unpack_from('>iBiiiii' if action == 9 else '>iBiii', packet, 12)


def stock(store, tid):
    return sum(item.count if isinstance(item, NormalItem) else 1
               for item in store.state.items if item.template_id == tid)


def seed(mall, tid, count, bound=1):
    state = deepcopy(mall.store.state)
    mall.store._deliver(state, Offer(f'fixture.{tid}', tid, count, 'points', 0, bound), 1)
    mall.store._commit(state)
    mall._restore()


def collect(handle, actor, item, tick):
    packet = wardrobe_request(actor, 1, struct.pack('>BHi', 2, item.position, 77), tick)
    ack = next(p for p in handle(0x48a, packet) if roles.op(p) == 0x48b and p[16] == 1)
    return struct.unpack_from('>iBiiBi', ack, 12)


class FashionAdvanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        gifts.GiftTests.setUpClass()
        roles.CareerSessionTests.setUpClass()

    def test_huanyi_thresholds_open_original_gifts_collect_expire_and_finish_after_relogin(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        actor = role['actor_id']
        now = [1795053600]

        def enter():
            client = case.fresh()
            case.login(client)
            case.select(client, role)
            mall = client.active[2]
            mall.store.wall_clock = lambda: now[0]
            return client, mall

        client, mall = enter()
        store = mall.store
        seed(mall, 180933, 3)
        client.handle_request(0x37de, exchange.request(actor, 1, 4321))
        order = exchange.request(actor, 2, 4321, shelf=17265, sequence=1)
        self.assertEqual(market.error(client.handle_request(0x37de, order)), 0)
        self.assertEqual((stock(store, 180933), stock(store, 180936)), (2, 1))
        seed(mall, 180936, 50)
        wallet = dict(store.state.wallets)
        fid = 5020
        request = advance_request(actor, fid, tick=10, action=10)
        decoder = CPU(request[28:])
        self.assertEqual(decoder.run(0x3af99c0), (0, 9))
        self.assertEqual(decoder.read(OUTPUT+1, 4), fid)
        self.assertEqual(result(client.handle_request(0x48a, request), 10), (0, 10, fid, 0, 851))

        for growth in range(1, 51):
            with self.subTest(growth=growth):
                request = advance_request(actor, fid, tick=100+growth)
                if growth == 10:
                    saved = store.path.read_bytes()
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated disk fault')):
                        failed = client.handle_request(0x48a, request)
                    self.assertEqual([roles.op(p) for p in failed], [0x48b])
                    self.assertEqual(result(failed, 9), (-120008, 9, fid, 0, 0, growth-1, 851))
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual((stock(store, 180936), stock(store, 1002108)), (42, 0))
                packets = client.handle_request(0x48a, request)
                packet = next(p for p in packets if roles.op(p) == 0x48b and p[16] == 9)
                decoder = CPU(packet[12:])
                self.assertEqual(decoder.run(0x3afa730), (0, 25))
                self.assertEqual(result(packets, 9), (0, 9, fid, 0, 1, growth, 851))
                self.assertEqual(stock(store, 180936), 51-growth)
                if growth in (10, 25):
                    wrapper, template, days, expected_score = ((1002108, 8105977, 7, 10000) if growth == 10
                                                                else (1002109, 8105978, 14, 25000))
                    item = next(i for i in store.state.items if i.template_id == wrapper)
                    self.assertEqual((item.count, item.flags & 1), (1, 1))
                    packets = client.handle_request(0x3e80, gifts.request(300+growth, item.position, actor))
                    self.assertEqual(gifts.error(packets), 0)
                    self.assertEqual(stock(store, wrapper), 0)
                    item = next(i for i in store.state.items if i.template_id == template)
                    self.assertEqual((item.expire_time, item.expire_duration, item.flags & 1), (0, 86400*days, 1))
                    score_packet = next(p for p in packets if roles.op(p) == 0x6cd)
                    self.assertEqual(struct.unpack_from('>Q', score_packet, 44)[0], wallet['score']+expected_score)
                    deadline = now[0]+days*86400
                    self.assertEqual(collect(client.handle_request, actor, item, 400+growth),
                                     (0, 1, fid, deadline, 0, 77))
                    self.assertEqual(store.state.fashion_owned[fid], deadline)
                    if growth == 10:
                        client, mall = enter()
                        store = mall.store
                        self.assertEqual(store.state.fashion_owned[fid], deadline)
                        saved = store.path.read_bytes()
                        repeated = client.handle_request(0x48a, request)
                        self.assertEqual(result(repeated, 9), (0, 9, fid, 0, 0, 10, 851))
                        self.assertEqual(store.path.read_bytes(), saved)
                        now[0] = deadline + 1
                elif growth == 50:
                    self.assertTrue(any(roles.op(p) == 0x48c for p in packets))
                    self.assertEqual(store.state.fashion_owned[fid], 0)
                    self.assertEqual(stock(store, 4017465), 0)
        client, mall = enter()
        store = mall.store
        query = advance_request(actor, fid, tick=201, action=10)
        ack, = client.handle_request(0x48a, query)
        decoder = CPU(ack[12:])
        self.assertEqual(decoder.run(0x3afa730), (0, 17))
        self.assertEqual(result([ack], 10), (0, 10, fid, 50, 851))
        self.assertEqual(len(store.state.fashion_advance[fid]), 50)
        self.assertEqual(store.state.fashion_owned, {fid: 0})
        self.assertEqual(store.state.wallets, wallet | {'score':wallet['score']+25000})
        self.assertEqual((stock(store, 180936), stock(store, 180933)), (1, 2))
        saved = store.path.read_bytes()
        late = client.handle_request(0x48a, advance_request(actor, fid, tick=501))
        self.assertLess(result(late, 9)[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        ids = [0]*35
        ids[13] = fid
        outfit = wardrobe_request(actor, 2, b'\x01'+build_set_wire(ids)+struct.pack('>i', 82), 502)
        client.handle_request(0x48a, outfit)
        self.assertEqual(project_role_fashion(store.state, now=now[0])['equipment'][29], 4017465)

    def test_each_original_weapon_grants_both_bound_timed_rewards_and_permanent_wardrobe(self):
        recipes, aliases, _, _ = resources()
        weapons = [(fid, recipe) for fid, recipe in recipes.items() if recipe['material'] == 180933]
        self.assertEqual(len(weapons), 28)
        for fid, recipe in weapons:
            with self.subTest(fashion_id=fid):
                case = gifts.GiftTests()
                case.setUp()
                self.addCleanup(case.tearDown)
                mall = case.mall
                store = mall.store
                role = dict(gifts.ROLE, level=150)
                fashion = Fashion(mall, role, lambda *a, **kw: None)
                definition = fashion.definitions[fid]
                role['career'] = definition['martial_art_demand'][0]
                role['model'] = (definition['sex_demand'][0]-1).to_bytes(4, 'big').hex()
                seed(mall, 180933, 13)
                wallet = dict(store.state.wallets)
                for growth in range(1, 13):
                    request = advance_request(mall.actor, fid, tick=growth)
                    replies = fashion.handle_request(0x48a, request)
                    self.assertEqual(result(replies, 9), (0, 9, fid, 0, 1, growth, 851))
                    self.assertEqual(stock(store, 180933), 13-growth)
                    if reward := recipe['gifts'].get(growth):
                        item = next(i for i in store.state.items if i.template_id == reward)
                        self.assertEqual((item.expire_duration, item.flags & 1),
                                         (604800 if growth == 4 else 1209600, 1))
                        self.assertEqual(aliases[str(reward)]['fashion_id'], fid)
                self.assertEqual(store.state.wallets, wallet)
                self.assertEqual(case.attach().store.state.fashion_owned, {fid: 0})

    def test_weapon_eligibility_materials_full_bag_stale_session_and_previous_save(self):
        case = gifts.GiftTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        mall = case.mall
        store = mall.store
        role = dict(gifts.ROLE, level=150, model='00000000')
        fid = 4572
        Fashion(mall, role, lambda *a, **kw: None)
        previous = json.loads(store.path.read_bytes())
        previous['version'] = 130
        store.path.write_text(json.dumps(previous), encoding='utf8')
        mall = case.attach()
        store = mall.store
        fashion = Fashion(mall, role, lambda *a, **kw: None)
        self.assertEqual(store.state.fashion_advance, {})
        raw = advance_request(mall.actor, fid, tick=1)
        before = store.path.read_bytes()
        self.assertLess(result(fashion.handle_request(0x48a, raw), 9)[0], 0)
        role['career'] = 1
        self.assertLess(result(fashion.handle_request(0x48a, raw), 9)[0], 0)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(fashion.handle_request(0x48a, advance_request(mall.actor+1, fid, tick=1)), [])
        seed(mall, 180933, 8, bound=0)
        seed(mall, 180933, 1)
        stale = Fashion(case.attach(), role, lambda *a, **kw: None)
        self.assertEqual(result(fashion.handle_request(0x48a, raw), 9)[5], 1)
        self.assertEqual([(i.count, i.flags & 1) for i in store.state.items if i.template_id == 180933], [(8, 0)])
        before = store.path.read_bytes()
        self.assertLess(result(stale.handle_request(0x48a, advance_request(mall.actor, fid, tick=2)), 9)[0], 0)
        self.assertEqual(store.path.read_bytes(), before)
        for tick in (2, 3):
            self.assertEqual(result(fashion.handle_request(0x48a, advance_request(mall.actor, fid, tick=tick)), 9)[0], 0)
        state = deepcopy(store.state)
        taken = {i.position for i in state.items}
        for position in range(state.bag_slots):
            if position not in taken:
                guid = store.allocate_guid(state, store.inventory_guids(state))
                state.items.append(NormalItem(2002018, guid, 1, position))
        store._commit(state)
        mall._restore()
        before = store.path.read_bytes()
        raw = advance_request(mall.actor, fid, tick=4)
        self.assertLess(result(fashion.handle_request(0x48a, raw), 9)[0], 0)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual((len(store.state.fashion_advance[fid]), stock(store, 180933)), (3, 6))
        state = deepcopy(store.state)
        state.items.pop()
        store._commit(state)
        mall._restore()
        self.assertEqual(result(fashion.handle_request(0x48a, raw), 9), (0, 9, fid, 0, 1, 4, 851))
        self.assertEqual((stock(store, 180933), stock(store, 8103701)), (5, 1))
