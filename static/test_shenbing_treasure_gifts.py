"""神兵珍藏商城购买、原掉落行和角色存档事务。"""
from collections import Counter
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy
import json
import struct
import tempfile
import unittest

from gift_catalog import load_catalog
from mall_period_policy import LOCAL_TIME
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from test_native_mall import ACTOR, request as checkout
from test_native_select_gifts import error, request as use_item
import test_native_market as market_fixture

BOXES = {11603: (2491817, 490, 120, 1165, 15), 11604: (2491818, 790, 100, 1166, 25)}
SUIXIN = (2491815, 790, 120, 1164, 5)
ROOT = Path(__file__).resolve().parents[1]


def total(items):
    result = Counter()
    for item in items:
        result[item.template_id] += item.count
    return result


class TreasureGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_catalog()
        cls.catalog = MallCatalog()
        cls.original = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        cls.controls = {r['id']: r for r in cls.original['controls']}
        cls.drops = {r['id']: r for r in cls.original['drops']}

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = 100.0
        self.wall = datetime(2026, 11, 23, 12, tzinfo=LOCAL_TIME).timestamp()
        self.events = []

    def attach(self, *, name='role', level=140, initial=()):
        role = dict(actor_id=ACTOR, career=5, level=level, model='00000001')
        owner = NS(actor=ACTOR, save_path=self.root/(name+'.json'),
                   bag=NS(items={(2,i.position):i for i in initial},
                          effect_handler=NS(powers={0:(280,280),1:(500,500)},ready_at={},clock=lambda:self.now)),
                   transfers=NS(stack_limits={}))
        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda:self.wall, **kwargs)
        emit = lambda kind, **details: self.events.append((kind,details))
        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = Mall(owner, 'test', emit, catalog=self.catalog, role=role)
        return mall, Gifts(mall, role, 'test', emit, catalog=self.rules, clock=lambda:self.now)

    def buy(self, mall, product, count, *, tick=1, price=None):
        cost = BOXES[product][1] if price is None else price
        reply = mall.handle_request(0x3a6b, checkout([(product,count,cost*count,0)], tick=tick))
        ack = next(p for p in reply if int.from_bytes(p[4:8],'big') == 0x3a6c)
        return struct.unpack_from('>i',ack,12)[0]

    def packet(self, mall, tid, batch=1, tick=2, *, select=None):
        item = next(i for i in mall.store.state.items if i.template_id==tid)
        indices, amounts = ((), ()) if select is None else ((select,), (batch,))
        return use_item(tick=tick,slot=item.position,actor=ACTOR,batch=batch,indices=indices,amounts=amounts)

    def open_box(self, mall, gifts, tid, batch=1, tick=2):
        self.now += 1
        return error(gifts.handle_request(0x3e80, self.packet(mall,tid,batch,tick)))

    def test_both_products_buy_open_across_refresh_relogin_retry_and_exchange_vouchers(self):
        mall, gifts = self.attach()
        funds = mall.store.state.wallets['points']
        tick = 100
        for product, (tid, price, cap, control, size) in BOXES.items():
            tick += 1
            self.assertEqual(self.buy(mall,product,size+2,tick=tick),0)
            funds -= (size+2)*price
            new_item = next(i for i in mall.store.state.items if i.template_id==tid)
            self.assertEqual((new_item.count,new_item.flags),(size+2,1))
            self.assertEqual(mall.store.state.wallets['points'],funds)
            draw_ids = self.controls[control]['drop_ids']
            before = total(mall.store.state.items)
            weights = []
            def first(weight):
                weights.append(weight)
                return 0
            gifts.randbelow = first
            tick += 1
            self.assertEqual(self.open_box(mall,gifts,tid,size-1,tick=tick),0)
            self.assertEqual(mall.store.state.treasure_gift_draws[str(control)],(1<<(size-1))-1)
            self.assertEqual(weights, [sum(self.drops[d]['prob'] for d in draw_ids[i:])for i in range(size-1)])
            old_state = copy.deepcopy(mall.store.state.treasure_gift_draws)
            mall, gifts = self.attach()
            self.assertEqual(mall.store.state.treasure_gift_draws,old_state)
            tick += 1
            packet = self.packet(mall,tid,3,tick)
            self.now += 1
            gifts.randbelow = first
            self.assertEqual(error(gifts.handle_request(0x3e80,packet)),0)
            actual = next(e['weighted_draws'] for kind,e in reversed(self.events)if kind=='gift_opened')
            self.assertEqual([r['drop_id']for r in actual], [draw_ids[-1],*draw_ids[:2]])
            self.assertEqual(mall.store.state.treasure_gift_draws[str(control)],3)
            expected = Counter({1801578:size+2})
            for slot in draw_ids+draw_ids[:2]:
                reward = self.original['rewards'][str(self.drops[slot]['reward_id'])]
                expected.update(dict(zip(reward['item_ids'],reward['item_counts'])))
            self.assertEqual(total(mall.store.state.items)-before,expected)
            self.assertEqual(total(mall.store.state.items)[tid],0)
            self.assertTrue(all(item.flags==1 for item in mall.store.state.items))
            if control==1166:self.assertEqual(mall.store.state.treasure_gift_draws['1165'],3)
            saved = mall.store.path.read_bytes()
            mall,gifts = self.attach()
            gifts.randbelow = lambda n:self.fail('已保存的开启请求再次抽取')
            self.assertEqual(error(gifts.handle_request(0x3e80,packet)),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)

        from native_market import Market
        market = Market(mall,'test',lambda *args, **kw:None)
        self.assertTrue(market.handle_request(0x37de,market_fixture.group([4278],sequence=299,actor=ACTOR)))
        before = total(mall.store.state.items)
        query = market_fixture.req(2,0,4278,16230,1,sequence=300)
        self.assertEqual(market_fixture.error(market.handle_request(0x37de,query)),0)
        after = total(mall.store.state.items)
        self.assertEqual((before[1801578]-after[1801578],after[16339]),(5,1))
        self.assertEqual(mall.store.state.treasure_gift_draws,{'1165':3,'1166':3})
        for offset,tid in enumerate((18041330,18041314,18041311)):
            self.now += 1
            before = total(mall.store.state.items)
            choice = self.rules['items'][str(tid)]['choices'][0]['grants'][0]
            packet = self.packet(mall,tid,tick=400+offset,select=0)
            self.assertEqual(error(gifts.handle_request(0x3e80,packet)),0)
            after = total(mall.store.state.items)
            self.assertEqual(after[tid],before[tid]-1)
            self.assertEqual(after[choice['template_id']]-before[choice['template_id']],choice['count'])

    def test_cart_prices_level_weekly_limit_and_week_boundary(self):
        for product,(tid,price,cap,_,_) in BOXES.items():
            with self.subTest(product=product):
                mall,gifts = self.attach(name=str(product),level=139)
                self.assertLess(self.buy(mall,product,1),0)
                self.assertFalse(mall.store.path.exists())
                mall.role['level'] = 140
                self.assertLess(self.buy(mall,product,1,price=1),0)
                self.assertEqual(self.buy(mall,product,cap,tick=2),0)
                self.assertEqual(total(mall.store.state.items)[tid],cap)
                saved = mall.store.path.read_bytes()
                self.assertLess(self.buy(mall,product,1,tick=3),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                self.wall += 7*86400
                self.assertEqual(self.buy(mall,product,1,tick=4),0)
                self.assertEqual(total(mall.store.state.items)[tid],cap+1)
                gifts.role['level'] = 139
                self.assertLess(self.open_box(mall,gifts,tid,tick=5),0)

    def test_all_original_positions_at_both_weight_boundaries(self):
        for tid,_,_,control,size in (*BOXES.values(), SUIXIN):
            rule = self.rules['items'][str(tid)]
            self.assertEqual(rule['mode'],'native_weighted_refreshing')
            draw, = rule['weighted_draws']
            self.assertEqual((draw['control_id'],draw['total_weight'],len(draw['choices'])),(control,10000,size))
            start = 0
            for index, drop_id in enumerate(self.controls[control]['drop_ids']):
                drop = self.drops[drop_id]
                reward = self.original['rewards'][str(drop['reward_id'])]
                for ticket in (start,start+drop['prob']-1):
                    with self.subTest(tid=tid,drop=drop_id,ticket=ticket):
                        source = NormalItem(tid,5,1,7,flags=1)
                        mall,gifts = self.attach(name=f'{control}-{ticket}',initial=[source])
                        gifts.randbelow = lambda _:ticket
                        self.assertEqual(self.open_box(mall,gifts,tid),0)
                        expected = Counter({1801578:1})
                        expected.update(dict(zip(reward['item_ids'],reward['item_counts'])))
                        self.assertEqual(total(mall.store.state.items),expected)
                        self.assertEqual(mall.store.state.treasure_gift_draws,{str(control):1<<index})
                start += drop['prob']

    def test_delisted_suixin_box_old_stock_refresh_and_atomic_commit(self):
        tid, price, _, control, _ = SUIXIN
        source = NormalItem(tid, 5, 7, 7, flags=1)
        mall, gifts = self.attach(level=139, initial=[source])
        mall.persist()
        saved = mall.store.path.read_bytes()
        self.assertLess(self.buy(mall, 11591, 1, price=price), 0)
        self.assertLess(self.open_box(mall, gifts, tid, tick=2), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        mall.role['level'] = gifts.role['level'] = 140
        self.assertLess(self.buy(mall, 11591, 1, tick=3, price=price), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        gifts.randbelow = lambda _: 0
        self.assertEqual(self.open_box(mall, gifts, tid, batch=4, tick=4), 0)
        self.assertEqual(mall.store.state.treasure_gift_draws, {str(control): 15})
        self.assertEqual(total(mall.store.state.items), {tid: 3, 1082001: 120, 1082002: 2, 1801578: 7})
        mall, gifts = self.attach()
        self.assertEqual(mall.store.state.treasure_gift_draws, {str(control): 15})
        packet = self.packet(mall, tid, batch=3, tick=5)
        saved = mall.store.path.read_bytes()
        gifts.randbelow = lambda _: 0
        self.now += 1
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated Suixin write failure')):
            io_failed = gifts.handle_request(0x3e80, packet)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state.treasure_gift_draws, {str(control): 15})
        weights = []

        def choose_first(weight):
            weights.append(weight)
            return 0

        gifts.randbelow = choose_first
        self.assertEqual(error(gifts.handle_request(0x3e80, packet)), 0)
        self.assertEqual(weights, [2000, 10000, 8000])
        self.assertEqual(mall.store.state.treasure_gift_draws, {str(control): 3})
        self.assertEqual(total(mall.store.state.items), {2491816: 1, 1082001: 240, 1082002: 4, 1801578: 10})
        self.assertTrue(all(item.flags == 1 for item in mall.store.state.items))
        saved = mall.store.path.read_bytes()
        mall, gifts = self.attach()
        gifts.randbelow = lambda _: self.fail('已保存的随心礼开启请求再次抽取')
        self.assertEqual(error(gifts.handle_request(0x3e80, packet)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_shenjian_from_suixin_delivers_every_original_material_path(self):
        from gift_decoded_cached_rules import SHENJIAN_ITEM, SHENJIAN_POOL

        tid = SUIXIN[0]
        pool, = self.rules['items'][str(SHENJIAN_ITEM)]['cached_pools']
        self.assertEqual(pool['pool_id'], SHENJIAN_POOL)
        chance = pool['groups'][1]['probability']
        self.assertEqual(chance, {'numerator': 5033165, 'denominator': 16777216})
        branches = [
            (None, 18041314, (1080104, 1080204, 1080304, 1080404, 1080504)),
            (18041310, 18041310, (1082104, 1082204)),
            (18041311, 18041311, (1080604, 1080704, 1081004, 1081104, 1081204)),
        ]
        for bonus, selection, materials in branches:
            for index, material in enumerate(materials):
                with self.subTest(box=selection, index=index):
                    name = f'shenjian-{selection}-{index}'
                    source = NormalItem(tid, 5, 1, 7, flags=1)
                    mall, gifts = self.attach(name=name, initial=[source])
                    gifts.randbelow = lambda _: 8000
                    self.assertEqual(self.open_box(mall, gifts, tid), 0)
                    self.assertEqual(total(mall.store.state.items), {1801578: 1, SHENJIAN_ITEM: 1})
                    calls = []
                    tickets = {
                        1: 0,
                        3: 2 if bonus == 18041311 else 1,
                        chance['denominator']: chance['numerator'] - int(bonus is not None),
                    }

                    def choose(stop):
                        calls.append(stop)
                        return tickets[stop]

                    gifts.randbelow = choose
                    packet = self.packet(mall, SHENJIAN_ITEM, tick=3)
                    self.now += 1
                    self.assertEqual(error(gifts.handle_request(0x3e80, packet)), 0)
                    expected = Counter({1801578: 1, 18041314: 1})
                    stops = [1, chance['denominator']]
                    if bonus is not None:
                        expected[bonus] += 1
                        stops.append(3)
                    self.assertEqual(calls, stops)
                    self.assertEqual(total(mall.store.state.items), expected)
                    saved = mall.store.path.read_bytes()
                    mall, gifts = self.attach(name=name)
                    gifts.randbelow = lambda _: self.fail('已保存的神鉴礼盒开启请求再次抽取')
                    self.assertEqual(error(gifts.handle_request(0x3e80, packet)), 0)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    picked = self.packet(mall, selection, tick=4, select=index)
                    wrapper = self.rules['items'][str(selection)]['choices'][index]['grants'][0]['template_id']
                    self.assertEqual(error(gifts.handle_request(0x3e80, picked)), 0)
                    if wrapper != material:
                        self.assertEqual(self.open_box(mall, gifts, wrapper, tick=5), 0)
                    expected[selection] -= 1
                    expected[material] += 1
                    self.assertEqual(total(mall.store.state.items), expected)
                    self.assertTrue(all(item.flags == 1 for item in mall.store.state.items))

    def test_shenjian_atomicity_and_decoded_npc_mode_guard(self):
        from gift_decoded_cached_rules import SHENJIAN_ITEM, compile_pool, load_shenjian_pool

        pool = load_shenjian_pool()
        with self.assertRaisesRegex(ValueError, 'unrecovered_decoded_drop_group'):
            compile_pool(pool, {}, {})
        pool['m_vecNpcDropParcels'][0]['m_nEntityID'] = 1
        with self.assertRaisesRegex(ValueError, 'unrecovered_decoded_drop_group'):
            compile_pool(pool, {}, {}, item_template=SHENJIAN_ITEM)

        source = NormalItem(SHENJIAN_ITEM, 5, 2, 7, flags=1)
        fill = [NormalItem(2002018, 100+i, 9999, i) for i in range(32) if i != 7]
        mall, gifts = self.attach(initial=[source, *fill])
        mall.persist()
        saved = mall.store.path.read_bytes()
        gifts.randbelow = lambda _: 0
        self.assertLess(self.open_box(mall, gifts, SHENJIAN_ITEM), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        proposed = copy.deepcopy(mall.store.state)
        proposed.items = [source]
        mall.store._commit(proposed)
        mall._restore()
        saved = mall.store.path.read_bytes()
        self.assertLess(self.open_box(mall, gifts, SHENJIAN_ITEM, batch=2, tick=3), 0)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated Shenjian write failure')):
            self.assertEqual(self.open_box(mall, gifts, SHENJIAN_ITEM, tick=4), -120008)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(total(mall.store.state.items), {SHENJIAN_ITEM: 2})
        self.assertEqual(self.open_box(mall, gifts, SHENJIAN_ITEM, tick=4), 0)
        self.assertEqual(total(mall.store.state.items), {SHENJIAN_ITEM: 1, 18041314: 1, 18041310: 1})

    def test_all_eighteen_selection_paths_deliver_and_upgrade_the_original_chapter(self):
        from native_shenbing import Shenbing
        from native_shenbing_catalog import ShenbingCatalog
        from test_native_shenbing import req as shenbing_request

        historical = json.loads((ROOT/'static/mall/shenbing_treasure_reward_chain_verification_20261118.json').read_bytes())
        cases = historical['isolated_material_branch_verification']['branches']
        self.assertEqual(len(cases),18)
        catalog = ShenbingCatalog()
        for branch in cases:
            box, index, material, chapter = (branch[k]for k in ('box','choice','material','chapter'))
            with self.subTest(box=box,choice=index):
                product = 11604 if box==18041311 else 11603
                tid = BOXES[product][0]
                materials = {i['template_id']:i['count'] for i in branch['upgrade_costs']}
                initial = []
                for offset,(item,count) in enumerate(materials.items()):
                    count -= int(item==material)
                    if count:initial.append(NormalItem(item,5+offset,count,7+offset,flags=1))
                mall,gifts = self.attach(name=f'shenbing-{box}-{index}',level=200,initial=initial)
                self.assertEqual(self.buy(mall,product,1),0)
                weight = 0
                draw, = self.rules['items'][str(tid)]['weighted_draws']
                for drop in draw['choices']:
                    if drop['grants'][0]['template_id']==box:break
                    weight += drop['weight']
                else:self.fail(f'{box} 不在奖池')
                gifts.randbelow = lambda _:weight
                self.assertEqual(self.open_box(mall,gifts,tid),0)
                picked = self.packet(mall,box,tick=3,select=index)
                self.assertEqual(error(gifts.handle_request(0x3e80,picked)),0)
                first = branch['first_reward']
                if first!=material:
                    self.assertEqual(self.open_box(mall,gifts,first,tick=4),0)
                    self.assertEqual(total(mall.store.state.items)[first],0)
                self.assertEqual(total(mall.store.state.items)[material],materials[material])
                self.assertTrue(all(i.flags==1 for i in mall.store.state.items if i.template_id==material))
                snapshot = copy.deepcopy(mall.store.state)
                sid = catalog.parents[chapter]
                snapshot.shenbing['rows'][sid] = dict(level=16,zhuhun=1,zhiliao={chapter:dict(level=16,timestamp=0)})
                snapshot.wallets.update(shenbing_soul=100000,bound_silver=10**9)
                quote = catalog.quote(mall.role,snapshot.shenbing,dict(action='levelup_zhiliao',value=chapter),self.wall)
                self.assertEqual(quote['materials'],branch['upgrade_costs'])
                mall.store._commit(snapshot)
                mall._restore()
                upgrade = shenbing_request(0x76c7,chapter,tick=5,actor=ACTOR)
                handler = Shenbing(mall,mall.role,'test',lambda *args,**kw:None,
                                    catalog=catalog,wall_clock=lambda:self.wall)
                replies = handler.handle_request(0x76c7,upgrade)
                ack = next(p for p in replies if int.from_bytes(p[4:8],'big')==0x76c8)
                self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
                self.assertEqual(mall.store.state.shenbing['rows'][sid]['zhiliao'][chapter]['level'],17)
                self.assertTrue(all(not total(mall.store.state.items)[item] for item in materials))
                saved = mall.store.path.read_bytes()
                restored,_ = self.attach(name=f'shenbing-{box}-{index}',level=200)
                self.assertEqual(restored.store.state,mall.store.state)
                handler = Shenbing(restored,restored.role,'test',lambda *args,**kw:None,
                                    catalog=catalog,wall_clock=lambda:self.wall)
                handler.handle_request(0x76c7,upgrade)
                self.assertEqual(restored.store.path.read_bytes(),saved)

    def test_welcome_gift_daily_claim_open_replay_and_midnight_daily_limit(self):
        from gift_offline_welcome_rules import GIFT

        self.wall = datetime(2026, 11, 23, 23, 59, 59, tzinfo=LOCAL_TIME).timestamp()
        mall, gifts = self.attach()
        wallets = mall.store.state.wallets.copy()
        first = checkout([(3499, 1, 0, 1)], tick=20)
        def claim(packet):
            replies = mall.handle_request(0x3a6b, packet)
            ack = next(p for p in replies if int.from_bytes(p[4:8],'big')==0x3a6c)
            return struct.unpack_from('>i', ack, 12)[0]
        self.assertEqual(claim(first), 0)
        self.assertEqual(mall.store.state.wallets, wallets)
        saved = mall.store.path.read_bytes()
        self.assertEqual(claim(first), 0)
        second = checkout([(3499, 1, 0, 1)], tick=21)
        self.assertEqual(claim(second), -68524)
        self.assertEqual(mall.store.path.read_bytes(), saved)

        gifts.randbelow = lambda n:n-1
        packet = self.packet(mall, GIFT, tick=30)
        self.assertEqual(error(gifts.handle_request(0x3e80, packet)), 0)
        rewards = {10701029:20, 2490057:1, 40103050:1}
        self.assertEqual(total(mall.store.state.items), rewards)
        earned = mall.store.state.wallets.copy()
        self.assertEqual(Counter(earned), Counter(wallets)+Counter(
            bound_silver=500000, langwen_smelt_points=50))
        self.assertEqual(mall.store.state.gift_pity, {'65006':[1,0]})
        opened = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        gifts.randbelow = lambda _:self.fail('已结算的迎宾礼重放不应再次抽取')
        self.assertEqual(error(gifts.handle_request(0x3e80, packet)), 0)
        self.assertEqual(mall.store.state, opened)
        self.assertEqual(mall.store.path.read_bytes(), saved)

        self.wall += 1
        mall, _ = self.attach()
        self.assertEqual(claim(second), 0)
        self.assertEqual(total(mall.store.state.items), {**rewards, GIFT:1})
        self.assertEqual(mall.store.state.wallets, earned)
        self.assertEqual(mall.store.state.gift_pity, opened.gift_pity)
        saved = mall.store.path.read_bytes()
        self.assertEqual(claim(second), 0)
        self.assertEqual(claim(checkout([(3499, 1, 0, 1)], tick=22)), -68524)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_canglang_and_qinglong_box_boundaries_activate_their_original_chapters(self):
        from native_shenbing import Shenbing
        from native_shenbing_catalog import ShenbingCatalog
        from test_native_shenbing import req as shenbing_request

        catalog = ShenbingCatalog()
        for box, first_wrapper, first_material, first_chapter in (
            (2491102, 20200964, 1081901, 1901),
            (2491153, 20201071, 1082301, 2201),
        ):
            draw, = self.rules['items'][str(box)]['weighted_draws']
            self.assertEqual(draw['total_weight'], 99)
            for choice, boundaries in enumerate(((66,98),(33,65),(0,32))):
                wrapper, material, chapter = (first_wrapper+choice, first_material+choice, first_chapter+choice)
                name = f'original-chapter-box-{box}-{choice}'
                with self.subTest(box=box, chapter=chapter):
                    mall, gifts = self.attach(name=name, level=200, initial=(
                        NormalItem(box, 5, 2, 7, flags=1),
                        NormalItem(1082001, 6, 100, 8, flags=1),
                    ))
                    sid = catalog.parents[chapter]
                    draft = copy.deepcopy(mall.store.state)
                    draft.shenbing['rows'][sid] = dict(level=0, zhuhun=0, zhiliao={})
                    draft.wallets.update(shenbing_soul=100000, bound_silver=10**9)
                    mall.store._commit(draft)
                    mall._restore()
                    upgrade = shenbing_request(0x76c7, chapter, tick=20, actor=ACTOR)
                    handler = Shenbing(mall, mall.role, 'test', lambda *args,**kw:None,
                                        catalog=catalog, wall_clock=lambda:self.wall)
                    before = mall.store.path.read_bytes()
                    fail = handler.handle_request(0x76c7, upgrade)
                    ack = next(p for p in fail if int.from_bytes(p[4:8],'big')==0x76c8)
                    self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
                    self.assertEqual(mall.store.path.read_bytes(), before)
                    gifts.randbelow = lambda _:self.fail('批量超限不应抽取')
                    self.assertLess(self.open_box(mall, gifts, box, batch=2, tick=4), 0)
                    self.assertEqual(mall.store.path.read_bytes(), before)
                    rolls = iter(boundaries)
                    def roll(stop):
                        self.assertEqual(stop, 99)
                        return next(rolls)
                    gifts.randbelow = roll
                    exact = self.packet(mall, box, tick=5)
                    self.assertEqual(error(gifts.handle_request(0x3e80, exact)), 0)
                    self.assertEqual(self.open_box(mall, gifts, box, tick=6), 0)
                    self.assertEqual(total(mall.store.state.items), {1082001:100, wrapper:2})
                    for tick in (7,8):
                        self.assertEqual(self.open_box(mall, gifts, wrapper, tick=tick), 0)
                    self.assertEqual(total(mall.store.state.items), {1082001:100, material:2})
                    self.assertTrue(all(i.flags==1 for i in mall.store.state.items))
                    replies = handler.handle_request(0x76c7, upgrade)
                    ack = next(p for p in replies if int.from_bytes(p[4:8],'big')==0x76c8)
                    self.assertEqual(struct.unpack_from('>i', ack, 12), (0,))
                    self.assertEqual(total(mall.store.state.items), {})
                    self.assertEqual(mall.store.state.shenbing['rows'][sid]['zhiliao'][chapter]['level'], 1)

                    saved = mall.store.path.read_bytes()
                    mall, gifts = self.attach(name=name, level=200)
                    gifts.randbelow = lambda _:self.fail('重送已结算的质料盒不应再次抽取')
                    self.assertEqual(error(gifts.handle_request(0x3e80, exact)), 0)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    self.assertEqual(mall.store.state.shenbing['rows'][sid]['zhiliao'][chapter]['level'], 1)

    def test_capacity_write_failure_and_stale_checkout_preserve_pool_and_items(self):
        tid = BOXES[11603][0]
        source = NormalItem(tid,5,2,7,flags=1)
        fill = [NormalItem(2002018,100+i,9999,i)for i in range(32)if i!=7]
        mall,gifts = self.attach(initial=[source,*fill])
        mall.persist()
        before = mall.store.path.read_bytes()
        gifts.randbelow = lambda n:n-1
        self.assertLess(self.open_box(mall,gifts,tid),0)
        self.assertEqual(mall.store.path.read_bytes(),before)
        proposed = copy.deepcopy(mall.store.state)
        proposed.items = [source]
        mall.store._commit(proposed)
        mall._restore()
        old_mall,old_gifts = self.attach()
        saved = mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('disk failure')):
            self.assertEqual(self.open_box(mall,gifts,tid,tick=3), -120008)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(mall.store.state.treasure_gift_draws,{})
        self.assertEqual(self.open_box(mall,gifts,tid,tick=3),0)
        saved = mall.store.path.read_bytes()
        self.assertLess(self.open_box(old_mall,old_gifts,tid,tick=4),0)
        self.assertLess(self.buy(old_mall,11604,1,tick=5),0)
        loaded,_ = self.attach()
        self.assertEqual(loaded.store.state.treasure_gift_draws,{'1165':1<<14})
        self.assertEqual(loaded.store.path.read_bytes(),saved)
