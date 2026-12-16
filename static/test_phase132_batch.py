from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import patch
from achievement_events import record,record_changes
from gift_catalog import load_catalog
from gift_simple_rules import compile_simple
from gm_core import execute
from native_mall_catalog import MallCatalog
from native_partners import NativePartners
from native_purchase_store import PurchaseStore
import native_partner_catalog as partners
import partner_protocol as wire
from static import test_phase131_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
def code(packets):return int.from_bytes(next(p for p in packets if int.from_bytes(p[4:8],'big')==wire.FORGE_RSP)[12:16],'big',signed=True)
def forge_raw(actor,recipe,tick,unbound=0):return struct.pack('>IIQQI',38,wire.FORGE_REQ,tick,actor,wire.FORGE_REQ)+struct.pack('>BiiB',1,recipe,1,unbound)

class BatchRules(unittest.TestCase):
    setUp=previous.BatchRules.setUp
    connect=previous.BatchRules.connect
    test_all28_both_flags_default_single99_full_state_rollback_hot_cold=previous.BatchRules.test_all_sources_both_flags_default_single_max_full_state_rollback_hot_cold
    test_all28_levels_batch_capacity_and_exact_cooldown=previous.BatchRules.test_all_levels_batches_capacity_and_exact_cooldown_boundaries
    @classmethod
    def setUpClass(cls):cls.baseline=read(OUT/'phase132_batch_baseline_20261203.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()

    def test_exact28_original_scripts56_records26_recipes_and4341_unchanged_rules(self):
        b=self.baseline;self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4369,2099));self.assertEqual(len(b['original_rows']),56)
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']));self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r);self.assertEqual((r['batch_max'],r['binding']),(99,2));self.assertEqual(r['script'],b['original_rows'][k]['row']['OtherEffect'])
        for k,v in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),v,k)
        for k,v in b['original_rows'].items():self.assertEqual(len(v['row']),233);self.assertFalse(v['policy']['count_limit_id'])
        self.assertEqual(len(b['original_partner_recipes']),26)
        for k,v in b['original_partner_recipes'].items():self.assertEqual(partners.equipment()[int(k)],v)

    def test_numeric1_is_scoped_to_exact_bind_get_original_and_unknown_scripts_reject(self):
        rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json');bindings={int(k):v['binding']for k,v in pol.items()}
        for tid in self.baseline['candidate_ids']:
            row=rows[str(tid)];self.assertEqual(compile_simple(row,self.mall_catalog.items,bindings),self.rules['items'][str(tid)])
            for flag in(0,1):
                with self.assertRaisesRegex(ValueError,'must bind on acquisition'):compile_simple(row,self.mall_catalog.items,bindings|{tid:flag})
            for change in(dict(other_effect=row['other_effect']+'UnknownCall()'),dict(other_effect=row['other_effect'].replace(', 1)',', 0)')),dict(condition='return UnknownCondition()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()')):
                with self.assertRaises(ValueError):compile_simple(dict(row,**change),self.mall_catalog.items,bindings)
            with self.assertRaises(ValueError):compile_simple(dict(row,id=2002018),self.mall_catalog.items,bindings)

    def test_all26_directed_forges_both_flags_use_only28_actual_parent_rewards(self):
        b=self.baseline;reverse={r['grants'][0]['template_id']:int(k)for k,r in b['expected_rules'].items()};recipes=b['original_partner_recipes'];used=set()
        for flags in(0,1):
            m,g,role=self.connect(reverse[3332036],flags=flags,count=520,label=f'forge-{flags}');m.store.policies=self.mall_catalog.policies;m.catalog=self.mall_catalog;tick=10;openings=[]
            def opening(tid,quantity):
                nonlocal tick
                while quantity:
                    batch=min(99,quantity);tick+=1;self.mono[0]+=1;item=next(i for i in m.store.state.items if i.template_id==tid);r=self.rules['items'][str(tid)];raw=request(tick=tick,slot=item.position,batch=batch,actor=m.actor,indices=(),amounts=());before=deepcopy(m.store.state);grants,wallets,_,_,_=previous.planned(r,batch);want=previous.expected(m,g,r,item,raw,batch,grants,wallets)
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);openings.append(raw);quantity-=batch
            opening(reverse[3332036],520);execute(m,dict(action='grant',template_id=reverse[3332169],count=520,bound=flags),f'{132000+flags:032x}');opening(reverse[3332169],520)
            for row in recipes.values():
                parent=reverse[int(row['nForgePaperItemId'])];tick+=1;execute(m,dict(action='grant',template_id=parent,count=1,bound=flags),f'{132000000+tick:032x}');opening(parent,1)
            self.assertEqual(Counter({i.template_id:i.count for i in m.store.state.items}),Counter({3332036:520,3332169:520,**{int(r['nForgePaperItemId']):1 for r in recipes.values()}}));self.assertTrue(all(i.flags&1 for i in m.store.state.items));service=NativePartners(m,role,lambda *a,**kw:None);history=[]
            for key,row in recipes.items():
                tid=int(key);tick+=1;raw=forge_raw(m.actor,tid,tick);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();tick+=1
                self.assertLess(code(service.handle_request(wire.FORGE_REQ,forge_raw(m.actor,tid,tick,1))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase132 forge'))as failed:self.assertLess(code(service.handle_request(wire.FORGE_REQ,raw)),0)
                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));want=deepcopy(before)
                for material,quantity in ((int(row['nForgePaperItemId']),1),(int(row['nForgeMaterialItemId']),int(row['nForgeMaterialItemNum']))):
                    item=next(i for i in want.items if i.template_id==material);want.items.remove(item)
                    if item.count>quantity:want.items.append(replace(item,count=item.count-quantity))
                eid=max((i['id']for i in want.partners['equipment']),default=0)+1;quality=('PEQ_LAN','PEQ_ZI','PEQ_CHENG').index(row['eQuality'])+1;slot=('PEP_WEAPON','PEP_DEFENCE','PEP_ACCESSORY','PEP_BOX').index(row['ePos'])
                want.partners['equipment'].append(dict(id=eid,template_id=tid,partner_id=0,slot=slot,quality=quality))
                if quality>1:record(want,362,(quality-1,))
                want.partners['operations'][sha256(raw).hexdigest()]=dict(action='forge',partner_id=0,result=dict(equipment_ids=[eid],equipment_templates=[tid]));record_changes(before,want,m.store)
                with patch('partner_gameplay.randbelow',side_effect=AssertionError('directed forge must not draw')):self.assertEqual(code(service.handle_request(wire.FORGE_REQ,raw)),0,self.events[-3:])
                self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes();self.assertEqual(code(service.handle_request(wire.FORGE_REQ,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));history.append(raw);used.add(key)
            self.assertFalse(m.store.state.items);self.assertEqual(len(m.store.state.partners['equipment']),26);want,saved=deepcopy(m.store.state),m.store.path.read_bytes();m.store=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0]);m._restore();self.assertEqual(m.store.state,want);service=NativePartners(m,role,lambda *a,**kw:None)
            for raw in history:self.assertEqual(code(service.handle_request(wire.FORGE_REQ,raw)),0)
            for raw in openings:self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
        self.assertEqual(used,set(recipes))

