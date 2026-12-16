import struct
import sys
import tempfile
import unittest
import copy
import threading
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static' / 'mall'))

import child_protocol
import child_care
import child_adventures
import partner_state
from native_children import NativeChildren
from native_partners import NativePartners
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore
from native_child_catalog import common as child_common
from test_child_protocol import child, full, decode


ACTOR = 0x100000010001


class Store:
    def __init__(self, state):
        self.state = state
        self.wall_clock = lambda: 1795130000
        self.mono_clock = lambda: 100


class Mall:
    def __init__(self, state):
        self.store = Store(state)


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, 9, actor, mid) + body


class NativeChildrenTests(unittest.TestCase):
    def setUp(self):
        self.state = SimpleNamespace(children=full(), fashion_owned={})
        self.state.children['care_updated'] = {str(row['rid']): child_care.daily_boundary(1795130000)
                                               for row in self.state.children['children']}
        self.events = []
        self.service = NativeChildren(Mall(self.state), {'actor_id': ACTOR},
                                      lambda *args, **kwargs: self.events.append((args, kwargs)))

    def test_full_request_returns_current_full_sync(self):
        packet, = self.service.handle_request(child_protocol.FULL_REQ,
                                              request(child_protocol.FULL_REQ, b'\0'))
        self.assertEqual(packet, child_protocol.build_full(self.state.children))
        _, status, consumed = decode(child_protocol.FULL_SYNC, packet[12:])
        self.assertEqual((status, consumed), (0, len(packet) - 12))

    def test_single_request_returns_matching_child_record(self):
        packet, = self.service.handle_request(child_protocol.SINGLE_REQ,
                                              request(child_protocol.SINGLE_REQ, struct.pack('>i', 2)))
        self.assertEqual(packet, child_protocol.build_single(0, child()))
        _, status, consumed = decode(child_protocol.SINGLE_SYNC, packet[12:])
        self.assertEqual((status, consumed), (0, len(packet) - 12))

    def test_unknown_child_index_and_foreign_actor_are_rejected(self):
        result = self.service.handle_request(child_protocol.SINGLE_REQ,
                                             request(child_protocol.SINGLE_REQ, struct.pack('>i', 1)))
        self.assertEqual(result, [])
        self.assertIn('unknown child index', self.events[-1][1]['reason'])
        result = self.service.handle_request(child_protocol.FULL_REQ,
                                             request(child_protocol.FULL_REQ, b'\0', ACTOR + 1))
        self.assertEqual(result, [])
        self.assertIn('师妹请求角色不符', self.events[-1][1]['reason'])

    def test_weekly_exclusive_quest_cannot_repeat_after_clock_rolls_back(self):
        pupil = child()
        pupil['growth'][0] = 2
        pupil['quest']['entries'] = []
        children = dict(exclusive_quests=[])
        first_week = 1795130000
        next_week = first_week + 7 * 86400

        child_adventures.accept_quests(pupil, [8], first_week, children)
        pupil['quest']['entries'][0][3] = 1
        child_adventures.accept_quests(pupil, [8], next_week, children)
        pupil['quest']['entries'][0][3] = 1
        before = copy.deepcopy(children['exclusive_quests']), copy.deepcopy(pupil['quest'])

        with self.assertRaisesRegex(PurchaseError, '本周已安排'):
            child_adventures.accept_quests(pupil, [8], first_week, children)

        self.assertEqual((children['exclusive_quests'], pupil['quest']), before)

    def test_shop_face_pill_only_changes_selected_child_and_replays_without_consuming(self):
        from unittest.mock import patch
        import native_inventory_store
        from native_role_store import save_roles
        from test_career_session_integration import CareerSessionTests, op
        from test_mall_voucher_exchange import request as role_request, result
        from test_native_gifts import error as gift_error, request as use_gift
        from test_native_mall import request as checkout
        from test_native_market import error as market_error, group

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        actor = role['actor_id']

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            return session

        session = enter()
        mall = session.active[2]
        store = mall.store
        state = copy.deepcopy(store.state)
        state.wallets.update(bound_points=2500, qingmei_tokens=0)
        state.children = copy.deepcopy(full())
        original = state.children['children'][0]
        sibling = dict(copy.deepcopy(original), rid=original['rid']+1, index=0, name='另一位师妹')
        state.children['children'].append(sibling)
        child_care.settle(state.children, int(store.wall_clock()))
        store._commit(state)
        mall._restore()
        base_model = bytes.fromhex(original['model'])

        def model(pupil):
            updated = bytearray(base_model)
            struct.pack_into('>f', updated, 36, pupil)
            return bytes(updated)

        def amount(item_id):
            return sum(item.count for item in store.state.items if item.template_id == item_id)

        def save(seq, model_body, *, index=2, cost=150400, owner=actor, error=0):
            body = struct.pack('>i', index) + model_body + struct.pack('>i', cost)
            _, status, consumed = decode(child_protocol.RESET_MODEL_REQ, body)
            self.assertEqual((status, consumed), (0, len(body)))
            packet = role_request(owner, child_protocol.RESET_MODEL_REQ, seq, body)
            replies = session.handle_request(child_protocol.RESET_MODEL_REQ, packet)
            if owner != actor:
                self.assertEqual(replies, [])
                return replies
            self.assertEqual(result(replies, child_protocol.RESET_MODEL_RSP, 16), error)
            response = next(p for p in replies if op(p) == child_protocol.RESET_MODEL_RSP)
            self.assertEqual(response[12:], struct.pack('>ii', index, error))
            _, status, consumed = decode(child_protocol.RESET_MODEL_RSP, response[12:])
            self.assertEqual((status, consumed), (0, 8))
            self.assertEqual(any(op(p) == child_protocol.MODEL_SYNC for p in replies), error == 0)
            return replies

        saved = store.path.read_bytes()
        save(1, model(0.25), error=-120008)
        self.assertEqual(store.path.read_bytes(), saved)
        bought = checkout([(5728,20,2000,1)], tick=2, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b,bought),0x3a6c),0)
        self.assertEqual((amount(2490736), store.state.wallets['bound_points']), (20,500))
        clock = [store.mono_clock()]
        store.mono_clock = session.gifts.clock = lambda: clock[0]
        for seq in range(3,23):
            clock[0] += 1
            slot = next(i.position for i in store.state.items if i.template_id == 2490736)
            packets = session.handle_request(0x3e80,use_gift(tick=seq,slot=slot,actor=actor))
            self.assertEqual(gift_error(packets),0)
        self.assertEqual((amount(2490736), store.state.wallets['qingmei_tokens']), (0,2000))
        self.assertTrue(session.handle_request(0x37de,group([6001],sequence=23,actor=actor)))
        exchange = role_request(actor,0x37de,24,struct.pack('>BQIiI',2,0,6001,8604,2))
        self.assertEqual(market_error(session.handle_request(0x37de,exchange)),0)
        pill = next(i for i in store.state.items if i.template_id == 150400)
        self.assertEqual((pill.count, pill.flags, store.state.wallets['qingmei_tokens']), (2,1,0))
        cash_after_checkout = store.state.wallets.copy()
        saved = store.path.read_bytes()
        first = model(0.25)
        save(25,first,index=1,error=-120008)
        save(26,first,owner=actor+1)
        save(27,first,cost=150300,error=-120008)
        save(28,struct.pack('>i',2)+first[4:],error=-120008)
        malformed = role_request(actor,child_protocol.RESET_MODEL_REQ,29,struct.pack('>i',2)+first[:-1])
        self.assertEqual(session.handle_request(child_protocol.RESET_MODEL_REQ,malformed),[])
        self.assertEqual(store.path.read_bytes(),saved)

        atomic = native_inventory_store.atomic_replace

        def fail_write(source, destination):
            if Path(destination) == store.path:
                raise OSError('simulated interrupted child save')
            return atomic(source,destination)

        with patch.object(native_inventory_store,'atomic_replace',side_effect=fail_write):
            save(30,first,error=-120008)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(amount(150400),2)

        def sync_model(replies, expected):
            packet = next(p for p in replies if op(p) == child_protocol.MODEL_SYNC)
            self.assertEqual(packet[12:], struct.pack('>i',2)+expected)
            _, status, consumed = decode(child_protocol.MODEL_SYNC,packet[12:])
            self.assertEqual((status,consumed),(0,len(packet)-12))

        sync_model(save(30,first),first)
        saved = store.path.read_bytes()
        sync_model(save(30,first),first)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(amount(150400),1)
        second = model(0.5)
        sync_model(save(31,second),second)
        saved = store.path.read_bytes()
        sync_model(save(30,first),second)
        save(32,first,error=-120008)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(amount(150400),0)

        cold = enter()
        reloaded = cold.active[2].store.state
        self.assertEqual(reloaded.children['children'],[dict(original,model=second.hex()),sibling])
        self.assertEqual(reloaded.wallets,cash_after_checkout)
        self.assertEqual(cold.role['model'],role['model'])
        query = role_request(actor,child_protocol.FULL_REQ,33,bytes(1))
        full_packet, = cold.handle_request(child_protocol.FULL_REQ,query)
        self.assertEqual(full_packet,child_protocol.build_full(reloaded.children))
        _, status, consumed = decode(child_protocol.FULL_SYNC,full_packet[12:])
        self.assertEqual((status,consumed),(0,len(full_packet)-12))

    def test_shop_trust_gifts_affect_only_the_selected_child_and_honor_toy_quota(self):
        from unittest.mock import patch
        import native_inventory_store
        from native_role_store import save_roles
        from test_career_session_integration import CareerSessionTests, op
        from test_mall_voucher_exchange import request as role_request, result
        from test_native_mall import request as checkout
        from test_native_market import group, error as market_error

        fixture = CareerSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        role = dict(fixture.session.roles.roles[0], career=5, level=150)
        save_roles(fixture.root/'offline_roles.json', [role])

        def login():
            session = fixture.fresh()
            fixture.login(session)
            fixture.select(session, role)
            return session

        session = login()
        actor = role['actor_id']
        mall = session.active[2]
        store = mall.store
        state = copy.deepcopy(store.state)
        state.wallets['bound_points'] = 3000
        state.wallets['qingmei_tokens'] = 100
        state.children = copy.deepcopy(full())
        selected = state.children['children'][0]
        selected['powers'][10] = [50, 400]
        sibling = copy.deepcopy(selected)
        sibling['rid'] += 1
        sibling['index'] = 0
        sibling['powers'][10] = [395, 400]
        state.children['children'].append(sibling)
        store._commit(state)
        mall._restore()

        paid = checkout([(6709,3,1500,1)], tick=99, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, paid), 0x3a6c), 0)
        self.assertEqual(store.state.wallets['bound_points'], 1500)
        slot = next(i.position for i in store.state.items if i.template_id == 1090114)
        remaining = lambda: sum(i.count for i in store.state.items if i.template_id == 1090114)
        powers = lambda s: {r['index']:r['powers'][10] for r in s.state.children['children']}
        self.assertEqual(remaining(), 3)

        def wire(index, flow, *, container=2, owner=actor, bag_slot=slot):
            return role_request(owner, child_protocol.RAISE_REQ, flow, struct.pack('>3i', index, container, bag_slot))

        def give(raw):
            return session.handle_request(child_protocol.RAISE_REQ, raw)

        first = wire(2, 100)
        saved = store.path.read_bytes()
        self.assertEqual(give(wire(2, 100, owner=actor+1)), [])
        self.assertEqual(give(first[:-1]), [])
        for raw in (wire(1, 100), wire(2, 100, container=4), wire(2, 100, bag_slot=-1)):
            self.assertEqual(result(give(raw), child_protocol.RAISE_RSP), -120008)
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture write failed')):
            self.assertEqual(result(give(first), child_protocol.RAISE_RSP), -120008)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(powers(store), {2:[50,400],0:[395,400]})

        answer = give(first)
        change = next(p for p in answer if op(p) == child_protocol.POWER_CHANGE)
        response = next(p for p in answer if op(p) == child_protocol.RAISE_RSP)
        sync = next(p for p in answer if op(p) == child_protocol.SINGLE_SYNC)
        self.assertEqual(struct.unpack('>iB3i', change[12:]), (2,1,10,50,70))
        self.assertEqual(struct.unpack('>5i', response[12:]), (0,2,2,slot,1090114))
        for mid, body in ((child_protocol.RAISE_REQ, first[28:]),
                          (child_protocol.POWER_CHANGE, change[12:]),
                          (child_protocol.RAISE_RSP, response[12:]),
                          (child_protocol.SINGLE_SYNC, sync[12:])):
            _, status, consumed = decode(mid, body)
            self.assertEqual((status, consumed), (0, len(body)))
            self.assertNotEqual(decode(mid, body[:-1])[1], 0)
        self.assertEqual(sync, child_protocol.build_single(0,store.state.children['children'][0]))
        self.assertEqual(powers(store), {2:[70,400],0:[395,400]})
        self.assertEqual(remaining(), 2)

        saved = store.path.read_bytes()
        replay = give(first)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual([p[12:] for p in replay if op(p)==child_protocol.POWER_CHANGE],
                         [struct.pack('>iB3i',2,1,10,70,70)])
        answer = give(wire(0, 101))
        self.assertEqual(result(answer, child_protocol.RAISE_RSP), 0)
        self.assertEqual(powers(store), {2:[70,400],0:[400,400]})
        self.assertEqual(remaining(), 1)

        saved = store.path.read_bytes()
        full_answer = give(wire(0, 102))
        self.assertEqual(result(full_answer, child_protocol.RAISE_RSP), -120008)
        self.assertIn('达到上限'.encode(), b''.join(full_answer))
        self.assertEqual(store.path.read_bytes(), saved)
        session = login()
        mall = session.active[2]
        cold = mall.store
        self.assertEqual(powers(cold), powers(store))
        self.assertEqual(cold.state.items, store.state.items)
        self.assertEqual(cold.state.wallets, store.state.wallets)

        tick = int(cold.wall_clock())
        state = copy.deepcopy(cold.state)
        state.children['children'][0]['limits'].append([tick,4,4])
        cold._commit(state)
        mall._restore()
        self.assertTrue(session.handle_request(0x37de,group([6001],sequence=103,actor=actor)))
        exchange = role_request(actor,0x37de,104,struct.pack('>BQIiI',2,0,6001,7111,2))
        self.assertEqual(market_error(session.handle_request(0x37de,exchange)),0)
        self.assertEqual(cold.state.wallets['qingmei_tokens'],0)
        toy = next(i for i in cold.state.items if i.template_id==1090113)
        self.assertEqual(toy.count,2)
        self.assertEqual(result(give(wire(2,105,bag_slot=toy.position)),child_protocol.RAISE_RSP),0)
        self.assertEqual(powers(cold),{2:[80,400],0:[400,400]})
        self.assertIn([tick,5,4],cold.state.children['children'][0]['limits'])
        saved = cold.path.read_bytes()
        exceeded = give(wire(2,106,bag_slot=toy.position))
        self.assertEqual(result(exceeded,child_protocol.RAISE_RSP),-120008)
        self.assertIn('已达5次'.encode(),b''.join(exceeded))
        self.assertEqual(cold.path.read_bytes(),saved)
        self.assertEqual(sum(i.count for i in cold.state.items if i.template_id==1090113),1)

    def test_shop_tour_invitation_honors_the_original_weekly_counter(self):
        from unittest.mock import patch
        import native_inventory_store
        from native_role_store import save_roles
        from test_career_session_integration import CareerSessionTests, op
        from test_mall_voucher_exchange import request as role_request, result
        from test_native_mall import request as checkout

        fixture = CareerSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        role = dict(fixture.session.roles.roles[0], career=5, level=150)
        save_roles(fixture.root/'offline_roles.json', [role])

        def login():
            session = fixture.fresh()
            fixture.login(session)
            fixture.select(session, role)
            return session

        session = login()
        actor = role['actor_id']
        mall = session.active[2]
        store = mall.store
        now = int(store.wall_clock())
        zone = timezone(timedelta(hours=8))
        local_now = datetime.fromtimestamp(now, zone)
        monday = local_now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=local_now.weekday())
        stamp = int(monday.timestamp())
        now = stamp + 7 * 86400 - 1
        store.wall_clock = lambda: now
        state = copy.deepcopy(store.state)
        state.wallets['bound_points'] = 3000
        state.children = copy.deepcopy(full())
        primary = state.children['children'][0]
        primary['limits'] = [[stamp,20,3]]
        other = copy.deepcopy(primary)
        other['rid'] += 1
        other['index'] = 0
        other['limits'] = []
        state.children['children'].append(other)
        child_care.settle(state.children, int(store.wall_clock()))
        store._commit(state)
        mall._restore()

        paid = checkout([(5731,3,900,1)], tick=105, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, paid),0x3a6c),0)
        self.assertEqual(store.state.wallets['bound_points'],2100)
        slot = next(i.position for i in store.state.items if i.template_id == 1090111)

        def gift_wire(index, flow):
            return role_request(actor,child_protocol.RAISE_REQ,flow,struct.pack('>3i',index,2,slot))

        def give(raw):
            return session.handle_request(child_protocol.RAISE_REQ,raw)

        def values(s,index):
            child = next(r for r in s.state.children['children'] if r['index'] == index)
            return child['tour'],child['limits']

        def remaining():
            return sum(i.count for i in store.state.items if i.template_id == 1090111)

        first = gift_wire(2,106)
        saved = store.path.read_bytes()
        with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture write failed')):
            self.assertEqual(result(give(first),child_protocol.RAISE_RSP),-120008)
        self.assertEqual(store.path.read_bytes(),saved)
        reply = give(first)
        self.assertEqual(result(reply,child_protocol.RAISE_RSP),0)
        change = next(p for p in reply if op(p)==child_protocol.POWER_CHANGE)
        self.assertEqual(change[12:],struct.pack('>iB2i',2,0,3,4))
        _,status,consumed = decode(child_protocol.POWER_CHANGE,change[12:])
        self.assertEqual((status,consumed),(0,13))
        self.assertNotEqual(decode(child_protocol.POWER_CHANGE,change[12:-1])[1],0)
        self.assertEqual(values(store,2),([4,1],[[stamp,21,3]]))
        self.assertEqual(values(store,0),([3,1],[]))
        self.assertEqual(remaining(),2)
        saved = store.path.read_bytes()
        self.assertEqual(result(give(first),child_protocol.RAISE_RSP),0)
        self.assertEqual(result(give(gift_wire(2,107)),child_protocol.RAISE_RSP),-120008)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(remaining(),2)

        now += 1
        self.assertEqual(result(give(gift_wire(2,108)),child_protocol.RAISE_RSP),0)
        self.assertEqual(values(store,2),([5,1],[[now,1,3]]))
        self.assertEqual(result(give(gift_wire(0,109)),child_protocol.RAISE_RSP),0)
        self.assertEqual(values(store,0),([4,1],[[now,1,3]]))
        self.assertEqual(remaining(),0)
        cold = login().active[2].store
        self.assertEqual(cold.state.children,store.state.children)
        self.assertEqual(cold.state.wallets,store.state.wallets)

    def test_suihan_purchase_exchange_and_all_ten_training_books(self):
        import achievement_protocol
        import time
        from achievement_progress import completed, Conditions
        from achievement_catalog import catalog
        from unittest.mock import patch
        import native_inventory_store
        from native_role_store import save_roles
        from test_career_session_integration import CareerSessionTests, op
        from test_campaign_coin_exchange import request as market_request
        from test_mall_voucher_exchange import request as role_request, result
        from test_native_mall import request as checkout
        from test_native_market import error as market_error

        fixture = CareerSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        role = dict(fixture.session.roles.roles[0], career=5, level=150)
        save_roles(fixture.root/'offline_roles.json', [role])
        now = int(time.time())
        zone = timezone(timedelta(hours=8))
        local_now = datetime.fromtimestamp(now, zone)
        monday = local_now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=local_now.weekday())
        now = int(monday.timestamp()) + 7 * 86400 - 1

        def login():
            session = fixture.fresh()
            fixture.login(session)
            fixture.select(session, role)
            session.active[2].store.wall_clock = lambda: now
            session.handle_request(0xd47, role_request(role['actor_id'], 0xd47, 99,
                struct.pack('>III', session.travel.location['map_id'], 0, 0)))
            return session

        session = login()
        mall = session.active[2]
        store = mall.store
        actor = role['actor_id']
        state = copy.deepcopy(store.state)
        state.children = copy.deepcopy(full())
        selected = state.children['children'][0]
        selected['limits'] = [[now, 28, 1], [now, 28, 2]]
        sibling = copy.deepcopy(selected)
        sibling.update(rid=selected['rid']+1, index=0, limits=[])
        state.children['children'].append(sibling)
        child_care.settle(state.children, int(store.wall_clock()))
        store._commit(state)
        mall._restore()

        def stock(tid):
            return sum(i.count for i in store.state.items if i.template_id == tid)

        def give(tid, seq):
            slot = next(i.position for i in store.state.items if i.template_id == tid)
            return role_request(actor, child_protocol.RAISE_REQ, seq, struct.pack('>3i', 2, 2, slot))

        def respond(raw):
            return session.handle_request(child_protocol.RAISE_REQ, raw)

        points = store.state.wallets['bound_points']
        paid = checkout([(5732, 14, 14000, 1)], tick=5732, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, paid), 0x3a6c), 0)
        self.assertEqual((stock(2490740), store.state.wallets['bound_points']), (14, points-14000))
        session.handle_request(0x37de, market_request(actor, 1, 6004))
        for offset in range(10):
            shelf = 8532+offset
            count = 3 if offset in (0, 5) else 1
            wire = market_request(actor, 2, 6004, shelf=shelf, count=count, sequence=shelf)
            self.assertEqual(market_error(session.handle_request(0x37de, wire)), 0)
            self.assertEqual(stock(1090101+offset), count)
        self.assertEqual(stock(2490740), 0)
        self.assertTrue(all(i.flags & 1 for i in store.state.items if 1090101 <= i.template_id <= 1090110))

        saved = store.path.read_bytes()
        ungraduated = respond(give(1090101, 100))
        self.assertEqual(result(ungraduated, child_protocol.RAISE_RSP), -120008)
        self.assertIn('待师妹出师后方可赠送'.encode(), b''.join(ungraduated))
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertNotIn('2719', store.state.achievements['counters'])
        state = copy.deepcopy(store.state)
        state.children['children'][0]['growth'][0] = 2
        store._commit(state)
        mall._restore()

        for offset, slot in enumerate((0, 2, 1, 3, 4, 0, 1, 2, 3, 4)):
            tid = 1090101+offset
            raw = give(tid, 101+offset)
            old = copy.deepcopy(store.state.children['children'][0])
            count = stock(tid)
            if offset == 0:
                saved = store.path.read_bytes()
                with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture write failed')):
                    self.assertEqual(result(respond(raw), child_protocol.RAISE_RSP), -120008)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertNotIn('2719', store.state.achievements['counters'])
            packets = respond(raw)
            self.assertEqual(result(packets, child_protocol.RAISE_RSP), 0)
            self.assertEqual(stock(tid), count-1)
            self.assertEqual(store.state.achievements['counters'].get('2719', 0), offset + 1)
            trained = store.state.children['children'][0]
            if offset < 5:
                old['prime'][slot] += 25
            else:
                old['powers'][slot][0] += 25
            old['limits'][offset//5][1] += 1
            self.assertEqual(trained, old)
            self.assertEqual(store.state.children['children'][1], sibling)
            synced = next(p for p in packets if op(p) == child_protocol.SINGLE_SYNC)
            self.assertEqual(synced, child_protocol.build_single(0, trained))
            for packet in (p for p in packets if op(p) in (child_protocol.SINGLE_SYNC,
                           child_protocol.RAISE_RSP, child_protocol.POWER_CHANGE)):
                _, status, consumed = decode(op(packet), packet[12:])
                self.assertEqual((status, consumed), (0, len(packet)-12))
            saved = store.path.read_bytes()
            self.assertEqual(result(respond(raw), child_protocol.RAISE_RSP), 0)
            self.assertEqual(store.path.read_bytes(), saved)

        # Career 5 base 3860, trend 3 adds 2, and level 4 adds 9.
        state = copy.deepcopy(store.state)
        selected = state.children['children'][0]
        selected['prime'][0] = 3865
        selected['powers'][0][0] = 995
        selected['limits'] = [[now, 997, 1], [now, 999, 2]]
        store._commit(state)
        mall._restore()
        self.assertEqual(result(respond(give(1090101, 111)), child_protocol.RAISE_RSP), 0)
        self.assertEqual(store.state.children['children'][0]['prime'][0], 3871)
        saved = store.path.read_bytes()
        full_answer = respond(give(1090101, 112))
        self.assertIn('力道已达到上限'.encode(), b''.join(full_answer))
        self.assertEqual(result(full_answer, child_protocol.RAISE_RSP), -120008)
        limited = respond(give(1090106, 113))
        self.assertEqual(result(limited, child_protocol.RAISE_RSP), -120008)
        self.assertIn('已达999次'.encode(), b''.join(limited))
        self.assertEqual(store.path.read_bytes(), saved)
        now += 1
        self.assertEqual(result(respond(give(1090106, 114)), child_protocol.RAISE_RSP), 0)
        self.assertEqual(store.state.children['children'][0]['powers'][0][0], 1000)
        self.assertEqual(store.state.children['children'][0]['limits'][1], [now, 1, 2])
        self.assertEqual((stock(1090101), stock(1090106)), (1, 1))
        self.assertEqual(store.state.achievements['counters']['2719'], 12)
        packets = session.achievements.sync(force=True)
        self.assertIn(achievement_protocol.build_requirement_value(2719, 12), packets)
        refreshed = {rid for p in packets if op(p) == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
        self.assertIn(2719, refreshed)
        self.assertFalse(Conditions(store.state, role).eligible(catalog()['definitions']['7330'], now))
        packets = session.handle_request(0x1d6d, role_request(actor, 0x1d6d, 115, struct.pack('>I', 7329)))
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        cold = login().active[2].store.state
        self.assertEqual((cold.children, cold.items, cold.wallets),
                         (store.state.children, store.state.items, store.state.wallets))
        self.assertEqual(cold.achievements['counters']['2719'], 12)
        self.assertIn(7329, completed(cold))

    def test_rename_checks_name_and_commits_bound_silver_and_item_atomically(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'child.mall.json'
            store = PurchaseStore(path, ACTOR,
                                  {10101077: ItemPolicy('normal', 9999, allowed_flags=(0, 1))},
                                  initial_items=[NormalItem(10101077, 1, 1, 0)],
                                  initial_wallets={'bound_silver': 1500})
            store.state.children = copy.deepcopy(full())
            store._commit(store.state)
            restores = []
            mall = SimpleNamespace(store=store, _restore=lambda: restores.append(True), snapshot_packets=lambda: [])
            service = NativeChildren(mall, {'actor_id': ACTOR},
                                     lambda *args, **kwargs: self.events.append((args, kwargs)))
            body = struct.pack('>i', 2) + child_protocol._text('新名字')
            packet, = service.handle_request(child_protocol.NAME_REQ, request(child_protocol.NAME_REQ, body))
            self.assertEqual(struct.unpack_from('>i', packet, 12)[0], 0)
            self.assertEqual(store.state.children['children'][0]['name'], '新名字')
            self.assertEqual(store.state.wallets['bound_silver'], 500)
            self.assertEqual(store.state.items, [])
            self.assertEqual(restores, [True])
            duplicate = service.handle_request(
                child_protocol.CHECK_NAME_REQ,
                request(child_protocol.CHECK_NAME_REQ, child_protocol._text('新名字')))
            self.assertEqual(struct.unpack_from('>i', duplicate[0], 12)[0], -120008)

    def test_owner_nickname_request_persists_nickname_without_changing_child_name(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'child.mall.json'
            policy = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            store = PurchaseStore(path, ACTOR,
                                  {int(child_common()['iAdoptItemId']): policy},
                                  wall_clock=lambda: 1794900000,
                                  mono_clock=lambda: 100)
            store.state.children = copy.deepcopy(full())
            store._commit(store.state)
            mall = SimpleNamespace(store=store, _restore=lambda: None, snapshot_packets=lambda: [])
            service = NativeChildren(mall, {'actor_id': ACTOR},
                                     lambda *args, **kwargs: self.events.append((args, kwargs)))
            body = struct.pack('>i', 2) + child_protocol._text('少侠')
            packet, = service.handle_request(
                child_protocol.NICKNAME_REQ,
                request(child_protocol.NICKNAME_REQ, body))
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), child_protocol.NICKNAME_RSP)
            self.assertEqual(struct.unpack_from('>ii', packet, 12), (0, 2))
            row = store.state.children['children'][0]
            self.assertEqual((row['name'], row['nickname']), ('小师妹', '少侠'))
            saved = path.read_bytes()
            failed, = service.handle_request(
                child_protocol.NICKNAME_REQ,
                request(child_protocol.NICKNAME_REQ,
                        struct.pack('>i', 2) + child_protocol._text('')))
            self.assertEqual(int.from_bytes(failed[4:8], 'big'), child_protocol.NICKNAME_RSP)
            self.assertEqual(struct.unpack_from('>i', failed, 12)[0], -120008)
            self.assertEqual(path.read_bytes(), saved)

    def test_owner_nickname_replay_does_not_restore_old_or_replace_child_value(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'child.mall.json'
            policy = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            policies = {int(child_common()['iAdoptItemId']): policy}
            store = PurchaseStore(path, ACTOR, policies)
            store.state.children = copy.deepcopy(full())
            store._commit(store.state)
            mall = SimpleNamespace(store=store, _restore=lambda: None, snapshot_packets=lambda: [])
            service = NativeChildren(mall, {'actor_id': ACTOR}, lambda *args, **kwargs: None)
            original = request(child_protocol.NICKNAME_REQ,
                               struct.pack('>i', 2) + child_protocol._text('旧称呼'))
            latest = request(child_protocol.NICKNAME_REQ,
                             struct.pack('>i', 2) + child_protocol._text('当前称呼'))

            service.handle_request(child_protocol.NICKNAME_REQ, original)
            service.handle_request(child_protocol.NICKNAME_REQ, latest)
            saved = path.read_bytes()
            replay, = service.handle_request(child_protocol.NICKNAME_REQ, original)
            self.assertEqual(struct.unpack_from('>i', replay, 12)[0], 0)
            self.assertEqual(replay[20:], child_protocol._text('当前称呼'))
            self.assertEqual(path.read_bytes(), saved)

            replacement = copy.deepcopy(store.state)
            row = replacement.children['children'][0]
            row['rid'] += 1
            row['nickname'] = '新师妹称呼'
            store._commit(replacement)
            saved = path.read_bytes()
            mall.store = PurchaseStore(path, ACTOR, policies)
            service = NativeChildren(mall, {'actor_id': ACTOR}, lambda *args, **kwargs: None)
            replay, = service.handle_request(child_protocol.NICKNAME_REQ, original)

            self.assertEqual(struct.unpack_from('>i', replay, 12)[0], -120008)
            self.assertEqual(replay[20:], child_protocol._text('新师妹称呼'))
            self.assertEqual(path.read_bytes(), saved)

    def test_rename_replay_does_not_revert_later_names_after_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'child.mall.json'
            policies = {10101077: ItemPolicy('normal', 9999, allowed_flags=(0, 1))}
            store = PurchaseStore(path, ACTOR, policies,
                                  initial_items=[NormalItem(10101077, 1, 4, 0, flags=1)],
                                  initial_wallets={'bound_silver': 5500})
            store.state.children = full()
            store._commit(store.state)
            original_name = request(child_protocol.NAME_REQ,
                struct.pack('>i', 2) + child_protocol._text('小师妹'))
            first_rename = request(child_protocol.NAME_REQ,
                struct.pack('>i', 2) + child_protocol._text('新名字'))
            second_rename = request(child_protocol.NAME_REQ,
                struct.pack('>i', 2) + child_protocol._text('后来名字'))
            mall = SimpleNamespace(store=store, _restore=lambda: None, snapshot_packets=lambda: [])
            service = NativeChildren(mall, {'actor_id': ACTOR}, lambda *a, **kw: None)
            result = service.handle_request(child_protocol.NAME_REQ, original_name)
            self.assertEqual(struct.unpack_from('>i', result[0], 12)[0], 0)
            service.handle_request(child_protocol.NAME_REQ, first_rename)
            service.handle_request(child_protocol.NAME_REQ, second_rename)
            self.assertEqual(store.state.children['children'][0]['name'], '后来名字')
            saved = path.read_bytes()

            for raw in (original_name, first_rename):
                replay, = service.handle_request(child_protocol.NAME_REQ, raw)
                self.assertEqual(struct.unpack_from('>i', replay, 12)[0], 0)
                self.assertEqual(replay[20:], child_protocol._text('后来名字'))
                self.assertEqual(path.read_bytes(), saved)

            mall.store = PurchaseStore(path, ACTOR, policies)
            service = NativeChildren(mall, {'actor_id': ACTOR}, lambda *a, **kw: None)
            for raw in (original_name, first_rename):
                replay, = service.handle_request(child_protocol.NAME_REQ, raw)
                self.assertEqual(struct.unpack_from('>i', replay, 12)[0], 0)
                self.assertEqual(replay[20:], child_protocol._text('后来名字'))
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(mall.store.state.wallets['bound_silver'], 3500)
            self.assertEqual(mall.store.state.items[0].count, 2)

    def test_rename_replay_is_rejected_for_a_replacement_child(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'child.mall.json'
            policies = {10101077: ItemPolicy('normal', 9999, allowed_flags=(0, 1))}
            store = PurchaseStore(path, ACTOR, policies,
                                  initial_items=[NormalItem(10101077, 2, 2, 0, flags=1)],
                                  initial_wallets={'bound_silver': 3500})
            store.state.children = full()
            store._commit(store.state)
            raw = request(child_protocol.NAME_REQ,
                          struct.pack('>i', 2) + child_protocol._text('原师妹名字'))
            mall = SimpleNamespace(store=store, _restore=lambda: None, snapshot_packets=lambda: [])
            service = NativeChildren(mall, {'actor_id': ACTOR}, lambda *a, **kw: None)
            service.handle_request(child_protocol.NAME_REQ, raw)

            replacement = copy.deepcopy(store.state)
            row = replacement.children['children'][0]
            row['rid'] += 1
            row['name'] = '新师妹'
            store._commit(replacement)
            saved = path.read_bytes()

            mall.store = PurchaseStore(path, ACTOR, policies)
            service = NativeChildren(mall, {'actor_id': ACTOR}, lambda *a, **kw: None)
            replay, = service.handle_request(child_protocol.NAME_REQ, raw)

            self.assertEqual(struct.unpack_from('>i', replay, 12)[0], -120008)
            self.assertEqual(replay[20:], child_protocol._text('新师妹'))
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(mall.store.state.wallets['bound_silver'], 2500)
            self.assertEqual(mall.store.state.items[0].count, 1)

    def test_rename_response_keeps_child_locked_until_current_value_is_read(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'child.mall.json'
            policies = {
                10101077: ItemPolicy('normal', 9999, allowed_flags=(0, 1)),
                int(child_common()['iAdoptItemId']): ItemPolicy('normal', 9999, allowed_flags=(0, 1)),
            }
            store = PurchaseStore(path, ACTOR, policies,
                                  initial_items=[NormalItem(10101077, 1, 1, 0, flags=1)],
                                  initial_wallets={'bound_silver': 1500})
            store.state.children = copy.deepcopy(full())
            store._commit(store.state)
            mall = SimpleNamespace(store=store, _restore=lambda: None, snapshot_packets=lambda: [])
            service = NativeChildren(mall, {'actor_id': ACTOR}, lambda *a, **kw: None)
            rename_committed = threading.Event()
            finish_rename = threading.Event()
            abandon_started = threading.Event()
            abandon_finished = threading.Event()
            original_rename = service._rename
            rename_packets = []
            abandon_packets = []
            errors = []

            def delayed_rename(index, name, inner):
                original_rename(index, name, inner)
                rename_committed.set()
                if not finish_rename.wait(5):
                    raise TimeoutError('rename response was not released')

            service._rename = delayed_rename

            def rename_request():
                try:
                    rename_packets.extend(service.handle_request(
                        child_protocol.NAME_REQ,
                        request(child_protocol.NAME_REQ,
                                struct.pack('>i', 2) + child_protocol._text('并发改名'))))
                except Exception as error:
                    errors.append(error)

            def abandon_request():
                abandon_started.set()
                try:
                    abandon_packets.extend(service.handle_request(
                        child_protocol.ABANDON_REQ,
                        request(child_protocol.ABANDON_REQ, struct.pack('>i', 2), actor=ACTOR)))
                except Exception as error:
                    errors.append(error)
                finally:
                    abandon_finished.set()

            rename_thread = threading.Thread(target=rename_request)
            abandon_thread = threading.Thread(target=abandon_request)
            rename_thread.start()
            try:
                self.assertTrue(rename_committed.wait(2))
                abandon_thread.start()
                self.assertTrue(abandon_started.wait(2))
                abandon_was_blocked = not abandon_finished.wait(0.1)
            finally:
                finish_rename.set()
                rename_thread.join(2)
                if abandon_thread.ident is not None:
                    abandon_thread.join(2)

            self.assertTrue(abandon_was_blocked)
            self.assertEqual(errors, [])
            name_reply = next(packet for packet in rename_packets
                              if int.from_bytes(packet[4:8], 'big') == child_protocol.NAME_RSP)
            self.assertEqual(struct.unpack_from('>i', name_reply, 12)[0], 0)
            self.assertEqual(name_reply[20:], child_protocol._text('并发改名'))
            self.assertTrue(abandon_packets)

    def test_failed_name_mutation_returns_current_value_after_concurrent_update(self):
        def concurrent_update(index, name, inner):
            self.state.children['children'][0]['name'] = '并发后的名字'
            raise PurchaseError('name conflict')

        self.service._rename = concurrent_update
        packet, = self.service.handle_request(
            child_protocol.NAME_REQ,
            request(child_protocol.NAME_REQ,
                    struct.pack('>i', 2) + child_protocol._text('新名字')))
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], -120008)
        self.assertEqual(packet[20:], child_protocol._text('并发后的名字'))

    def test_malformed_abandon_request_does_not_change_state(self):
        before = copy.deepcopy(self.state.children)
        mid = child_protocol.ABANDON_REQ
        self.assertEqual(self.service.handle_request(mid, request(mid, b'\0')), [])
        self.assertEqual(self.state.children, before)

    def test_child_and_partner_mutations_share_store_transaction_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'shared.mall.json'
            policies = {
                10101077: ItemPolicy('normal', 9999, allowed_flags=(0, 1)),
                3330221: ItemPolicy('normal', 9999, allowed_flags=(0, 1)),
            }
            store = PurchaseStore(
                path, ACTOR, policies,
                initial_items=[NormalItem(10101077, 1, 1, 0),
                               NormalItem(3330221, 2, 30, 1)],
                initial_wallets={'bound_silver': 1000},
            )
            store.state.children = copy.deepcopy(full())
            store.state.partners['owned'] = {
                str(partner_id): partner_state.new_partner()
                for partner_id in range(1, 8)
            }
            store._commit(store.state)
            mall = SimpleNamespace(store=store, _restore=lambda: None)
            child_service = NativeChildren(mall, {'actor_id': ACTOR}, lambda *a, **k: None)
            partner_service = NativePartners(
                mall, {'actor_id': ACTOR, 'level': 110}, lambda *a, **k: None)
            self.assertIs(child_service.lock, partner_service.lock)
            errors = []

            def rename():
                try:
                    child_service._rename(2, '并发改名', b'concurrent-rename')
                except Exception as error:  # the assertion below reports any unexpected race
                    errors.append(error)

            def formation():
                try:
                    partner_service.set_formation([1, 2, 3, 4, 5, 6, 7])
                except Exception as error:
                    errors.append(error)

            threads = [threading.Thread(target=rename), threading.Thread(target=formation)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(errors, [])
            self.assertEqual(store.state.children['children'][0]['name'], '并发改名')
            self.assertEqual(store.state.partners['battle_array'], [1, 2, 3, 4, 5, 6, 7])
            saved = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(saved['children']['children'][0]['name'], '并发改名')
            self.assertEqual(saved['partners']['battle_array'], [1, 2, 3, 4, 5, 6, 7])


if __name__ == '__main__':
    unittest.main()
