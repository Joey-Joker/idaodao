"""The mall supply gift, saved pity, and both original reward expenditures."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import time
import unittest
from unittest.mock import patch

from gift_pity_rules import QUERY, SHENBING_SUPPLY, draw
from gift_weighted_rules import draw_weighted
from native_items import NormalItem
from native_purchase_store import Offer
from native_role_store import save_roles
from native_shenbing import Shenbing
from native_shenbing_catalog import ShenbingCatalog
from static import test_career_session_integration as roles
from static import test_huanyi_pity_gift as pity_wire
from static import test_native_gifts as gifts
from static import test_native_mall as mall_requests
from static import test_native_market as market
from static import test_native_select_gifts as select_wire
from static import test_native_shenbing as shenbing_wire
from static import test_shenbing_treasure_gifts as treasure
from static.mall.emulate_empty_actor import CPU, OUTPUT


class ShenbingSupplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        treasure.TreasureGiftTests.setUpClass()
        cls.rules = treasure.TreasureGiftTests.rules['items']
        cls.original = treasure.TreasureGiftTests.original

    def test_real_purchase_batch_pity_relogin_and_both_exchange_routes(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        actor = role['actor_id']
        now = [0.]
        wall = [time.time()]

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            now[0] = max(now[0], store.mono_clock()) + 1
            session.gifts.clock = store.mono_clock = lambda: now[0]
            store.wall_clock = lambda: wall[0]
            return session, store

        session, store = enter()
        initial = pity_wire.stock(store.state)
        points = store.state.wallets['points']
        for week, count in enumerate((30,30,30,30,1)):
            order = mall_requests.request([(7796,count,980*count,0)],tick=780+week,actor=actor)
            result = next(p for p in session.handle_request(0x3a6b,order) if roles.op(p)==0x3a6c)
            self.assertEqual(struct.unpack_from('>i',result,12)[0],0)
            if week==0:
                saved = store.path.read_bytes()
                extra = mall_requests.request([(7796,1,980,0)],tick=790,actor=actor)
                result = next(p for p in session.handle_request(0x3a6b,extra) if roles.op(p)==0x3a6c)
                self.assertLess(struct.unpack_from('>i',result,12)[0],0)
                self.assertEqual(store.path.read_bytes(),saved)
            wall[0] += 7*86400
        self.assertEqual((points-store.state.wallets['points'], pity_wire.stock(store.state)[SHENBING_SUPPLY]),
                         (118580, 121))
        source = next(i for i in store.state.items if i.template_id == SHENBING_SUPPLY)
        previous = json.loads(store.path.read_bytes())
        previous['gift_pity'] = {'10178': [42, 3]}
        store.path.write_text(json.dumps(previous), encoding='utf8')
        session, store = enter()
        session.gifts.randbelow = lambda size: 1000
        for seq, count in ((801, 99), (802, 20)):
            now[0] += 1
            raw = gifts.request(seq, source.position, actor, batch=count)
            self.assertEqual(gifts.error(session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(store.state.gift_pity['10597'], [119, 0])
        self.assertEqual(pity_wire.stock(store.state)-initial, {SHENBING_SUPPLY:2,1082001:11900,2491081:357,1082011:2975})
        session, store = enter()
        query = pity_wire.query(actor, 1)
        wire = pity_wire.progress(session.handle_request(QUERY, query))
        cpu = CPU(wire)
        self.assertEqual(cpu.run(0x3c579d0), (0, len(wire)))
        self.assertEqual(tuple(cpu.read(OUTPUT+idx,2) for idx in (14,16,18)), (10597,119,0))
        draws = []
        def ordinary_ticket(size):
            draws.append(size)
            return 1000
        session.gifts.randbelow = ordinary_ticket
        final = gifts.request(803, source.position, actor, batch=2)
        self.assertEqual(gifts.error(session.handle_request(0x3e80, final)), 0)
        self.assertEqual(draws,[10000])
        self.assertEqual(store.state.gift_pity, {'10178':[42,3], '10597':[1,1]})
        self.assertEqual(pity_wire.stock(store.state)-initial, {1082001:12100,2491081:363,1082011:3000,2491082:1})
        self.assertTrue(all(i.flags & 1 for i in store.state.items if i.template_id in (1082001,2491081,1082011,2491082)))
        saved = store.path.read_bytes()
        self.assertEqual(gifts.error(session.handle_request(0x3e80, final)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(draws,[10000])

        soul = next(i for i in store.state.items if i.template_id == 1082011)
        balance = store.state.wallets['shenbing_soul']
        result = session.handle_request(0x3e80, gifts.request(804, soul.position, actor, batch=3000))
        self.assertEqual(gifts.error(result), 0)
        self.assertTrue(any(roles.op(p)==0x6cd for p in result))
        self.assertEqual(store.state.wallets['shenbing_soul'], balance+3000)
        self.assertEqual(pity_wire.stock(store.state)[1082011], 0)

        voucher = json.loads((Path(__file__).resolve().parents[1]/
                              'static/market/purple_shenbing_voucher_20261119.json').read_bytes())
        response = session.handle_request(0x37de, market.group([4310,4134], sequence=805, actor=actor))
        self.assertEqual([roles.op(p) for p in response], [0x37dd])
        self.assertEqual(len(voucher['shop']['shelf_ids']),15)
        direct_open = bytearray(market.req(1,0,4310,sequence=790))
        struct.pack_into('>Q',direct_open,16,actor)
        opened = session.handle_request(0x37de,bytes(direct_open))
        self.assertEqual([roles.op(p) for p in opened],[0x37dd])
        for seq, shelf in enumerate(voucher['shelves'].values(),806):
            before = pity_wire.stock(store.state)
            request = bytearray(market.req(2,0,4310,shelf['shelf_id'],1,sequence=seq))
            struct.pack_into('>Q', request, 16, actor)
            result = session.handle_request(0x37de,bytes(request))
            self.assertEqual(market.error(result),0,case.events[-5:])
            after = pity_wire.stock(store.state)
            self.assertEqual(before[2491081]-after[2491081], shelf['costs'][0]['cost_param1'])
            self.assertEqual(after[shelf['item_id']]-before[shelf['item_id']], shelf['quantity_per_unit'])
        request = bytearray(market.req(2,0,4134,6451,1,sequence=900))
        struct.pack_into('>Q', request, 16, actor)
        self.assertEqual(market.error(session.handle_request(0x37de, bytes(request))), 0)
        self.assertEqual(store.state.wallets['shenbing_soul'], balance+3000-125)
        self.assertEqual(pity_wire.stock(store.state)[1080601],initial[1080601]+1)
        saved = store.path.read_bytes()
        self.assertEqual(market.error(session.handle_request(0x37de, bytes(request))), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        session, reopened = enter()
        self.assertEqual(reopened.state.wallets, store.state.wallets)
        self.assertEqual(reopened.state.gift_pity, store.state.gift_pity)
        self.assertEqual(pity_wire.stock(reopened.state),pity_wire.stock(store.state))
        order = mall_requests.request([(7796,18,18*980,0)],tick=901,actor=actor)
        result = next(p for p in session.handle_request(0x3a6b,order) if roles.op(p)==0x3a6c)
        self.assertEqual(struct.unpack_from('>i',result,12)[0],0)
        source = next(i for i in reopened.state.items if i.template_id==SHENBING_SUPPLY)
        session.gifts.randbelow = lambda size: 0
        now[0] += 1
        self.assertEqual(gifts.error(session.handle_request(0x3e80,gifts.request(902,source.position,actor,batch=18))),0)
        self.assertEqual(pity_wire.stock(reopened.state)[2220439],18)
        choice_box = next(i for i in reopened.state.items if i.template_id==2220439)
        choices = self.rules['2220439']['choices']
        self.assertEqual(len(choices),18)
        for choice in choices:
            item, = choice['grants']
            tid = item['template_id']
            qty = pity_wire.stock(reopened.state)[tid]
            now[0] += 1
            request = select_wire.request(tick=910+choice['index'],slot=choice_box.position,actor=actor,
                                          indices=(choice['index'],))
            self.assertEqual(gifts.error(session.handle_request(0x3e80,request)),0)
            self.assertEqual(pity_wire.stock(reopened.state)[tid],qty+1)
        self.assertEqual(pity_wire.stock(reopened.state)[2220439],0)

    def test_original_weight_intervals_and_every_followup_material(self):
        case = treasure.TreasureGiftTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        gold = 2491082
        support = self.rules[str(SHENBING_SUPPLY)]
        start = 0
        for choice in support['weighted_draws'][0]['choices']:
            drop = case.drops[choice['drop_id']]
            original = self.original['rewards'][str(drop['reward_id'])]
            for ticket in (start,start+drop['prob']-1):
                rewards,events,currency = draw(support,1,{},lambda _:ticket)
                self.assertEqual(events[0]['drop_id'],drop['id'])
                self.assertEqual([(g['template_id'],g['count']*n) for g,n in rewards],
                                 [(1082001,100),(2491081,3),*zip(original['item_ids'],original['item_counts'])])
                self.assertEqual(currency,[])
            start += drop['prob']
        self.assertEqual(start,10000)
        cases = [(20201062,[(1082203,33),(1082202,33),(1082201,33)]),
                 (20201063,[(1082103,33),(1082102,33),(1082101,33)])]
        gold_pool = case.controls[1067]
        cases.append((gold,[(self.original['rewards'][str(case.drops[drop]['reward_id'])]['item_ids'][0],
                             case.drops[drop]['prob']) for drop in gold_pool['drop_ids']]))
        catalog = ShenbingCatalog()
        for tid, choices in cases:
            start = 0
            for first_reward, weight in choices:
                rule = self.rules[str(tid)]
                for ticket in (start,start+weight-1):
                    granted,_ = draw_weighted(rule,1,{},lambda _:ticket)
                    self.assertEqual([g['template_id'] for g,n in granted],[first_reward])
                mall, handler = case.attach(name=f'{tid}-{start}',level=200,initial=[NormalItem(tid,5,1,7,flags=1)])
                handler.randbelow = lambda _:start
                self.assertEqual(case.open_box(mall,handler,tid),0)
                material = first_reward
                if tid==gold:
                    wrapper = self.rules[str(first_reward)]
                    material = wrapper['grants'][0]['template_id']
                    self.assertEqual(case.open_box(mall,handler,first_reward,tick=3),0)
                    self.assertEqual(pity_wire.stock(mall.store.state)[first_reward],0)
                received, = mall.store.state.items
                self.assertEqual((received.template_id,received.count,received.flags),(material,1,1))
                chapter, = [cid for (cid,level), row in catalog.child_levels.items()
                            if level==1 and material in row['dwCostItemIdArray']]
                parent = catalog.parents[chapter]
                state = deepcopy(mall.store.state)
                state.shenbing['rows'][parent] = dict(level=0,zhuhun=0,zhiliao={})
                quote = catalog.quote(mall.role,state.shenbing,dict(action='levelup_zhiliao',value=chapter),case.wall)
                for needed in quote['materials']:
                    template = needed['template_id']
                    extra = needed['count']-int(template==material)
                    if extra:
                        mall.store._deliver(state,Offer(f'fixture.shenbing.{template}',template,extra,'points',0,1),1)
                state.wallets.update(shenbing_soul=100000,bound_silver=10**9)
                mall.store._commit(state)
                mall._restore()
                consumer = Shenbing(mall,mall.role,'test',lambda *args,**kw:None,
                                    catalog=catalog,wall_clock=lambda:case.wall)
                upgrade = shenbing_wire.req(0x76c7,chapter,tick=4,actor=mall.actor)
                ack = next(p for p in consumer.handle_request(0x76c7,upgrade) if roles.op(p)==0x76c8)
                self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
                self.assertEqual(mall.store.state.shenbing['rows'][parent]['zhiliao'][chapter]['level'],1)
                self.assertFalse(mall.store.state.items)
                start += weight
            self.assertEqual(start,10000 if tid==gold else 99)

    def test_pity_is_unchanged_after_full_bag_and_failed_write(self):
        case = treasure.TreasureGiftTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        source = NormalItem(SHENBING_SUPPLY,5,2,7,flags=1)
        fill = [NormalItem(2002018,100+i,9999,i) for i in range(32) if i!=7]
        mall, handler = case.attach(initial=[source,*fill])
        snapshot = deepcopy(mall.store.state)
        snapshot.gift_pity['10597'] = [119,0]
        mall.store._commit(snapshot)
        mall._restore()
        handler.randbelow = lambda _:self.fail('guaranteed opening drew random reward')
        before = mall.store.path.read_bytes()
        self.assertLess(case.open_box(mall,handler,SHENBING_SUPPLY),0)
        self.assertEqual(mall.store.path.read_bytes(),before)
        snapshot = deepcopy(mall.store.state)
        snapshot.items = [source]
        mall.store._commit(snapshot)
        mall._restore()
        before = mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            self.assertEqual(case.open_box(mall,handler,SHENBING_SUPPLY,tick=3), -120008)
        self.assertEqual(mall.store.path.read_bytes(),before)
        self.assertEqual(mall.store.state.gift_pity['10597'],[119,0])
        self.assertEqual(case.open_box(mall,handler,SHENBING_SUPPLY,tick=3),0)
        self.assertEqual(mall.store.state.gift_pity['10597'],[0,1])
        self.assertEqual(pity_wire.stock(mall.store.state),{SHENBING_SUPPLY:1,1082001:100,2491081:3,2491082:1})
