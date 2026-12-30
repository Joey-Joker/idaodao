from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock,call,patch

from achievement_events import record_changes,record_child_skill
from gift_catalog import load_catalog
from gm_core import execute
from native_mall_catalog import MallCatalog
from gift_cached_random_rules import draw_cached
from static import test_phase114_batch as common
from static import test_phase116_batch as previous
from static import test_phase104_victory_periodic_market as training
from static import test_phase113_batch as vouchers
from static import test_phase57_craft_bundles as crafting
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
GROUP=tuple(range(3000336,3000343))
DAY=86400
original_expected=common.expected_gift

@cache
def resources():return json.loads((OUT/'phase117_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

def expected_gift(m,g,rule,item,raw,batch,grants,wallets):
    if 'xiuwei' in rule:wallets=[*wallets,dict(currency='xiuwei',count=rule['xiuwei'])]
    expected=original_expected(m,g,rule,item,raw,batch,grants,wallets)
    if item.template_id in GROUP:
        expected.gift_ready_at.update({tid:g.clock()+DAY for tid in GROUP})
    return expected


class BatchRules(unittest.TestCase):
    connect=common.BatchRules.connect
    test_all21_sources_both_flags_atomic_retry_hot_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_all21_levels_batch_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    def test_all_random_weight_ends_and_probability_boundaries(self):
        checks=0
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge)
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1) for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(n) for n in sizes]);checks+=1
                    n,d=group['probability']['numerator'],group['probability']['denominator']
                    if n<d:
                        for hit,ticket in [(True,0),(True,n-1),(False,n),(False,d-1)]:
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),hit=hit)
                            preceding=[g for pidx,p in enumerate(rule.get('cached_pools',[])) for gidx,g in enumerate(p['groups']) if (pidx,gidx)<(pi,gi) and g['probability']['numerator']]
                            position=sum(g['rounds']+int(g['probability']['numerator']<g['probability']['denominator'])for g in preceding);tickets[position]=ticket
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1) for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(v) for v in sizes]);checks+=1
        self.assertGreater(checks,120)
    def test_all_random_branches_both_flags_and_separate_wallet_caps(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for flags in (0,1):
                            mall,gifts,_=self.connect(tid,flags=flags,label=f'branch-{tid}-{pi}-{gi}-{ci}-{flags}')
                            raw=request(slot=7,actor=mall.actor,indices=(),amounts=())
                            grants,wallets,tickets,sizes,_=common.plan(rule,selected=(pi,gi),index=ci)
                            expected=common.expected_gift(mall,gifts,rule,mall.store.state.items[0],raw,1,grants,wallets)
                            gifts.randbelow=Mock(side_effect=tickets)
                            self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0,self.events[-2:])
                            self.assertEqual(mall.store.state,expected)
                            self.assertEqual(gifts.randbelow.call_args_list,[call(n) for n in sizes])
            for capacity in rule.get('wallet_capacity_checks',[]):
                currency=capacity['currency'];credit=next(g['count']for g in rule['wallet_grants']if g['currency']==currency)
                cap=capacity['maximum']
                for over in (0,1):
                    mall,gifts,_=self.connect(tid,label=f'cap-{tid}-{currency}-{over}')
                    draft=deepcopy(mall.store.state);draft.wallets[currency]=cap-credit+over
                    mall.store._commit(draft);mall._restore();saved=mall.store.path.read_bytes()
                    _,_,tickets,_,_=common.plan(rule);gifts.randbelow=Mock(side_effect=tickets)
                    code=result(gifts.handle_request(0x3e80,request(slot=7,actor=mall.actor,indices=(),amounts=())))
                    if over:
                        self.assertLess(code,0);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((code,mall.store.state.wallets[currency]),(0,cap))
    test_strict_scripts_conditions_unknown_controls_stay_rejected=previous.BatchRules.test_strict_original_scripts_pool_controls_and_unrelated_rejections

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources()
        cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])

    def setUp(self):
        common.BatchRules.setUp(self)
        self.addCleanup(patch.stopall)
        patch.object(common,'expected_gift',expected_gift).start()

    def test_exact21_definitions70_records3914_prior_rules_and_original_shared_group(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3935,2522))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual((len(b['expected_rules']),len(b['original_rows'])),(21,70))
        for key,rule in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],rule,key)
        for key,digest in b['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        self.assertTrue(all(len(v['row'])==233 for v in b['original_rows'].values()))
        for tid in GROUP:
            row=b['original_rows'][str(tid)]['row']
            self.assertEqual(row['nGCDGroupIDArray'],[1176257536])
            self.assertEqual(row['fGCDLengthArray'],[86400000.0])
        from gift_cooldowns import SHARED_SOURCES
        self.assertEqual({k:v for k,v in SHARED_SOURCES.items() if k in GROUP},{k:GROUP for k in GROUP})

    def test_fixed_scripts_wallet_metadata_and_rejected_unknown_calls(self):
        from gift_simple_rules import compile_simple
        from money_protocol import build_money_sync
        rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        bindings={int(k):v['policy']['binding'] for k,v in self.baseline['original_rows'].items()}
        limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
        for tid in self.baseline['fixed_source_ids']:
            rule=self.rules['items'][str(tid)];row=rows[str(tid)]
            for change in (dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition='return IsVIP()')):
                with self.assertRaises(ValueError):compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
            m,g,_=self.connect(tid,label=f'money-{tid}')
            m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
            wire=bytearray(m.money())
            for grant in rule.get('wallet_grants',[]):
                offset={'silver':20,'bound_silver':28}[grant['currency']]
                struct.pack_into('>Q',wire,offset,m.store.state.wallets.get(grant['currency'],0)+grant['count'])
            replies=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
            self.assertEqual(result(replies),0);self.assertIn(bytes(wire),replies)


