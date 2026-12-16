"""新服赠礼、原点券子道具和三个兑换商店的真实临时角色链路。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from gm_core import execute
from mall_period_policy import LOCAL_TIME
from money_protocol import build_money_sync
from native_items import NormalItem, EquipmentItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY, Offer
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from static import test_phase87_essence_bundles as prior
from static import test_phase56_fixed_bundles as fixed
from static.test_phase49_original_fixed_bindings import result
from static.test_native_select_gifts import request
from static.test_native_market import error as market_error
from static.test_native_fashion_advance import wardrobe_request

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase91_new_server_vouchers_baseline_20261202.json'
RESERVED = {*range(2491377,2491385),2491395,2491396,3000383}


def totals(state):
    counts = Counter()
    for item in state.items:
        counts[item.template_id] += item.count if type(item) is NormalItem else 1
    return counts


class NewServerRules(unittest.TestCase):
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect
    test_parent_io_rollback_same_request_retry = prior.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_parent_level_batch_slots_and_exact_cooldown = fixed.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact16_additions_all3748_old_rules_and_original_contracts(self):
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3764,2670))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(self.baseline['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(map(str,self.baseline['candidate_ids'])))
        bindings = {int(k):v['binding'] for k,v in self.policies.items()}
        for key,expected in self.baseline['expected_rules'].items():
            self.assertEqual(compile_simple(self.rows[key],self.mall_catalog.items,bindings,money_limits=self.limits),expected)
            self.assertEqual(self.rules['items'][key],expected)
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(len(self.baseline['original_rows']),19)
        self.assertEqual(len(self.baseline['original_shelves']),193)
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))

    def test_all16_both_flags_default_single_exact_rewards_wire_replay_and_cold(self):
        for key,rule in self.baseline['expected_rules'].items():
            expected_items = Counter()
            for grant in rule['grants']:
                expected_items[grant['template_id']] += grant['count']
            for flags in (0,1):
                for batch in (0,1):
                    with self.subTest(item=key,flags=flags,batch=batch):
                        label = f'{key}-{flags}-{batch}'
                        mall,gifts,_ = self.connect(int(key),flags=flags,label=label)
                        mall.money_template = build_money_sync(mall.actor,range(1000,1038),negative=range(38),
                            weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)])
                        before = deepcopy(mall.store.state); wire = bytearray(mall.money())
                        raw = request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=())
                        replies = gifts.handle_request(0x3E80,raw)
                        self.assertEqual(result(replies),0,self.events[-2:])
                        self.assertEqual(totals(mall.store.state),expected_items)
                        self.assertTrue(all((i.flags,i.expire_time,i.expire_duration)==(1,0,0) for i in mall.store.state.items))
                        wallets = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            self.assertEqual(grant['currency'],'bound_points')
                            wallets['bound_points'] = wallets.get('bound_points',0)+grant['count']
                            struct.pack_into('>Q',wire,36,wallets['bound_points'])
                        self.assertEqual(mall.store.state.wallets,wallets)
                        self.assertEqual([p for p in replies if int.from_bytes(p[4:8],'big')==0x6CD],[bytes(wire)] if rule['wallet_grants'] else [])
                        self.assertIn(build_used(int(key),1,1),replies)
                        for field,value in vars(before).items():
                            if field not in {'items','wallets','receipts','gift_ready_at','next_guid'}:
                                self.assertEqual(getattr(mall.store.state,field),value,field)
                        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                        self.assertEqual(mall.store.state,after); self.assertEqual(mall.store.path.read_bytes(),saved)
                        cold,handler,_ = self.connect(int(key),flags=flags,label=label)
                        after.items.sort(key=lambda i:i.position)
                        self.assertEqual(cold.store.state,after)
                        self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_eight_children_io_retry_capacity_level_and_batch(self):
        for box in self.baseline['child_ids']:
            credit = self.rules['items'][str(box)]['wallet_grants'][0]['count']
            for extra in (0,1):
                mall,gifts,_ = self.connect(box,label=f'cap-{box}-{extra}')
                state = deepcopy(mall.store.state); state.wallets['bound_points'] = MAX_MONEY-credit+extra
                mall.store._commit(state); mall._restore()
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                raw = request(slot=7,actor=mall.actor,indices=(),amounts=())
                if extra:
                    self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
                    self.assertEqual(mall.store.state,before); self.assertEqual(mall.store.path.read_bytes(),saved)
                else:
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase91 child save')) as failed:
                        self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
                    self.assertTrue(failed.called)
                    self.assertEqual(mall.store.state,before); self.assertEqual(mall.store.path.read_bytes(),saved)
                    self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                    self.assertEqual(mall.store.state.wallets['bound_points'],MAX_MONEY)
            for label,level,batch in (('level',0,1),('batch',150,2)):
                mall,gifts,_ = self.connect(box,label=f'{box}-{label}',level=level)
                mall.persist(); before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=()))),0)
                self.assertEqual(mall.store.state,before); self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_strict_scripts_bind_get_typo_and_every_original_lifetime(self):
        bindings = {int(k):v['binding'] for k,v in self.policies.items()}
        for box in self.baseline['registration_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition='return IsVIP()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=self.limits)
            if box in self.baseline['candidate_ids']:
                with self.assertRaisesRegex(ValueError,'unknown_binding_token'):
                    compile_simple(row,self.mall_catalog.items,bindings|{box:0},money_limits=self.limits)
        read = Path.read_bytes
        path = ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        for key in self.baseline['original_policies']:
            changed = deepcopy(self.policies); changed[key]['expire_type'] = 1
            raw = json.dumps(changed).encode(); document = deepcopy(self.rules)
            for source in self.baseline['expected_rules']:
                del document['items'][source]
            with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):
                apply_simple_rules(document)
            for source,rule in self.baseline['expected_rules'].items():
                affected = source==key or int(key) in {g['template_id'] for g in rule['grants']}
                self.assertEqual(source in document['items'],not affected,(key,source))


class NewServerSessions(unittest.TestCase):
    enter = prior.EssenceBundleSessions.enter
    packet = prior.EssenceBundleSessions.packet
    cold = prior.EssenceBundleSessions.cold
    unchanged = prior.EssenceBundleSessions.unchanged

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.market_catalog = json.loads((ROOT/cls.baseline['market_catalog']).read_bytes())

    def fixture(self,gender=0):
        fixture,session,mall,_ = prior.EssenceBundleSessions.make_fixture(self)
        session.close()
        model = bytes.fromhex(fixture.role['model'])
        fixture.role['model'] = (struct.pack('>I',gender)+model[4:]).hex()
        session,mall = self.enter(fixture)
        base = deepcopy(mall.store.state); base.items = []; base.fashion_owned = {}
        mall.store._commit(base); mall._restore()
        return fixture,session,mall,deepcopy(mall.store.state)

    def source(self,fixture,session,mall,base,box=2491392,flags=1,count=1):
        mall.store._commit(deepcopy(base)); mall._restore()
        session.skill_books.post_commit(session.skill_books.prepare_profile(mall.store.state))
        execute(mall,dict(action='grant',template_id=box,count=count,bound=flags),f'{box*100+flags:032x}')
        for _ in range(count):
            fixture.mono[0] += 1
            fixture.use(session,mall,box)

    def market_raw(self,fixture,shop,shelf,count=1):
        return self.packet(fixture,0x37DE,struct.pack('>BQIiI',2,0,shop,shelf,count))

    def open_shop(self,fixture,session,shop):
        from static.mall.emulate_empty_actor import CPU
        replies = session.handle_request(0x37DE,self.packet(fixture,0x37DE,struct.pack('>BQI',1,0,shop)))
        self.assertEqual(struct.unpack_from('>BQIi',replies[0],12),(1,0,shop,0))
        self.assertEqual(CPU(replies[0][13:]).run(0x3a64010),(0,len(replies[0])-13))
        return replies

    def exchange(self,fixture,session,mall,shop,shelf,count=1,*,failure=False,raw=None):
        from weekly_calendar_events import record
        raw = self.market_raw(fixture,shop,shelf,count) if raw is None else raw
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before); row = self.market_catalog['shelves'][str(shelf)]
        material, = row['costs'][0]['cost_param2']; remaining = row['costs'][0]['cost_param1']*count
        for item in sorted((i for i in before.items if i.template_id==material),key=lambda i:(not bool(i.flags&1),i.position)):
            take = min(remaining,item.count); expected.items.remove(item)
            if item.count>take:
                expected.items.append(replace(item,count=item.count-take))
            remaining -= take
            if not remaining:
                break
        self.assertEqual(remaining,0)
        offer,_ = session.market.quote(session.market.catalog['shelves'][str(shelf)],fixture.wall[0])
        mall.store._deliver(expected,offer,count)
        expected.receipts['market:'+session.market.nonce+':'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=count)])
        record(expected,7094,1,fixture.role['level'],fixture.wall[0])
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase91 exchange save')) as failed:
                with self.assertRaises(OSError):
                    session.handle_request(0x37DE,raw)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
        self.assertEqual(market_error(session.handle_request(0x37DE,raw)),0,fixture.case.events[-2:])
        self.assertEqual(mall.store.state,expected)
        saved = mall.store.path.read_bytes()
        self.assertEqual(market_error(session.handle_request(0x37DE,raw)),0)
        self.unchanged(mall,expected,saved)
        return raw

    def fashion_action(self,fixture,session,mall,action,body):
        fixture.tick += 1
        raw = wardrobe_request(fixture.actor,action,body,fixture.tick)
        replies = session.handle_request(0x48A,raw)
        ack = next(p for p in replies if int.from_bytes(p[4:8],'big')==0x48B and p[16]==action)
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0,fixture.case.events[-2:])
        return ack

    def consume_appearance(self,fixture,session,mall):
        normals = [i for i in mall.store.state.items if type(i) is NormalItem and i.template_id not in RESERVED]
        while normals:
            item = normals[0]; fixture.mono[0] += 1
            fixture.use(session,mall,item.template_id)
            self.assertFalse(any(i.guid==item.guid for i in mall.store.state.items))
            normals = [i for i in mall.store.state.items if type(i) is NormalItem and i.template_id not in RESERVED]
        gear = [i for i in mall.store.state.items if type(i) is EquipmentItem]
        self.assertTrue(gear)
        self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',0,910))
        ids,projected = [0]*35,{}
        for item in gear:
            ack = self.fashion_action(fixture,session,mall,1,struct.pack('>BHi',2,item.position,911))
            fid = struct.unpack_from('>i',ack,17)[0]
            row = session.fashion.definitions[fid]; slot = row['allowed_set_slots'][0]
            ids[slot] = fid; projected[16+slot] = item.template_id
            self.assertEqual(mall.store.state.fashion_owned[fid],0)
            self.assertFalse(any(i.guid==item.guid for i in mall.store.state.items))
        self.fashion_action(fixture,session,mall,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',912))
        self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',1,913))
        projection = project_role_fashion(mall.store.state,now=fixture.wall[0])['equipment']
        self.assertEqual({slot:projection[slot] for slot in projected},projected)

    def test_all8_sources_both_flags_credit_and_spend_actual_vouchers_then_full_cold(self):
        fixture,session,mall,base = self.fixture()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                with self.subTest(source=box,flags=flags):
                    self.source(fixture,session,mall,base,box,flags)
                    counts = totals(mall.store.state)
                    expected = Counter({g['template_id']:g['count'] for g in self.baseline['expected_rules'][str(box)]['grants']})
                    self.assertEqual(counts,expected)
                    child = next(tid for tid in counts if tid in self.baseline['child_ids'])
                    fixture.mono[0] += 1; before = dict(mall.store.state.wallets)
                    fixture.use(session,mall,child)
                    self.assertEqual(mall.store.state.wallets['bound_points'],before.get('bound_points',0)+self.baseline['expected_rules'][str(child)]['wallet_grants'][0]['count'])
                    self.open_shop(fixture,session,4278)
                    for shelf,tid,currency,credit in ((16164,18010500,'bound_silver',5000000),(16165,18023000,'xiuwei',3000000)):
                        self.exchange(fixture,session,mall,4278,shelf,failure=True)
                        balance = mall.store.state.wallets[currency]; fixture.mono[0] += 1
                        fixture.use(session,mall,tid)
                        self.assertEqual(mall.store.state.wallets[currency],balance+credit)
                    for coupon,shop,shelf in ((2491395,4391,41556),(2491396,4392,41710)):
                        if counts[coupon]:
                            self.open_shop(fixture,session,shop)
                            self.exchange(fixture,session,mall,shop,shelf,failure=True)
                            self.consume_appearance(fixture,session,mall)
                    session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_all172_original_appearance_shelves_three_bodies_actual_source_collect_and_wear(self):
        from native_weekly_calendar import WeeklyCalendar
        from native_daily_calendar import DailyCalendar
        from native_force_calendar import ForceCalendar
        from native_actor_activity import ActorActivity
        from native_force_quick import ForceQuick
        original_enter = self.enter
        def enter(fixture):
            with (patch('native_weekly_calendar.WeeklyCalendar',side_effect=lambda *a,**kw:WeeklyCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
                  patch('native_daily_calendar.DailyCalendar',side_effect=lambda *a,**kw:DailyCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
                  patch('native_force_calendar.ForceCalendar',side_effect=lambda *a,**kw:ForceCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
                  patch('native_actor_activity.ActorActivity',side_effect=lambda *a,**kw:ActorActivity(*a,clock=lambda:fixture.wall[0],**kw)),
                  patch('native_force_quick.ForceQuick',side_effect=lambda *a,**kw:ForceQuick(*a,clock=lambda:fixture.wall[0],**kw))):
                return original_enter(fixture)
        self.enter = enter
        self.addCleanup(setattr,self,'enter',original_enter)
        seen = set()
        for gender in range(3):
            fixture,session,mall,base = self.fixture(gender)
            for shop in (4391,4392):
                self.open_shop(fixture,session,shop)
                ids = self.market_catalog['shops'][str(shop)]['shelf_ids']
                self.assertEqual([s.shelf_id for s in session.market.stocks(shop)],ids)
                for shelf in ids:
                    with self.subTest(gender=gender,shop=shop,shelf=shelf):
                        self.source(fixture,session,mall,base)
                        if gender==0 and shelf==41677:
                            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                            self.assertLess(market_error(session.handle_request(0x37DE,self.market_raw(fixture,shop,shelf))),0)
                            self.unchanged(mall,before,saved)
                            continue
                        self.exchange(fixture,session,mall,shop,shelf)
                        self.consume_appearance(fixture,session,mall)
                        seen.add((gender,shelf))
                session,mall = self.cold(fixture,session,mall)
            session.close()
        self.assertEqual(len(seen),515)

    def test_all21_weekly_voucher_shelves_exact_costs_binding_and_original_limits(self):
        fixture,session,mall,base = self.fixture()
        self.open_shop(fixture,session,4278)
        ids = [int(k) for k,v in self.market_catalog['shelves'].items() if v['shop_ids']==[4278]]
        self.assertEqual(len(ids),21)
        for shelf in ids:
            with self.subTest(shelf=shelf):
                self.open_shop(fixture,session,4278)
                self.source(fixture,session,mall,base)
                row = self.market_catalog['shelves'][str(shelf)]
                offer = session.market.offers[shelf]
                self.assertEqual((offer.template_id,offer.currency,offer.unit_price,offer.flags,offer.purchase_limit),
                    (row['item_id'],'item.3000383',row['costs'][0]['cost_param1'],1,row['source']['personal_limit'] or None))
                self.exchange(fixture,session,mall,4278,shelf,failure=True)
                self.assertEqual(totals(mall.store.state)[row['item_id']],row['quantity_per_unit'])
                self.assertEqual(totals(mall.store.state)[3000383],388-row['costs'][0]['cost_param1'])
                if row['source']['personal_limit']:
                    self.assertEqual(next(r for r in session.market.limit_rows() if r['shelf_id']==shelf)['bought'],1)
                session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_week_month_permanent_limits_exact_reset_minutes_and_cold_receipts(self):
        from native_weekly_calendar import WeeklyCalendar
        from native_daily_calendar import DailyCalendar
        from native_force_calendar import ForceCalendar
        from native_actor_activity import ActorActivity
        from native_force_quick import ForceQuick
        original_enter = self.enter
        def enter(fixture):
            with (patch('native_weekly_calendar.WeeklyCalendar',side_effect=lambda *a,**kw:WeeklyCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
                  patch('native_daily_calendar.DailyCalendar',side_effect=lambda *a,**kw:DailyCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
                  patch('native_force_calendar.ForceCalendar',side_effect=lambda *a,**kw:ForceCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
                  patch('native_actor_activity.ActorActivity',side_effect=lambda *a,**kw:ActorActivity(*a,clock=lambda:fixture.wall[0],**kw)),
                  patch('native_force_quick.ForceQuick',side_effect=lambda *a,**kw:ForceQuick(*a,clock=lambda:fixture.wall[0],**kw))):
                return original_enter(fixture)
        periods = {3:('2026-12-07 00:01:00','2026-12-14 00:01:00'),
                   4:('2026-12-01 00:01:00','2027-01-01 00:01:00'),0:(None,None)}
        cases = [(int(key),*periods[row['source']['refresh_mode']]) for key,row in self.market_catalog['shelves'].items()
                 if row['shop_ids']==[4278] and row['source']['personal_limit']]
        self.assertEqual(len(cases),18)
        with patch.object(self,'enter',side_effect=enter):
            for shelf,start,end in cases:
                with self.subTest(shelf=shelf):
                    fixture,session,mall,_ = self.fixture()
                    stamp = lambda v: datetime.strptime(v,'%Y-%m-%d %H:%M:%S').replace(tzinfo=LOCAL_TIME).timestamp()
                    fixture.wall[0] = stamp(start)+10 if start else stamp('2026-12-02 12:00:00')
                    session.close(); session,mall = self.enter(fixture)
                    base = deepcopy(mall.store.state)
                    self.open_shop(fixture,session,4278)
                    row = self.market_catalog['shelves'][str(shelf)]; limit = row['source']['personal_limit']
                    required = row['costs'][0]['cost_param1']*(limit+1)
                    self.source(fixture,session,mall,base,count=(required+387)//388)
                    self.exchange(fixture,session,mall,4278,shelf,limit)
                    self.assertEqual(next(r for r in session.market.limit_rows() if r['shelf_id']==shelf)['refresh'],int(stamp(end)) if end else 0)
                    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    reject = self.market_raw(fixture,4278,shelf)
                    self.assertLess(market_error(session.handle_request(0x37DE,reject)),0)
                    self.unchanged(mall,before,saved)
                    session,mall = self.cold(fixture,session,mall); self.open_shop(fixture,session,4278)
                    if end:
                        fixture.wall[0] = stamp(end)-1
                        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                        self.assertLess(market_error(session.handle_request(0x37DE,self.market_raw(fixture,4278,shelf))),0)
                        self.unchanged(mall,before,saved)
                        fixture.wall[0] += 1
                        self.assertEqual(next(r for r in session.market.limit_rows() if r['shelf_id']==shelf)['bought'],0)
                        self.exchange(fixture,session,mall,4278,shelf)
                    else:
                        fixture.wall[0] += 40*86400
                        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                        self.assertLess(market_error(session.handle_request(0x37DE,self.market_raw(fixture,4278,shelf))),0)
                        self.unchanged(mall,before,saved)
                    session.close()

    def test_actual_bound_coupons_precede_explicit_preexisting_unbound_stacks(self):
        fixture,session,mall,base = self.fixture()
        for coin,shop,shelf in ((2491395,4391,41556),(2491396,4392,41710),(3000383,4278,16164)):
            with self.subTest(material=coin):
                self.source(fixture,session,mall,base)
                self.open_shop(fixture,session,shop)
                state = deepcopy(mall.store.state)
                first = next(i for i in state.items if i.position==0)
                position = next(p for p in range(state.bag_slots) if p not in {i.position for i in state.items})
                state.items[state.items.index(first)] = replace(first,position=position)
                unbound = NormalItem(coin,mall.store.allocate_guid(state,mall.store.inventory_guids(state)),7,0,flags=0)
                state.items.append(unbound)
                mall.store._commit(state); mall._restore()
                self.exchange(fixture,session,mall,shop,shelf,failure=True)
                self.assertIn(unbound,mall.store.state.items)
                session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_unopened_wrong_coupon_shortage_full_bag_gender_and_level_reject_atomically(self):
        fixture,session,mall,base = self.fixture()
        self.source(fixture,session,mall,base)
        for shop,shelf in ((4391,41556),(4392,41710),(4278,16173)):
            raw = self.market_raw(fixture,shop,shelf); before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(market_error(session.handle_request(0x37DE,raw)),0)
            self.unchanged(mall,before,saved); self.open_shop(fixture,session,shop)
        for label,shop,shelf in (('wrong',4391,41556),('shortage',4392,41710),('bag',4391,41556),('gender',4391,41677),('level',4278,16191)):
            self.source(fixture,session,mall,base)
            state = deepcopy(mall.store.state)
            if label=='wrong':
                state.items = [i for i in state.items if i.template_id!=2491395]
            elif label=='shortage':
                state.items = [i for i in state.items if i.template_id!=2491396]
            elif label=='bag':
                occupied = {i.position for i in state.items}
                for pos in range(state.bag_slots):
                    if pos not in occupied:
                        state.items.append(NormalItem(2002018,mall.store.allocate_guid(state,mall.store.inventory_guids(state)),9999,pos,flags=1))
                coin = next(i for i in state.items if i.template_id==2491395)
                state.items[state.items.index(coin)] = replace(coin,count=2)
            if label=='level':
                session.market.role = dict(session.market.role,level=100)
            mall.store._commit(state); mall._restore()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(market_error(session.handle_request(0x37DE,self.market_raw(fixture,shop,shelf))),0)
            self.unchanged(mall,before,saved)
        session.close()