class BatchSessions(unittest.TestCase):
    make_fixture=previous.BatchSessions.make_fixture
    enter=previous.BatchSessions.enter
    packet=previous.BatchSessions.packet
    cold=previous.BatchSessions.cold
    advance=previous.BatchSessions.advance
    unchanged=previous.BatchSessions.unchanged
    replay=previous.BatchSessions.replay
    source=previous.BatchSessions.source
    gift=previous.BatchSessions.gift
    @classmethod
    def setUpClass(cls):cls.baseline=read(OUT/'phase132_batch_baseline_20261203.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()

    def test_two_seasons_real_session_route_forge_failure_retry_and_cold_receipts(self):
        reverse={r['grants'][0]['template_id']:int(k)for k,r in self.baseline['expected_rules'].items()}
        for flags,season in((0,'1'),(1,'2')):
            row=next(r for r in self.baseline['original_partner_recipes'].values()if r['nSeason']==season);paper,material=int(row['nForgePaperItemId']),int(row['nForgeMaterialItemId']);f,s,m,_=self.make_fixture()
            try:
                f.tick+=1;execute(m,dict(action='grant',template_id=reverse[material],count=40,bound=flags),f'{1320000000+f.tick:032x}');history=[self.gift(f,s,m,reverse[material],count=40),self.source(f,s,m,reverse[paper],flags)];f.tick+=1;raw=forge_raw(m.actor,int(row['nId']),f.tick);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase132 session forge'))as failed:self.assertLess(code(s.handle_request(wire.FORGE_REQ,raw)),0)
                self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertEqual(code(s.handle_request(wire.FORGE_REQ,raw)),0,f.case.events[-3:]);self.assertEqual([i['template_id']for i in m.store.state.partners['equipment']],[int(row['nId'])]);self.assertFalse(any(i.template_id in(paper,material)for i in m.store.state.items));after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(code(s.handle_request(wire.FORGE_REQ,raw)),0);self.unchanged(m,after,saved)
                s,m=self.cold(f,s,m);self.replay(s,m,history);after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(code(s.handle_request(wire.FORGE_REQ,raw)),0);self.unchanged(m,after,saved)
            finally:s.close()