class BatchSessions(unittest.TestCase):
    make_fixture=previous.BatchSessions.make_fixture
    enter=previous.BatchSessions.enter
    packet=previous.BatchSessions.packet
    cold=previous.BatchSessions.cold
    advance=previous.BatchSessions.advance
    unchanged=previous.BatchSessions.unchanged
    replay=previous.BatchSessions.replay
    stock=previous.BatchSessions.stock
    material=previous.BatchSessions.material
    skill_raw=previous.BatchSessions.skill_raw
    skill_error=previous.BatchSessions.skill_error
    child=training.VictoryConsumerSessions.child
    consume=previous.BatchSessions.consume
    craft_request=crafting.CraftBundleSessionTests.craft_request
    sell=vouchers.BatchSessions.sell
    buy_pages=vouchers.BatchSessions.buy_pages
    exchange=vouchers.BatchSessions.exchange
    use_token=previous.BatchSessions.use_token
    use_request=previous.BatchSessions.use_request
    recover_receipt=previous.BatchSessions.recover_receipt
    affix_plan=previous.BatchSessions.affix_plan
    assert_plan=previous.BatchSessions.assert_plan
    ack=previous.BatchSessions.ack
    error=previous.BatchSessions.error
    draw=previous.BatchSessions.draw
    confirm=previous.BatchSessions.confirm
    shenbing=previous.BatchSessions.shenbing
    refine=previous.shenbing.TigerRebateSessions.refine

    @classmethod
    def setUpClass(cls):
        cls.baseline,cls.rules,cls.mall_catalog=resources()
        old=json.loads((OUT/'phase99_affix_fashion_bundles_baseline_20261202.json').read_bytes())
        cls.baseline=dict(cls.baseline,original_affix_zero_ticket_target=old['original_affix_zero_ticket_target'])

    def source(self,f,s,m,tid,flags,**kw):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1170000000+f.tick:032x}')
        return self.gift(f,s,m,tid,**kw)

    def gift(self,f,s,m,tid,*,count=1,selected=None,index=0,choice=None,hit=True,failure=False,advance=True):
        item=next(i for i in m.store.state.items if i.template_id==tid);rule=self.rules['items'][str(tid)]
        if advance:self.advance(f)
        f.tick+=1;raw=request(tick=f.tick,slot=item.position,batch=count,actor=f.actor,indices=()if choice is None else(choice,),amounts=()if choice is None else(count,))
        grants,wallets,tickets,sizes,_=common.plan(dict(rule,grants=rule.get('grants',[])),selected=selected,index=index,hit=hit)
        if choice is not None:grants=rule['choices'][choice]['grants']
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        expected=expected_gift(m,s.gifts,rule,item,raw,count,grants,wallets)
        if 'child_skill' in rule:
            definition=rule['child_skill'][str(f.role['career'])]if isinstance(rule['child_skill'],dict)else rule
            skill=definition['child_skill'];expected.children['skills']['entries'].append([skill,0,0])
            expected.children['skills']['collect_value']+=definition['child_skill_collection']
            record_child_skill(expected,skill);record_changes(before,expected,m.store);_,expected.powers=s.prepare_identity_profile(expected)
        if failure:
            with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)):
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase117 gift'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        rng=Mock(side_effect=tickets)
        with patch.object(s.gifts,'randbelow',rng):self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:])
        self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('phase117 replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,expected,saved);return s.gifts.nonce,raw

    def test_seven_daily_stages_both_flags_exact_shared_boundary_atomicity_and_cold(self):
        from achievement_state import record_login
        from dataclasses import fields
        from vitality_state import advance as vitality_advance
        from identity_vitality_policy import player_schedule
        import daily_calendar_state,force_calendar_state
        daily_catalog=json.loads((ROOT/'static/calendar/resources_daily_catalog.json').read_bytes())
        def cold_day(f,s,m):
            expected=deepcopy(m.store.state);record_login(expected,f.wall[0])
            daily_calendar_state.prepare(expected,f.role['level'],f.wall[0],daily_catalog)
            force_calendar_state.prepare(expected,m.actor,f.role['level'],f.wall[0])
            if s.calendar.weekly.available():s.calendar.weekly.prepare(expected)
            s.calendar.force_quick.prepare(expected)
            s.calendar.story.prepare(expected);s.calendar.force_quick.sailing.prepare(expected)
            expected.identity['vitality']=vitality_advance(expected.identity['vitality'],int(f.wall[0]),player_schedule(expected,s.identity._base_schedule))
            expected.items.sort(key=lambda i:i.position);expected.equipped.sort(key=lambda i:i.position)
            expected.gift_ready_at={tid:end for tid,end in expected.gift_ready_at.items()if end>f.mono[0]}
            expected.ready_at={tid:end for tid,end in expected.ready_at.items()if end>f.mono[0]}
            s.close();s,m=self.enter(f)
            differences={field.name:dict(actual=getattr(m.store.state,field.name),expected=getattr(expected,field.name))for field in fields(expected)if field.compare and getattr(m.store.state,field.name)!=getattr(expected,field.name)}
            self.assertEqual(differences,{})
            return s,m
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[self.source(f,s,m,GROUP[0],flags,advance=False,failure=True)]
            for tid in GROUP[1:]:
                deadline=m.store.state.gift_ready_at[tid]
                self.assertEqual(m.store.state.gift_ready_at,{k:deadline for k in GROUP})
                s,m=cold_day(f,s,m)
                elapsed=deadline-f.mono[0]-.001;f.wall[0]+=elapsed;f.mono[0]+=elapsed
                item=next(i for i in m.store.state.items if i.template_id==tid);f.tick+=1
                raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
                f.wall[0]+=.001;f.mono[0]=deadline
                history.append(self.gift(f,s,m,tid,advance=False,failure=True))
            self.assertEqual(m.store.state.wallets['bound_silver'],2800000)
            self.assertEqual([self.stock(m,k)for k in GROUP],[0]*7)
            self.assertEqual([self.stock(m,k)for k in (1801434,10701029,450041001,2490908,450011002,450011001,1082001)],[1]*7)
            s,m=cold_day(f,s,m);self.replay(s,m,history);s.close()

    def test_pooled_six_child_sources_all_book_grades_learning_training_and_cold(self):
        import child_adoption,child_care
        for flags in (0,1):
            f,s,m,_=self.make_fixture();draft=deepcopy(m.store.state)
            owner=child_adoption.new_child(dict(name='批量礼包验收',nickname='师兄',trend=3,powers=[6,9]),slot=1,rid=0x100000020117,now=int(f.wall[0]),career=5)
            draft.children['children']=[owner];child_care.settle(draft.children,int(f.wall[0]))
            # 金色心法预学仅为修炼前置；训练残页使用本批礼包实际奖励。
            draft.children['skills']['entries']=[[40101,0,0]];draft.children['skills']['collect_value']=self.rules['items']['1083401']['child_skill_collection']
            m.store._commit(draft);m._restore();history=[]
            for source,index in ((1090142,0),(1090143,1),(1090144,2),(1090145,3),(1090148,4)):
                history.append(self.source(f,s,m,source,flags,selected=(0,0),index=index))
                history.append(self.gift(f,s,m,1083201+index,failure=index==0))
            history.append(self.source(f,s,m,1090148,flags,selected=(0,0),index=5))
            for index,book in ((0,1083301),(4,1090132)):
                history.append(self.source(f,s,m,1090149,flags,selected=(0,0),index=index));history.append(self.gift(f,s,m,book,failure=True))
            history.append(self.source(f,s,m,1090149,flags,selected=(0,0),index=5))
            history.append(self.source(f,s,m,1090150,flags));history.append(self.gift(f,s,m,1090153));history.append(self.gift(f,s,m,1083005))
            self.assertTrue({20101,20201,20301,20401,20501,30101,10701,40101} <= {r[0]for r in m.store.state.children['skills']['entries']})
            training_receipts=[self.child(f,s,m,20101,failure=True),self.consume(f,s,m,40101)]
            s,m=self.cold(f,s,m);self.replay(s,m,history);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for mid,raw in training_receipts:self.assertEqual(self.skill_error(s.handle_request(mid,raw),mid),0)
            self.unchanged(m,before,saved);s.close()

    def test_pooled_papers_two_duplicate_xiuwei_groups_and_original_craft(self):
        from identity_craft_catalog import catalog
        from collections import Counter
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[self.source(f,s,m,k,flags)for k in (1000710,1000711)]
            self.assertEqual((self.stock(m,40103052),self.stock(m,18010010)),(15,12))
            history.append(self.gift(f,s,m,18010010,count=12,failure=True))
            self.assertEqual(m.store.state.wallets['bound_silver'],1200000)
            c=catalog();materials=c.material_requirements(1001);self.assertEqual(materials,[dict(template_id=40103052,amount=1)])
            draft=deepcopy(m.store.state);recipes=draft.identity['craft']['skills']['1']['recipes']
            if 1001 not in recipes:recipes.append(1001)
            m.store._commit(draft);m._restore();raw=self.craft_request(f,m,1001,materials)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(s.identity.rng,'randrange',return_value=0):
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase117 craft')):
                    with self.assertRaises(OSError):s.handle_request(0x45cf,raw)
            self.unchanged(m,before,saved)
            with patch.object(s.identity.rng,'randrange',return_value=0)as rng:replies=s.handle_request(0x45cf,raw)
            ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x45d0);self.assertEqual(struct.unpack_from('>i',ack,16)[0],0)
            rng.assert_called_once_with(100);expected=Counter({i.template_id:0 for i in before.items})
            for i in before.items:expected[i.template_id]+=i.count
            expected[40103052]-=1;expected[40102101]+=1
            actual=Counter()
            for i in m.store.state.items:actual[i.template_id]+=i.count
            self.assertEqual(actual,+expected);self.assertEqual(m.store.state.wallets,before.wallets)
            self.assertEqual(m.store.state.identity['craft']['completed']['1001'],1)
            after,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(s.identity.rng,'randrange',side_effect=AssertionError('craft replay drew')):s.handle_request(0x45cf,raw)
            self.unchanged(m,after,saved);s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()

    def test_pooled_mixed_fixed_sources_actual_growth_voucher_shop_family_and_both_refines(self):
        from static import test_npc_shops as shops
        shops.ShopTests.setUpClass()
        for flags in (0,1):
            f,s,m,_=self.make_fixture(family=True)
            # 两张既有白卡及神兵初始状态是消费前置。材料来自下列新礼包。
            for tid in (500010020,500010070):execute(m,dict(action='grant',template_id=tid,count=1,bound=0),f'{tid:032x}')
            draft=deepcopy(m.store.state);draft.shenbing['rows'][1]=dict(level=0,zhiliao={},zhuhun=0);draft.wallets['shenbing_soul']=10000;m.store._commit(draft);m._restore()
            history=[self.source(f,s,m,tid,flags)for tid in (1001370,2490324,2490700,2490892)]
            history.append(self.gift(f,s,m,2490701));history.append(self.source(f,s,m,2490155,flags))
            for tid in (150021,2490057,1000725,2490756,2490698):history.append(self.gift(f,s,m,tid))
            for tid in (10701020,10701024,10701027):
                for action in ('jinggong','zhuomo'):self.material(f,s,m,next(i for i in m.store.state.items if i.template_id==tid),action)
            points=m.store.state.wallets['bound_points'];self.sell(f,s,m,9554001,315);self.assertEqual(m.store.state.wallets['bound_points'],points+315)
            self.buy_pages(f,s,m,1)
            self.advance(f);token=next(i for i in m.store.state.items if i.template_id==3000008);self.use_token(f,s,m,token,token.count,failure=True)
            pending,_,_=self.draw(f,s,m,failure=True);self.confirm(f,s,m,pending,failure=True);self.refine(f,s,m,failure=True)
            self.shenbing(f,s,m,dict(action='activate_zhiliao',value=101),failure=True)
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()
