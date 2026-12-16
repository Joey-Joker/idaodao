"""原风荷听情三面饰：不重复、旧收据、购买名额和开箱/收藏完整链路。"""
import copy,itertools,json,struct
from pathlib import Path
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_nonrepeat_rules import FINITE_POOLS,FOUR_SEASONS,FOUR_SEASONS_HAIR,POOLS,SUMMER_BALLOONS,SUMMER_MOUNTS,TANGYUN,compile_nonrepeat,remaining_choices
from native_fashion import Fashion
from native_items import NormalItem
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
import test_simple_gift_rewards as simple
from test_native_mall import request as buy_request

ROOT=Path(__file__).resolve().parents[1]
BOX=2220409
TARGETS=(8105238,8105239,8105240)
FASHIONS=(1167,1197,1203)
ROLE=dict(actor_id=simple.ACTOR,career=5,level=200,model=bytes(4).hex())


def code(packets):return int.from_bytes(packets[-1][13:17],'big',signed=True)


def request(mid,body,tick):
    return struct.pack('>IIIIQI',28+len(body),mid,0,tick,simple.ACTOR,mid)+body


def buy_code(packets):
    return int.from_bytes(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3a6c)[12:16],'big',signed=True)


def fashion_code(packets):
    reply=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48b)
    return int.from_bytes(reply[12:16],'big',signed=True)


class NonrepeatFashionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        simple.SimpleRewardsTests.setUpClass();cls.catalog=simple.SimpleRewardsTests.catalog;cls.gifts=simple.SimpleRewardsTests.gifts
        cls.rule=cls.gifts['items'][str(BOX)]

    setUp=simple.SimpleRewardsTests.setUp
    attach=simple.SimpleRewardsTests.attach

    def use(self,mall,handler,tick=1,batch=1):
        item=next(i for i in mall.store.state.items if i.template_id==BOX)
        raw=simple.request(batch,tick,item.position)
        return handler.handle_request(0x3e80,raw),raw

    def collect(self,mall,fashion,tid,tick):
        item=next(i for i in mall.store.state.items if i.template_id==tid)
        raw=request(0x48a,struct.pack('>BBHi',1,2,item.position,77),tick)
        replies=fashion.handle_request(0x48a,raw)
        self.assertEqual(fashion_code(replies),0)
        saved=mall.store.path.read_bytes();self.assertEqual(fashion_code(fashion.handle_request(0x48a,raw)),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_exact_original_1042_data(self):
        self.assertEqual(self.rule['mode'],'native_nonrepeat_fashion')
        draw,=self.rule['weighted_draws'];self.assertEqual(draw['control_id'],1042)
        self.assertEqual([c['weight']for c in draw['choices']],[100]*3)
        self.assertEqual([c['fashion_id']for c in draw['choices']],list(FASHIONS))
        self.assertEqual([c['grants'][0]['template_id']for c in draw['choices']],list(TARGETS))
        self.assertTrue(all(c['grants'][0]['bound']is True for c in draw['choices']))
        self.assertEqual(sum(r.get('mode')=='offline_equal_choice'for r in self.gifts['items'].values()),2)

    def test_all_six_draw_orders_both_bindings_before_and_after_collection_survive_cold_reload(self):
        for order in itertools.permutations(range(3)):
            for flags in(0,1):
                for collect_each in(False,True):
                    name=f'{order}-{flags}-{collect_each}';mall,h=self.attach(BOX,4,name=name,flags=flags)
                    fashion=Fashion(mall,ROLE,lambda *a,**kw:None);wallets=dict(mall.store.state.wallets);obtained=[]
                    for step,wanted in enumerate(order,1):
                        self.now+=1;left=[i for i in range(3)if i not in obtained];bounds=[]
                        def choose(total):bounds.append(total);return left.index(wanted)*100
                        h.randbelow=choose;replies,raw=self.use(mall,h,step);self.assertEqual(code(replies),0)
                        self.assertEqual(bounds,[100*len(left)])
                        item=next(i for i in mall.store.state.items if i.template_id==TARGETS[wanted])
                        self.assertEqual(item.flags,1);obtained.append(wanted)
                        if collect_each:self.collect(mall,fashion,TARGETS[wanted],100+step)
                        loaded,h2=self.attach(BOX,4,name=name,flags=flags)
                        self.assertEqual(loaded.store.state.wallets,wallets)
                        self.assertEqual(loaded.store.state.fashion_owned,{FASHIONS[i]:0 for i in obtained}if collect_each else{})
                        self.assertEqual(len(remaining_choices(self.rule,loaded.store)),3-step)
                        saved=loaded.store.path.read_bytes();h2.randbelow=lambda n:self.fail('committed open must not draw again')
                        self.assertEqual(code(h2.handle_request(0x3e80,raw)),0);self.assertEqual(loaded.store.path.read_bytes(),saved)
                        mall,h=loaded,h2;fashion=Fashion(mall,ROLE,lambda *a,**kw:None)
                    self.now+=1;before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
                    h.randbelow=lambda n:self.fail('exhaustion must not draw')
                    replies,_=self.use(mall,h,99);self.assertLess(code(replies),0)
                    self.assertIn('礼包未消耗'.encode(),b''.join(replies))
                    self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                    if not collect_each:
                        for step,tid in enumerate(TARGETS,200):self.collect(mall,fashion,tid,step)
                    self.assertEqual(mall.store.state.fashion_owned,dict.fromkeys(FASHIONS,0))

    def test_every_remaining_subset_weight_interval_both_ends(self):
        for mask in range(7):
            excluded={i for i in range(3)if mask&(1<<i)};left=[i for i in range(3)if i not in excluded]
            for position,wanted in enumerate(left):
                for ticket in(position*100,position*100+99):
                    mall,h=self.attach(BOX,1,name=f'{mask}-{ticket}')
                    state=copy.deepcopy(mall.store.state);state.fashion_owned={FASHIONS[i]:0 for i in excluded}
                    mall.store._commit(state);mall._restore();bounds=[]
                    def choose(total):bounds.append(total);return ticket
                    h.randbelow=choose;self.assertEqual(code(self.use(mall,h)[0]),0)
                    self.assertEqual(bounds,[len(left)*100])
                    self.assertEqual({i.template_id for i in mall.store.state.items},{TARGETS[wanted]})

    def test_old_equal_draw_duplicate_receipts_and_discarded_rewards_are_not_repeated(self):
        mall,h=self.attach(BOX,5,name='legacy');legacy=json.loads((ROOT/'static/gifts/offline_equal_catalog.json').read_bytes())['rules'][str(BOX)]
        h.catalog=copy.deepcopy(self.gifts);h.catalog['items'][str(BOX)]=legacy;h.randbelow=lambda n:0
        for tick in(1,2):self.now+=1;self.assertEqual(code(self.use(mall,h,tick)[0]),0)
        self.assertEqual(sum(i.template_id==TARGETS[0]for i in mall.store.state.items),2)
        state=copy.deepcopy(mall.store.state);state.items=[i for i in state.items if i.template_id not in TARGETS]
        # Simulate legal disposal, retaining the original committed journal.
        # Also exercise the original v2 single-line receipt representation.
        token=next(k for k in state.receipts if k.startswith('gift.'));state.receipts[token]=state.receipts[token]['lines'][0]
        mall.store._commit(state);mall._restore();mall,h=self.attach(BOX,5,name='legacy');h.randbelow=lambda n:0
        for tick,tid in((3,TARGETS[1]),(4,TARGETS[2])):
            self.now+=1;self.assertEqual(code(self.use(mall,h,tick)[0]),0)
            self.assertTrue(any(i.template_id==tid for i in mall.store.state.items))
        self.now+=1;before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        h.randbelow=lambda n:self.fail('old duplicate history must remain exhausted')
        self.assertLess(code(self.use(mall,h,5)[0]),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_real_three_box_purchase_collect_wear_projection_and_permanent_limit(self):
        mall,h=self.attach(2220250,1,name='purchase');fashion=Fashion(mall,ROLE,lambda *a,**kw:None)
        wallets=dict(mall.store.state.wallets);raw=buy_request([(9829,3,17400,1)])
        self.assertEqual(buy_code(mall.handle_request(0x3a6b,raw)),0)
        self.assertEqual(mall.store.state.wallets,{**wallets,'bound_points':wallets['bound_points']-17400})
        saved=mall.store.path.read_bytes();self.assertEqual(buy_code(mall.handle_request(0x3a6b,raw)),0)
        self.assertEqual(mall.store.path.read_bytes(),saved);h.randbelow=lambda n:0
        for tick,tid in enumerate(TARGETS,1):
            self.now+=1;self.assertEqual(code(self.use(mall,h,tick)[0]),0);self.collect(mall,fashion,tid,100+tick)
        self.assertEqual(mall.store.state.fashion_owned,dict.fromkeys(FASHIONS,0))
        ids=[0]*35;ids[1]=FASHIONS[0];wire=build_set_wire(ids,name='听情')
        self.assertEqual(fashion_code(fashion.handle_request(0x48a,request(0x48a,b'\2\1'+wire+struct.pack('>i',77),20))),0)
        self.assertEqual(fashion_code(fashion.handle_request(0x48a,request(0x48a,b'\3\1'+bytes(4),21))),0)
        self.assertEqual(project_role_fashion(mall.store.state)['equipment'][17],TARGETS[0])
        loaded,_=self.attach(2220250,1,name='purchase');self.assertEqual(loaded.store.state.fashion_owned,dict.fromkeys(FASHIONS,0))
        self.assertEqual(project_role_fashion(loaded.store.state)['equipment'][17],TARGETS[0])
        before=copy.deepcopy(loaded.store.state);saved=loaded.store.path.read_bytes()
        self.assertEqual(buy_code(loaded.handle_request(0x3a6b,buy_request([(9829,1,5800,1)],tick=22))),-68524)
        self.assertEqual(loaded.store.state,before);self.assertEqual(loaded.store.path.read_bytes(),saved)

    def test_all_nonrepeat_boxes_buy_open_collect_wear_and_reload(self):
        for source, (_, weights, products) in POOLS.items():
            offers = [self.catalog.products[pid] for pid in products]
            quantity = sum(offer['personal_limit_count'] for offer in offers)
            choices = self.gifts['items'][str(source)]['weighted_draws'][0]['choices']
            self.assertEqual(len(choices), len(weights))
            orders = [(offers, choices[:quantity])]
            if quantity < len(choices):
                orders.append((offers[:1], choices[-1:]))
            for index, (sale, expected) in enumerate(orders):
                with self.subTest(source=source,index=index):
                    name = f'current-{source}-{index}'
                    mall,handler = self.attach(2220250,1,name=name)
                    fashion = Fashion(mall,ROLE,lambda *a,**kw:None)
                    before = mall.store.state.wallets.copy()
                    rows = []
                    for offer in sale:
                        count = offer['personal_limit_count'] if index==0 else 1
                        unit = offer['discount'] if offer['use_discount'] else offer['price']
                        rows.append((offer['id'],count,unit*count,offer['currency_id']))
                        before['points' if offer['currency_id']==0 else 'bound_points']-=unit*count
                    self.assertEqual(buy_code(mall.handle_request(0x3a6b,buy_request(rows))),0)
                    self.assertEqual(mall.store.state.wallets,before)
                    handler.randbelow = (lambda n:0) if index==0 else (lambda n:n-1)
                    for tick, choice in enumerate(expected,1):
                        self.now+=1
                        item=next(i for i in mall.store.state.items if i.template_id==source)
                        self.assertEqual(code(handler.handle_request(0x3e80,simple.request(1,tick,item.position))),0)
                        tid=choice['grants'][0]['template_id']
                        if 'wardrobe_item' in choice:
                            wrapper=next(i for i in mall.store.state.items if i.template_id==tid)
                            self.assertEqual(wrapper.flags,1)
                            self.assertEqual(code(handler.handle_request(0x3e80,simple.request(1,80+tick,wrapper.position))),0)
                            tid=choice['wardrobe_item']
                        self.collect(mall,fashion,tid,100+tick)
                        fashion_id=choice['fashion_id']
                        slot=fashion.definitions[fashion_id]['allowed_set_slots'][0]
                        ids=[0]*35
                        ids[slot]=fashion_id
                        wire=build_set_wire(ids,name='原礼盒验收')
                        self.assertEqual(fashion_code(fashion.handle_request(0x48a,
                            request(0x48a,b'\2\1'+wire+struct.pack('>i',77),200+tick))),0)
                        self.assertEqual(fashion_code(fashion.handle_request(0x48a,
                            request(0x48a,b'\3\1'+bytes(4),300+tick))),0)
                        self.assertEqual(project_role_fashion(mall.store.state)['equipment'][slot+16],tid)
                    self.assertEqual(mall.store.state.fashion_owned,
                                     {choice['fashion_id']:0 for choice in expected})
                    loaded,_=self.attach(2220250,1,name=name)
                    self.assertEqual(loaded.store.state.fashion_owned,mall.store.state.fashion_owned)
                    self.assertEqual(project_role_fashion(loaded.store.state),project_role_fashion(mall.store.state))

    def test_tangyun_reserved_stock_and_existing_instruments_skip_draws(self):
        from native_purchase_store import Offer
        mall,handler=self.attach(TANGYUN,1,name='tangyun-existing')
        state=copy.deepcopy(mall.store.state)
        state.fashion_owned[5021]=0
        mall.store._deliver(state,Offer('fixture.held',8103779,1,'points',0,1),1)
        mall.store._deliver(state,Offer('fixture.held',2490988,1,'points',0,1),1)
        mall.store._commit(state)
        mall._restore()
        saved=mall.store.path.read_bytes()
        checkout=[(9619,2,19600,0)]
        self.assertEqual(buy_code(mall.handle_request(0x3a6b,buy_request(checkout,tick=11))),-68524)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(buy_code(mall.handle_request(0x3a6b,buy_request([(9620,1,12800,1)],tick=12))),0)
        tickets=[]
        def draw(total):
            tickets.append(total)
            return total-1
        handler.randbelow=draw
        for tick in (1,2):
            self.now+=1
            item=next(i for i in mall.store.state.items if i.template_id==TANGYUN)
            self.assertEqual(code(handler.handle_request(0x3e80,simple.request(1,tick,item.position))),0)
        self.assertEqual(tickets,[59,47])
        self.assertEqual({i.template_id for i in mall.store.state.items},{8103779,2490988,2490989,2490990})
        self.assertEqual(remaining_choices(self.gifts['items'][str(TANGYUN)],mall.store),[])

    def test_summer_mount_rewards_each_ride_with_original_speed(self):
        from native_career_speed_owner import KEY,decode
        from static.movement.test_mount_speed import MountSpeedTests

        rule=self.gifts['items'][str(SUMMER_MOUNTS)]
        draw,=rule['weighted_draws']
        self.assertEqual([c['weight'] for c in draw['choices']],[20]*5)
        self.assertEqual(rule['batch_max'],1)
        rewards=[c['grants'][0]['template_id'] for c in draw['choices']]
        self.assertEqual(rewards,list(range(4017499,4017504)))
        MountSpeedTests.setUpClass()
        case=MountSpeedTests()
        self.addCleanup(case.doCleanups)
        for template in rewards:
            with self.subTest(template=template):
                route,entry,_=case.case(template)
                packets=case.mount(route,entry)
                self.assertTrue(entry.members(entry.state,entry.actor,'ID',11017,route.clock()))
                self.assertEqual(entry.state['status'][KEY]['mount']['speed'],920)
                self.assertEqual([(decode(p)['walk'],decode(p)['back']) for p in case.speed_packets(packets)],[(1420,852)])

    def test_precharge_gate_counts_existing_collection_held_rewards_and_unopened_boxes(self):
        for source in('wardrobe','held','journal','pending'):
            mall,h=self.attach(2220250,1,name=source);state=copy.deepcopy(mall.store.state)
            if source=='wardrobe':state.fashion_owned={FASHIONS[0]:0}
            elif source=='held':
                # Use a real original item policy and allocation for a held
                # reward rather than a forged normal/equipment kind.
                from native_purchase_store import Offer
                mall.store._deliver(state,Offer('fixture.held',TARGETS[0],1,'points',0,1),1)
            elif source=='pending':state.items.append(NormalItem(BOX,state.next_guid,1,8,flags=1));state.next_guid+=1
            else:
                from native_purchase_store import Offer
                from dataclasses import asdict
                state.receipts['fixture.old-gift']={'lines':[dict(asdict(Offer(f'use.{BOX}.1.0',TARGETS[0],1,'points',0,1)),quantity=1)]}
            mall.store._commit(state);mall._restore();before=copy.deepcopy(state);saved=mall.store.path.read_bytes()
            raw=buy_request([(9829,3,17400,1)])
            self.assertEqual(buy_code(mall.handle_request(0x3a6b,raw)),-68524)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            raw=buy_request([(9829,2,11600,1)],tick=2)
            self.assertEqual(buy_code(mall.handle_request(0x3a6b,raw)),0)
            saved=mall.store.path.read_bytes();self.assertEqual(buy_code(mall.handle_request(0x3a6b,raw)),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)
            before=copy.deepcopy(mall.store.state)
            self.assertEqual(buy_code(mall.handle_request(0x3a6b,buy_request([(9829,1,5800,1)],tick=3))),-68524)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_finite_reward_pools_grant_every_original_outcome_and_exhaust(self):
        from collections import Counter
        raw=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        controls={control['id']:control for control in raw['controls']}
        drops={row['id']:row for row in raw['drops']}
        for source,(control,size,_) in FINITE_POOLS.items():
            with self.subTest(source=source):
                rule=self.gifts['items'][str(source)]
                draw,=rule['weighted_draws']
                original=controls[control]
                self.assertEqual((original['type'],original['put_back_refresh']),(2,0))
                self.assertEqual([c['drop_id'] for c in draw['choices']],original['drop_ids'])
                self.assertEqual(len(draw['choices']),size)
                weights=[drops[i]['prob'] for i in original['drop_ids']]
                self.assertEqual([c['weight'] for c in draw['choices']],weights)
                self.assertEqual(draw['total_weight'],sum(weights))
                mall,h=self.attach(source,size+1,name=str(source))
                before=dict(mall.store.state.wallets)
                awards=Counter()
                if source==FOUR_SEASONS:
                    awards[FOUR_SEASONS_HAIR,1]=1
                batch=size if source==2220433 else 1
                for cursor in range(0,size,batch):
                    observed=[]
                    def choose(total):
                        observed.append(total)
                        return 0
                    h.randbelow=choose
                    self.now+=1
                    request_bytes=simple.request(batch,cursor+1)
                    replies=h.handle_request(0x3e80,request_bytes)
                    self.assertEqual(code(replies),0)
                    self.assertEqual(observed,[sum(weights[n:])for n in range(cursor,cursor+batch)])
                    for choice in draw['choices'][cursor:cursor+batch]:
                        reward=raw['rewards'][str(choice['reward_id'])]
                        for tid,count,bound in zip(reward['item_ids'],reward['item_counts'],reward['item_bind']):
                            awards[tid,bound]+=count
                    actual=Counter()
                    for item in mall.store.state.items:
                        if item.template_id!=source:actual[item.template_id,item.flags]+=getattr(item,'count',1)
                    self.assertEqual(actual,awards)
                    self.assertEqual(mall.store.state.wallets,before)
                    saved=mall.store.path.read_bytes()
                    mall,h=self.attach(source,size+1,name=str(source))
                    h.randbelow=lambda n:self.fail('replay must not run a draw')
                    self.assertEqual(code(h.handle_request(0x3e80,request_bytes)),0)
                    self.assertEqual(mall.store.path.read_bytes(),saved)
                self.now+=1
                saved=mall.store.path.read_bytes()
                self.assertLess(code(h.handle_request(0x3e80,simple.request(1,200))),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                remaining,=(i for i in mall.store.state.items if i.template_id==source)
                self.assertEqual(remaining.count,1)

    def test_finite_gift_cross_listing_stock_and_owned_collectibles(self):
        mall,h=self.attach(2220250,1,name='autumn')
        fashion=Fashion(mall,ROLE,lambda *a,**kw:None)
        state=copy.deepcopy(mall.store.state)
        state.fashion_owned[6699]=0
        mall.store._commit(state);mall._restore()
        saved=mall.store.path.read_bytes()
        excessive=buy_request([(11503,3,38400,0),(11504,1,12800,1)],tick=11)
        self.assertEqual(buy_code(mall.handle_request(0x3a6b,excessive)),-68524)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        allowed=buy_request([(11503,2,25600,0),(11504,1,12800,1)],tick=12)
        before=dict(mall.store.state.wallets)
        self.assertEqual(buy_code(mall.handle_request(0x3a6b,allowed)),0)
        self.assertEqual(mall.store.state.wallets,dict(before,points=before['points']-25600,bound_points=before['bound_points']-12800))
        h.randbelow=lambda n:0
        for tick,tid in enumerate(range(8109576,8109579),1):
            self.now+=1
            box=next(i for i in mall.store.state.items if i.template_id==2491620)
            self.assertEqual(code(h.handle_request(0x3e80,simple.request(1,tick,box.position))),0)
            self.collect(mall,fashion,tid,100+tick)
        self.assertEqual(mall.store.state.fashion_owned,dict.fromkeys(range(6696,6700),0))
        saved=mall.store.path.read_bytes()
        self.assertEqual(buy_code(mall.handle_request(0x3a6b,buy_request([(11503,1,12800,0)],tick=13))),-68524)
        self.assertEqual(mall.store.path.read_bytes(),saved)

        mall,h=self.attach(2220250,1,name='paper')
        ordered=buy_request([(9669,3,8400,1),(9668,1,35800,1)],tick=14)
        self.assertEqual(buy_code(mall.handle_request(0x3a6b,ordered)),0)
        saved=mall.store.path.read_bytes()
        self.assertEqual(buy_code(mall.handle_request(0x3a6b,buy_request([(9667,1,32800,0)],tick=15))),-68524)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        h.randbelow=lambda n:0
        for tick,book in enumerate(range(2020052,2020056),1):
            self.now+=1
            box=next(i for i in mall.store.state.items if i.template_id==2491003)
            self.assertEqual(code(h.handle_request(0x3e80,simple.request(1,50+tick,box.position))),0)
            self.assertTrue({book,182588+tick}<={i.template_id for i in mall.store.state.items})

    def test_four_seasons_first_hair_and_draw_commit_together_and_only_once(self):
        mall, handler = self.attach(FOUR_SEASONS, 2, name='four-seasons-capacity')
        store = mall.store
        state = copy.deepcopy(store.state)
        box = next(i for i in state.items if i.template_id == FOUR_SEASONS)
        filled = sorted(set(range(state.bag_slots)) - {i.position for i in state.items})[:-1]
        for slot in filled:
            state.items.append(NormalItem(1000929, state.next_guid, 1, slot, flags=1))
            state.next_guid += 1
        store._commit(state)
        mall._restore()
        handler.randbelow = lambda total: 0
        saved = store.path.read_bytes()
        self.assertEqual(code(handler.handle_request(0x3e80,simple.request(1,310,box.position))), -120008)
        self.assertEqual(store.path.read_bytes(), saved)

        state = copy.deepcopy(store.state)
        state.items = [item for item in state.items if item.position != filled[-1]]
        store._commit(state)
        mall._restore()
        self.assertEqual(code(handler.handle_request(0x3e80,simple.request(1,311,box.position))), 0)
        self.assertEqual({item.template_id for item in store.state.items if item.template_id not in (1000929, FOUR_SEASONS)},
                         {FOUR_SEASONS_HAIR, 2490949})

        state = copy.deepcopy(store.state)
        state.items = [item for item in state.items if item.template_id != FOUR_SEASONS_HAIR]
        store._commit(state)
        mall._restore()
        self.now += 1
        self.assertEqual(code(handler.handle_request(0x3e80,simple.request(1,312,box.position))), 0)
        self.assertEqual({item.template_id for item in store.state.items if item.template_id != 1000929}, {2490949, 2490950})

    def test_summer_balloon_purchase_counts_old_draws_learned_books_and_unopened_boxes(self):
        from dataclasses import asdict
        from native_purchase_store import Offer

        mall, handler = self.attach(SUMMER_BALLOONS, 1, name='old-summer-balloon')
        store = mall.store
        state = copy.deepcopy(store.state)
        state.skill_books['literal'] = {'items': [2020066], 'receipts': {}}
        store._deliver(state, Offer('fixture.held', 2020065, 1, 'points', 0, 1), 1)
        previous = Offer(f'use.{SUMMER_BALLOONS}.1.0', 2020067, 1, 'points', 0, 1)
        state.receipts['fixture.earlier-balloon'] = {'lines': [dict(asdict(previous), quantity=1)]}
        store._commit(state)
        mall._restore()
        saved = store.path.read_bytes()
        excess = buy_request([(9731, 1, 8800, 0), (9732, 1, 12800, 1)], tick=301)
        self.assertEqual(buy_code(mall.handle_request(0x3a6b, excess)), -68524)
        self.assertEqual(store.path.read_bytes(), saved)
        buy = buy_request([(9732, 1, 12800, 1)], tick=302)
        self.assertEqual(buy_code(mall.handle_request(0x3a6b, buy)), 0)
        handler.randbelow = lambda total: 0
        for tick, expected in enumerate((2020068, 2020072), 303):
            self.now += 1
            box = next(i for i in store.state.items if i.template_id == SUMMER_BALLOONS)
            self.assertEqual(code(handler.handle_request(0x3e80, simple.request(1, tick, box.position))), 0)
            self.assertTrue(any(i.template_id == expected for i in store.state.items))
        self.assertFalse(any(i.template_id == 2020067 for i in store.state.items))

    def test_finite_gifts_check_stale_disk_and_registration_before_consuming(self):
        mall,h=self.attach(2491003,3,name='paper-retry')
        mall.persist()
        other,stale=self.attach(2491003,3,name='paper-retry')
        h.randbelow=stale.randbelow=lambda n:0
        request_bytes=simple.request(tick=7)
        saved=mall.store.path.read_bytes()
        with patch.object(mall.store,'_commit',side_effect=OSError('disk full')):
            io_failed = h.handle_request(0x3e80,request_bytes)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(code(h.handle_request(0x3e80,request_bytes)),0)
        saved=mall.store.path.read_bytes()
        self.assertLess(code(stale.handle_request(0x3e80,simple.request(tick=8))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(other.store.state.items[0].count,3)

    def test_cooldown_batch_full_bag_disk_and_history_capacity_do_not_consume_choices(self):
        mall,h=self.attach(BOX,4);mall.persist();before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        h.randbelow=lambda n:0
        self.assertLess(code(self.use(mall,h,batch=2)[0]),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            io_failed, _ = self.use(mall,h)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(code(self.use(mall,h)[0]),0)
        before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        self.assertLess(code(self.use(mall,h,2)[0]),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        self.now+=1;h.randbelow=lambda n:self.fail('full receipt journal must stop before draw')
        with patch('native_gifts.MAX_RECEIPTS',1):self.assertLess(code(self.use(mall,h,2)[0]),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        mall,h=self.attach(BOX,2,name='full');mall.items.bag.items.update({(2,p):NormalItem(2002018,100+p,9999,p)for p in range(32)if p!=7})
        mall.persist();before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes();h.randbelow=lambda n:0
        self.assertLess(code(self.use(mall,h)[0]),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        state=copy.deepcopy(before);state.items=[i for i in state.items if not(i.container==2 and i.position==0)]
        mall.store._commit(state);mall._restore();self.assertEqual(code(self.use(mall,h)[0]),0)
        self.assertTrue(any(i.template_id==TARGETS[0]for i in mall.store.state.items))

    def test_unknown_control_effect_reward_and_lifetime_are_rejected(self):
        rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        fashion=json.loads((ROOT/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())
        for mutation in('control','refresh','weight','extra','lifetime','unreviewed'):
            data=copy.deepcopy(audit);row=dict(rows[str(BOX)])
            control=next(c for c in data['controls']if c['id']==1042)
            if mutation=='control':control['type']=5
            elif mutation=='refresh':control['put_back_refresh']=1
            elif mutation=='weight':next(d for d in data['drops']if d['id']==10400)['prob']=80
            elif mutation=='extra':data['rewards']['1902568']['xiuwei']=1
            elif mutation=='lifetime':data['item_policies'][str(TARGETS[0])]['expire_duration']=2592000
            else:row['id']=2490944
            with self.assertRaises(ValueError):compile_nonrepeat(row,self.catalog.items,data,fashion)

    def test_complete_104_slot_role_keeps_all_other_progress(self):
        (self.root/'104.mall.json').write_bytes((ROOT/'static/items/reported_discard_input_20261111.json').read_bytes())
        mall,h=self.attach(BOX,1,name='104');state=copy.deepcopy(mall.store.state)
        occupied={(i.container,i.position)for i in state.items};slot=next(p for p in range(state.bag_slots)if(2,p)not in occupied)
        state.items.append(NormalItem(BOX,state.next_guid,2,slot,flags=1));state.next_guid+=1
        mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state);h.randbelow=lambda n:0
        self.assertEqual(code(self.use(mall,h)[0]),0);after=copy.deepcopy(mall.store.state)
        self.assertEqual(after.bag_slots,104);self.assertEqual(after.installed_bags,before.installed_bags)
        self.assertEqual(after.wallets,before.wallets)
        self.assertTrue(all(after.receipts[k]==v for k,v in before.receipts.items()))
        self.assertEqual(len(after.receipts),len(before.receipts)+1)
        self.assertEqual(after.gift_ready_at,{**before.gift_ready_at,BOX:self.now+.2})
        self.assertTrue(any(i.template_id==TARGETS[0]for i in after.items))
        after.items=before.items;after.next_guid=before.next_guid;after.receipts=before.receipts;after.gift_ready_at=before.gift_ready_at
        self.assertEqual(after,before)


if __name__=='__main__':unittest.main()
