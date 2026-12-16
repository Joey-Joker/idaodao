"""45种原绑定等价分支整批验收，角色文件只写系统Temp。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,re,unittest
from unittest.mock import Mock,patch
from gift_catalog import load_catalog,reward_grants
from gift_inventory_rules import resources,compile_original
from gift_simple_rules import compile_simple
from gift_cached_random_rules import LIFETIME
from native_item_lifetime import initial_fields,activate,rules as lifetime_rules
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer,PurchaseStore
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase172_equivalent_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=previous.BatchRules.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')
        cls.samples=cls.baseline['scenarios']

    def test_exact45_nonmall_delta_all5333_prior_rules_and89_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5378,1110))
        self.assertEqual(len(keys),45);self.assertEqual(b['outside_direct_mall_ids'],b['source_ids'])
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r,k)
        self.assertEqual((len(self.original['sources']),len(b['targets'])),(435,44))
        records=read(OUT/'original_records.json');self.assertEqual((len(records['records']),len(records['equipment_slices'])),(89,0))
        self.assertTrue(all(len(v['row'])==233 for v in records['records'].values()))
        self.assertEqual(set(records['records']),keys|set(b['targets']))
        self.assertFalse(b['pending_child_rewards']);self.assertFalse(b['affected_prior_rewards'])

    def test_all90_literal_branches_original_selector_extremes_and_bound_result(self):
        records=read(OUT/'original_records.json');count=0
        prefix=('local gl\r\ngl = 17861\r\nif LuaGetServerTopAvgRecord(0, 1, 1) < 20000 then\r\n'
            '    gl = 17861\r\nelseif LuaGetServerTopAvgRecord(0, 1, 1) < 36000 then\r\n'
            '    gl = LuaGetServerTopAvgRecord(0, 1, 1) * 0.893\r\nelse\r\n'
            '    gl = LuaGetServerTopAvgRecord(0, 1, 1) - 25000\r\n'
            '    gl = gl * 0.65\r\n    gl = gl + 25000\r\nend\r\ngl = gl - 1\r\n')
        call=re.compile(r'\s*AddGoods\(\s*(\d+)\s*,\s*(\d+)(\*GetItemBatchUseCount\(\))?\s*,\s*([12])\s*\)\s*')
        for key in map(str,self.baseline['source_ids']):
            raw=self.rows[key];rule=self.rules['items'][key];proof=self.original['sources'][key]['binding_equivalence']
            self.assertEqual(proof['header'],prefix);self.assertEqual(raw['other_effect'],records['records'][key]['row']['OtherEffect'])
            self.assertEqual(self.policies[key]['binding'],2);self.assertEqual(rule['binding'],2)
            suffix=raw['other_effect'].removeprefix(prefix)
            self.assertTrue(suffix.startswith('if LuaActorGetHighestGongli() >= gl then'))
            above,below=suffix.removeprefix('if LuaActorGetHighestGongli() >= gl then').rsplit('end',1)[0].split('else')
            branches=[call.fullmatch(above),call.fullmatch(below)];self.assertTrue(all(branches));self.assertEqual([v[4]for v in branches],['2','1'])
            self.assertEqual(branches[0].groups()[:3],branches[1].groups()[:3]);count+=2
            self.assertEqual(proof['branches'],[above.strip(),below.strip()])
            tid,amount=int(branches[0][1]),int(branches[0][2]);self.assertEqual(rule['grants'],[dict(template_id=tid,count=amount,bound=True,binding=self.policies[str(tid)]['binding'])])
            self.assertEqual(rule['batch_max'],raw['batch_max']if branches[0][3]else 1)
            self.assertEqual(rule['script'],raw['other_effect']);self.assertEqual(rule.get('condition',''),raw['condition'])
            for server in(0,19999,20000,35999,36000,100000,10000000):
                threshold=(17861 if server<20000 else server*.893 if server<36000 else(server-25000)*.65+25000)-1
                for highest in(threshold-1,threshold,threshold+1):
                    branch=branches[0 if highest>=threshold else 1]
                    self.assertEqual((int(branch[1]),int(branch[2])),(tid,amount))
                    self.assertTrue(int(branch[4])in(1,2)and self.policies[key]['binding']==2)
        self.assertEqual(count,90)

    def test_all45_levels_flags_default_single_full_rollback_retry_and_hot_cold_receipts(self):
        count=0
        for s in self.samples:
            row=s['rule'];tid=s['source']
            for endpoint,level in enumerate((s['min_level'],s['max_level'])):
                for flags in(0,1):
                    for batch in(0,1):
                        label=f'atomic-{tid}-{endpoint}-{flags}-{batch}';m,g,_=self.connect(tid,level=level,flags=flags,label=label)
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                        want=previous.expected_gift(m,g,row,before.items[0],raw,1,row['grants'],row['wallet_grants'])
                        with patch.object(g,'randbelow',side_effect=AssertionError('equivalent branches cannot draw')):
                            with patch('native_purchase_store.os.replace',side_effect=OSError('phase172 save'))as failed:
                                self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                            self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                            saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                        cold,h,_=self.connect(tid,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold draw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);count+=1
        self.assertEqual(count,360)

    def test_both_original_batch99_sources_bound_rewards_rollback_and_cold_receipts(self):
        keys=[s for s in self.samples if s['rule']['batch_max']>1];self.assertEqual(len(keys),2)
        for s in keys:
            tid=s['source'];row=s['rule'];batch=row['batch_max'];self.assertEqual(batch,99)
            for flags in(0,1):
                label=f'batch-{tid}-{flags}';m,g,_=self.connect(tid,flags=flags,count=batch,label=label)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                want=previous.expected_gift(m,g,row,before.items[0],raw,batch,row['grants'],row['wallet_grants'])
                with patch.object(g,'randbelow',side_effect=AssertionError('batch draw')):
                    with patch('native_purchase_store.os.replace',side_effect=OSError('batch save')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state,want)
                    saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                cold,h,_=self.connect(tid,flags=flags,count=batch,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                with patch.object(h,'randbelow',side_effect=AssertionError('batch cold draw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_all8_get_deadlines_actual_delivery_cold_load_exact_expiry_and_missing_birth(self):
        self.assertEqual(len(self.baseline['new_lifetimes']),8)
        for key,p in self.baseline['new_lifetimes'].items():
            tid=int(key);now=self.wall[0];duration=p['expire_duration'];self.assertEqual(p['expire_type'],2)
            self.assertEqual(p,{f:self.policies[key][f]for f in LIFETIME[:-1]});self.assertEqual(initial_fields(tid,now),(int(now)+duration,0))
            m,_,_=self.connect(1002114,label=f'deliver-{tid}');m.store.policies=self.mall_catalog.policies
            draft=deepcopy(m.store.state);draft.items=[];m.store._deliver(draft,Offer(f'phase172.{tid}',tid,1,'points',0,1),1);m.store._commit(draft)
            item=m.store.state.items[0];self.assertEqual((item.expire_time,item.expire_duration),(int(now)+duration,0))
            self.assertEqual(activate(item,item.expire_time-1),item)
            with self.assertRaisesRegex(ValueError,'item_expired'):activate(item,item.expire_time)
            with self.assertRaisesRegex(ValueError,'birth_time_missing'):activate(replace(item,expire_time=0),now)
            cold=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0]);self.assertEqual(cold.state.items,[item])

    def test_all45_original_level_batch_bag_cooldown_and_instance_expiry(self):
        for s in self.samples:
            row=s['rule'];tid=s['source'];count=min(2,self.mall_catalog.policies[tid].stack_limit)
            for tag,level,batch,expired in(('level',s['min_level']-1,1,False),('batch',s['min_level'],row['batch_max']+1,False),('expiry',s['min_level'],1,True)):
                m,g,_=self.connect(tid,count=count,level=level,label=f'guard-{tid}-{tag}')
                if expired:
                    draft=deepcopy(m.store.state);draft.items[0]=replace(draft.items[0],expire_time=int(self.wall[0]));m.store._commit(draft);m._restore()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('guard draw')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            m,g,_=self.connect(tid,count=count,free=[],label=f'bag-{tid}');before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(slot=7,actor=m.actor,indices=(),amounts=());code=result(g.handle_request(0x3e80,raw))
            if count>1:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            else:self.assertEqual(code,0)
            self.mono[0]=100.;m,g,_=self.connect(tid,count=count,label=f'cooldown-{tid}');slot=7
            if count==1:
                draft=deepcopy(m.store.state);draft.items.append(replace(draft.items[0],guid=999,position=8));m.store._commit(draft);m._restore();slot=8
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            cd=row['cooldown_ms']/1000;raw=request(tick=2,slot=slot,actor=m.actor,indices=(),amounts=())
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd;self.assertEqual(result(g.handle_request(0x3e80,raw)),0)

    def test_complete_source_binding_header_branch_reward_and_resource_guards(self):
        import gift_inventory_rules as module
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=self.policies;audit['npc_drop_client']['matches']=[]
        pools={int(k):v for k,v in self.original['pools'].items()};life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for key in map(str,self.baseline['source_ids']):
            row=self.rows[key];saved=self.original['sources'][key]
            for change in(dict(condition='return Unknown()'),dict(skill=99),dict(other_effect=row['other_effect']+';Unknown()')):
                with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(row,**change),self.mall_catalog.items,audit,pools,life)
            bad=dict(audit,item_policies=dict(self.policies));bad['item_policies'][key]=dict(self.policies[key],binding=0)
            with self.assertRaisesRegex(ValueError,'equivalent binding branches changed'):compile_original(row,self.mall_catalog.items,bad,pools,life)
            raw_proof=saved['binding_equivalence'];changed_branch=re.sub(r'(AddGoods[(][ ]*[0-9]+[ ]*,[ ]*)([0-9]+)',lambda m:m[1]+str(int(m[2])+1),raw_proof['branches'][1])
            self.assertNotEqual(changed_branch,raw_proof['branches'][1])
            mutated=dict(row,other_effect=row['other_effect'].replace(raw_proof['branches'][1],changed_branch))
            fake=dict(self.original,sources=dict(self.original['sources']));fake['sources'][key]=dict(saved,row=mutated,binding_equivalence=dict(raw_proof,branches=[raw_proof['branches'][0],changed_branch]))
            with patch.object(module,'resources',return_value=fake):
                with self.assertRaisesRegex(ValueError,'branch rewards differ'):compile_original(mutated,self.mall_catalog.items,audit,pools,life)
        p=self.root/'altered-resource.json';p.write_bytes(module.SOURCE.read_bytes()+b' ');module.resources.cache_clear()
        with patch.object(module,'SOURCE',p):
            with self.assertRaisesRegex(ValueError,'resources changed'):module.resources()
        module.resources.cache_clear()

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_real_career_all45_sources_all44_rewards_and_cold_receipts(self):
        from static import test_career_session_integration as roles
        from native_role_store import save_roles
        case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        role=dict(case.session.roles.roles[0],level=150);save_roles(case.root/'offline_roles.json',[role])
        session=case.fresh();case.login(session);case.select(session,role);store=session.active[2].store
        now=[store.mono_clock()+100];store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:self.wall[0]
        nonce=session.session_nonce;replays=[];seen=set();tick=100000
        for s in self.samples:
            tid=s['source'];row=s['rule'];tick+=1;now[0]+=10;draft=deepcopy(store.state)
            end,duration=initial_fields(tid,self.wall[0]);draft.items=[NormalItem(tid,5,1,7,expire_time=end,expire_duration=duration)]
            store._commit(draft);session.active[2]._restore();raw=request(tick=tick,slot=7,actor=store.actor,indices=(),amounts=())
            want=previous.expected_gift(session.active[2],session.gifts,row,draft.items[0],raw,1,row['grants'],row['wallet_grants'])
            with patch.object(session.gifts,'randbelow',side_effect=AssertionError('real draw')):self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:])
            self.assertEqual(store.state,want);seen.update(i.template_id for i in store.state.items);replays.append(raw)
        wanted=deepcopy(store.state);wanted.items.sort(key=lambda i:i.position)
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**dict(kw,wall_clock=lambda:self.wall[0],mono_clock=lambda:now[0]))):
            cold=case.fresh();cold.session_nonce=nonce;case.login(cold);case.select(cold,role)
        store=cold.active[2].store;self.assertEqual(store.state.items,wanted.items)
        before,saved=deepcopy(store.state),store.path.read_bytes()
        with patch.object(cold.gifts,'randbelow',side_effect=AssertionError('real cold draw')):
            for raw in replays:self.assertEqual(result(cold.handle_request(0x3e80,raw)),0)
        self.assertEqual((store.state,store.path.read_bytes()),(before,saved));self.assertEqual(seen,set(map(int,self.baseline['targets'])))
        cold.close();session.close()
