from collections import Counter
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_literal_random_rules import compile_literal_random,LIFETIME,TABLE_DEFINITIONS
from gift_simple_rules import compile_simple
from gift_weighted_rules import draw_weighted
from gm_core import execute
from native_mall_catalog import MallCatalog
from static import test_phase114_batch as common
from static import test_phase131_batch as weighted
from static import test_phase134_batch as prior
from static import test_phase58_growth_bundles as growth
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
@cache
def resources():return read(OUT/'phase140_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_both_flags_default_single_full_state_rollback_retry_hot_cold=prior.BatchRules.test_all13_default_single_both_flags_full_state_rollback_hot_and_cold
    test_original_levels_batch_cooldown_full_bag_boundaries=prior.BatchRules.test_original_level_batch_cooldown_and_full_bag_atomic_boundaries
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_two_exact_additions36_original_records_all4478_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4480,2005))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual(len(b['original_rows']),36)
        binaries={p:(ROOT/p).read_bytes()for p in{v['source']for v in b['original_rows'].values()}}
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233);self.assertEqual(sha256(binaries[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        for k in('1002151','1001692','1001631','2410175','2410191'):self.assertIn(k,self.rules['unsupported'])

    def test_all_original_literal_draws_clipped_bounds_and_both_weight_edges(self):
        for k,spec in self.baseline['table_specs'].items():
            r=self.rules['items'][k];counts=Counter()
            for value in range(spec['size']):
                if k=='1002152':
                    row=next(v for v in spec['table']if v[2]<=value+1<=v[3]);counts[(row[1],row[4])]+=1
                else:counts[(spec['table'][value],1)]+=1
            draw,=r['weighted_draws']
            self.assertEqual(counts,Counter({(v['grants'][0]['template_id'],v['grants'][0]['count']):v['weight']for v in draw['choices']}))
            for index in range(len(draw['choices'])):
                for edge in(False,True):
                    grants,_,tickets,sizes,outcomes=weighted.planned(r,index=index,edge=edge);rng=Mock(side_effect=tickets)
                    self.assertEqual(draw_weighted(r,1,{},rng),(grants,outcomes));self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
        self.assertEqual([c['weight']for c in self.rules['items']['1002152']['weighted_draws'][0]['choices']],[50]*21+[49])
        self.assertEqual(self.baseline['table_specs']['10512054']['table'][-1],1080903)
        self.assertNotIn(1080903,{g['template_id']for g in reward_grants(self.rules['items']['10512054'])})

    def test_complete_script_binding_cost_skill_and_all_literal_lifetime_guards(self):
        b=self.baseline;pol={k:v['policy']for k,v in b['original_rows'].items()};rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        audit=dict(item_policies=pol,money_limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'])
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            def compile_rule(row=row,local=audit):return compile_literal_random(row,self.mall_catalog.items,local,decoded_pools={})
            self.assertEqual(compile_rule(),self.rules['items'][str(tid)])
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()'),dict(skill=999),dict(batch_max=2)):
                with self.assertRaises(ValueError):compile_rule(dict(row,**change))
            bad=deepcopy(audit);bad['item_policies'][str(tid)]['binding']=1
            with self.assertRaises(ValueError):compile_rule(local=bad)
            literal_ids={str(tid)}|({str(v[1])for v in b['table_specs'][str(tid)]['table']}if tid==1002152 else set(map(str,b['table_specs'][str(tid)]['table'])))
            for key in literal_ids:
                for field in LIFETIME:
                    bad=deepcopy(audit);bad['item_policies'][key][field]=1
                    with self.assertRaises(ValueError):compile_rule(local=bad)
        with self.assertRaises(ValueError):compile_simple(dict(rows['1002152'],other_effect='AddGoods(1081001,1,1)'),self.mall_catalog.items,{int(k):v['binding']for k,v in pol.items()})
        self.assertEqual(set(TABLE_DEFINITIONS),{1002152,10512054})

class BatchSessions(unittest.TestCase):
    enter=prior.BatchSessions.enter
    packet=prior.BatchSessions.packet
    cold=prior.BatchSessions.cold
    advance=prior.BatchSessions.advance
    unchanged=prior.BatchSessions.unchanged
    replay=prior.BatchSessions.replay
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def make_fixture(self):return growth.GrowthBundleSessionTests.make_fixture(self)
    def grant(self,f,m,tid,count=1,flags=1):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=count,bound=flags),f'{14000000000000+f.tick:032x}')

    def shenbing(self,f,s,m,catalog,command,*,failure=False):
        from native_shenbing_catalog import REQUEST_MIDS
        from static.test_native_shenbing import req
        plan=catalog.quote(f.role,m.store.state.shenbing,command,f.wall[0]);supplements=[]
        for material in plan['materials']:
            short=material['count']-totals(m.store.state)[material['template_id']]
            if short>0:self.grant(f,m,material['template_id'],short);supplements.append(dict(template_id=material['template_id'],count=short))
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();f.tick+=1;mid=REQUEST_MIDS[command['action']];raw=req(mid,command['value'],tick=f.tick,actor=f.actor)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase140 material save'))as failed:
                with self.assertRaises(OSError):s.handle_request(mid,raw)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        packets=s.handle_request(mid,raw);ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==mid+1)
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0,f.case.events[-3:]);self.assertEqual(m.store.state.shenbing,plan['target'])
        expected=totals(before);expected.subtract({g['template_id']:g['count']for g in plan['materials']});self.assertEqual(totals(m.store.state),+expected)
        wallets=deepcopy(before.wallets);silver=plan['costs']['silver_total'];bound=min(silver,wallets['bound_silver']);wallets['bound_silver']-=bound;wallets['silver']-=silver-bound;wallets['shenbing_soul']-=plan['costs']['shenbing_soul'];self.assertEqual(m.store.state.wallets,wallets)
        want,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(mid,raw);self.unchanged(m,want,saved)
        return dict(command=command,materials=plan['materials'],costs=plan['costs'],supplemental_fixture_materials=supplements)

    def test_all33_actual_reward_materials_both_flags_original_costs_and_cold(self):
        from native_shenbing_catalog import ShenbingCatalog
        catalog=ShenbingCatalog();self.consumer_cases=[];seen=set()
        for flags in(0,1):
            f,s,m,base=self.make_fixture();base.wallets['shenbing_soul']=10000
            try:
                for tid in self.baseline['candidate_ids']:
                    choices=self.rules['items'][str(tid)]['weighted_draws'][0]['choices']
                    for index,choice in enumerate(choices):
                        m.store._commit(deepcopy(base));m._restore();material=choice['reward_id'];actions=[];matches=self.baseline['material_consumers'][str(material)]
                        row=next(v['row']for v in matches if (v['kind']=='chapter'and v['row']['m_nZhiliaoLevel']==1)or(v['kind']=='weapon'and v['row']['m_nShenbingLevel']==1))
                        if 'm_nZhiliaoId'in row:
                            zid=row['m_nZhiliaoId'];actions.append(self.shenbing(f,s,m,catalog,dict(action='activate_shenbing',value=catalog.parents[zid])))
                        else:
                            rows=[v['row']for v in matches if v['kind']=='weapon'and v['row']['m_nShenbingLevel']==1]
                            for target in rows[:choice['grants'][0]['count']]:actions.append(self.shenbing(f,s,m,catalog,dict(action='activate_shenbing',value=target['m_nShenbingId'])))
                        history=[prior.BatchSessions.gift(self,f,s,m,tid,index,flags)]
                        received=next(i for i in m.store.state.items if i.template_id==material);quantity=choice['grants'][0]['count'];self.assertEqual(received.count,quantity)
                        self.assertEqual(received.flags,1 if tid==1002152 else flags);gift_guid=received.guid
                        if 'm_nZhiliaoId'in row:
                            actions.append(self.shenbing(f,s,m,catalog,dict(action='activate_zhiliao',value=zid),failure=index==0))
                        else:
                            for target in rows[:quantity]:actions.append(self.shenbing(f,s,m,catalog,dict(action='levelup_shenbing',value=target['m_nShenbingId']),failure=target is rows[0]))
                        self.assertNotIn(gift_guid,{i.guid for i in m.store.state.items});self.assertEqual(totals(m.store.state)[material],0)
                        self.consumer_cases.append(dict(source=tid,source_flags=flags,material=material,gift_quantity=quantity,gift_flags=received.flags,actions=actions));seen.add((material,flags))
                        if index==len(choices)-1:
                            want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.shenbing,want.shenbing);self.assertEqual(m.store.state.wallets,want.wallets);self.assertEqual(totals(m.store.state),totals(want))
            finally:s.close()
        self.assertEqual(len(seen),66);self.assertEqual(len(self.consumer_cases),66)

if __name__=='__main__':unittest.main()
