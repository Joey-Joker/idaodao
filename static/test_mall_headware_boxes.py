"""Original Lamp and Snow Princess blind boxes through the mall and wardrobe."""
import copy
import struct
import unittest
from unittest.mock import patch

from fashion_protocol import build_set_wire
from gift_nonrepeat_rules import remaining_choices
from gift_offline_rules import apply_offline_rules
from native_items import EquipmentItem
from native_purchase_store import Offer
from native_role_store import save_roles
from role_fashion_projection import project_role_fashion
from test_career_session_integration import CareerSessionTests as SessionFixture
from test_mall_voucher_exchange import request, result
from test_native_mall import request as checkout
from test_native_select_gifts import request as use_item
from test_nonrepeat_fashion_gift import code, NonrepeatFashionTests as GiftFixture


class HeadwearBoxesTests(unittest.TestCase):
    def test_all_original_purchase_rows_open_and_wear_every_reward(self):
        case = SessionFixture()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.wallets.update(points=150000, bound_points=100000)
        # Original product 9820 sells three boxes per role for a four-outcome pool.
        mall.store._deliver(state,Offer('fixture.extra-box',2220407,1,'points',0,1),1)
        mall.store._commit(state)
        mall._restore()
        flow = 100
        clock = 100.0
        session.gifts.clock = lambda: clock
        draws = []

        def randbelow(total):
            draws.append(total)
            return total-1

        session.gifts.randbelow = randbelow

        def use(template, batch):
            nonlocal flow, clock
            flow += 1
            clock += 1
            item = next(i for i in mall.store.state.items if i.template_id==template)
            raw = use_item(tick=flow, slot=item.position, actor=actor, batch=batch, indices=(), amounts=())
            return session.handle_request(0x3e80,raw),raw

        def wardrobe(body):
            nonlocal flow
            flow += 1
            return result(session.handle_request(0x48a,request(actor,0x48a,flow,body)),0x48b)

        cases = (
            (2491056, [(9870,4,35200,0),(9871,1,12800,1)], (5,), [100,97,77,49,21],
             dict(zip(range(8105701,8105706),range(2300,2305)))),
            (2491332, [(10694,3,8400,0),(10695,1,3600,1)], (1,)*4, [4,3,2,1],
             dict(zip(range(8108153,8108157),range(5678,5682)))),
            (2220407, [(9820,3,38400,0)], (1,)*4, [1000,700,430,80],
             dict(zip(range(8105242,8105246),(1215,1237,1301,1366)))),
            (2490967, [(9582,5,29000,0),(9583,1,5800,1)], (1,)*6, [100,92,72,52,32,12],
             dict(zip(range(8103763,8103769),range(5102,5108)))),
        )
        achievements = ((26679,26680,26681,26682,26683), (37327,37328,37329,37330),
                        (26623,26624,26625,26626), (26375,26376,26377,26378,26379,26380))
        charm_total = 0
        for (template, cart, uses, totals, rewards), claims, charm in zip(cases, achievements, (65,60,75,70)):
            wallet_before = dict(mall.store.state.wallets)
            flow += 1
            paid = checkout(cart, tick=flow, actor=actor)
            self.assertEqual(result(session.handle_request(0x3a6b,paid),0x3a6c),0)
            for currency, key in ((0,'points'),(1,'bound_points')):
                charged=sum(row[2] for row in cart if row[3]==currency)
                self.assertEqual(mall.store.state.wallets[key],wallet_before[key]-charged)
            draws.clear()
            for batch in uses:
                packets, raw = use(template,batch)
                self.assertEqual(code(packets),0)
                saved = mall.store.path.read_bytes()
                self.assertEqual(code(session.handle_request(0x3e80,raw)),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(draws,totals)
            self.assertFalse(any(i.template_id==template for i in mall.store.state.items))
            for tid,fid in rewards.items():
                item = next(i for i in mall.store.state.items if i.template_id==tid)
                self.assertIsInstance(item,EquipmentItem)
                self.assertEqual(item.flags,1)
                self.assertEqual(wardrobe(struct.pack('>BBHi',1,2,item.position,77)),0)
                self.assertEqual(mall.store.state.fashion_owned[fid],0)
                slot = session.fashion.definitions[fid]['allowed_set_slots'][0]
                set_slots = [0]*35
                set_slots[slot]=fid
                self.assertEqual(wardrobe(b'\x02\x01'+build_set_wire(set_slots)+bytes(4)),0)
                self.assertEqual(wardrobe(b'\x03\x01'+bytes(4)),0)
                self.assertEqual(project_role_fashion(mall.store.state)['equipment'][slot+16],tid)

            flow += 1
            raw = request(actor,0x1d77,flow,struct.pack(f'>i{len(claims)}I',len(claims),*claims))
            packets = session.handle_request(0x1d77,raw)
            response = next(p for p in packets if int.from_bytes(p[4:8],'big')==0x1d78)
            self.assertEqual(struct.unpack_from('>i',response,12)[0],len(claims))
            stamp = mall.store.state.wardrobe_achievements[claims[0]]
            self.assertEqual(list(struct.iter_unpack('>IiI',response[16:-12])),[(aid,0,stamp)for aid in claims])
            charm_total += charm
            sync = next(p for p in packets if int.from_bytes(p[4:8],'big')==0x11f6)
            self.assertEqual(struct.unpack_from('>QQ',sync,12),(charm,charm_total))

        cold = case.fresh()
        case.login(cold)
        case.select(cold,role)
        restored = cold.active[2].store.state
        self.assertEqual(restored.fashion_owned,mall.store.state.fashion_owned)
        self.assertEqual(restored.wardrobe_achievements,mall.store.state.wardrobe_achievements)
        self.assertEqual(project_role_fashion(restored)['equipment'],project_role_fashion(mall.store.state)['equipment'])

    def test_mixed_currency_orders_count_held_rewards_and_pending_boxes(self):
        case = GiftFixture()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.doCleanups)
        for box, leaf, lines in ((2491056,8105701,[(9870,4,35200,0),(9871,1,12800,1)]),
                                (2491332,8108153,[(10694,3,8400,0),(10695,1,3600,1)])):
            mall,_ = case.attach(box,1,name=f'limit-{box}')
            state = copy.deepcopy(mall.store.state)
            state.items.append(EquipmentItem(leaf,state.next_guid,0,mall.store.policies[leaf].durability,flags=1))
            state.next_guid += 1
            mall.store._commit(state)
            mall._restore()
            saved = mall.store.path.read_bytes()
            packets = mall.handle_request(0x3a6b,checkout(lines))
            self.assertLess(result(packets,0x3a6c),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)
            product,count,price,wallet = lines[0]
            unit = price//count
            self.assertEqual(result(mall.handle_request(0x3a6b,checkout([(product,count-1,unit*(count-1),wallet)],tick=20)),0x3a6c),0)
            saved = mall.store.path.read_bytes()
            self.assertLess(result(mall.handle_request(0x3a6b,checkout([lines[1]],tick=21)),0x3a6c),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_lamp_batch_over_remaining_and_disk_failure_keep_the_entire_batch(self):
        case = GiftFixture()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.doCleanups)
        mall,gifts = case.attach(2491056,6)
        mall.persist()
        item = next(i for i in mall.store.state.items if i.template_id==2491056)
        raw = lambda count,flow: use_item(actor=mall.actor,slot=item.position,batch=count,tick=flow,indices=(),amounts=())
        gifts.randbelow = lambda n: self.fail('an oversized batch must not draw')
        saved = mall.store.path.read_bytes()
        self.assertLess(code(gifts.handle_request(0x3e80,raw(6,1))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        gifts.randbelow = lambda n: 0
        with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
            io_failed = gifts.handle_request(0x3e80,raw(5,2))
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(code(gifts.handle_request(0x3e80,raw(5,2))),0)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id==2491056),1)
        saved = mall.store.path.read_bytes()
        case.now += 1
        self.assertLess(code(gifts.handle_request(0x3e80,raw(1,3))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_legacy_receipts_still_exclude_awards_no_longer_in_the_bag(self):
        case = GiftFixture()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.doCleanups)
        legacy = {'items':{},'unsupported':{}}
        apply_offline_rules(legacy)
        for box in (2220407,2490967):
            mall,gifts = case.attach(box,2,name=f'legacy-{box}')
            gifts.catalog = legacy
            gifts.randbelow = lambda n: 0
            item = next(i for i in mall.store.state.items if i.template_id==box)
            def open_box(flow):
                return use_item(actor=mall.actor,slot=item.position,tick=flow,indices=(),amounts=())
            self.assertEqual(legacy['items'][str(box)]['mode'],'offline_equal_choice')
            self.assertEqual(code(gifts.handle_request(0x3e80,open_box(1))),0)
            state = copy.deepcopy(mall.store.state)
            leaf = next(i for i in state.items if i.template_id!=box)
            state.items.remove(leaf)
            mall.store._commit(state)
            mall._restore()
            rule = case.gifts['items'][str(box)]
            self.assertNotIn(leaf.template_id,[c['grants'][0]['template_id']for c in remaining_choices(rule,mall.store)])
            gifts.catalog = case.gifts
            case.now += 1
            self.assertEqual(code(gifts.handle_request(0x3e80,open_box(2))),0)
            self.assertFalse(any(i.template_id==leaf.template_id for i in mall.store.state.items))
