"""原NPC缓存随机盒：全部普通奖励、概率边界及完整原子事务。"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,json,re,struct,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,compile_pool,draw_cached
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore

ROOT=Path(__file__).resolve().parents[1];ACTOR=281475032260659
EXPECTED={1001547,1001876,1410003,1801190,2490059,2490150,2490385,2490612,2490613,2490915,
          9554022,9554023,45110101,45110102,45110103}


def request(tick=1,slot=7):
    body=struct.pack('>BBHBIHHHi',3,2,slot,0,0,1,0,0,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,ACTOR,0x3e80)+body


def totals(state):
    out=Counter()
    for i in state.items:out[i.template_id]+=getattr(i,'count',1)
    return out


class CachedRandomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog=MallCatalog();cls.catalog=load_catalog()
        cls.rules={int(k):r for k,r in cls.catalog['items'].items()if int(k)in EXPECTED and r.get('mode')=='native_cached_random'}
        cls.audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.events=[]
    def attach(self,tid,name='role',flags=0):
        owner=NS(actor=ACTOR,save_path=self.root/(name+'.json'),bag=NS(items={(2,7):NormalItem(tid,5,1,7,flags=flags)},
            effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
        factory=lambda *a,**kw:PurchaseStore(*a,**kw,wall_clock=lambda:1700000100.)
        with patch('native_mall.PurchaseStore',side_effect=factory):
            mall=Mall(owner,'test',lambda *a,**kw:None,catalog=self.mall_catalog)
        return mall,Gifts(mall,dict(actor_id=ACTOR,career=5,level=200),'test',lambda k,**v:self.events.append((k,v)),
            catalog=self.catalog,clock=lambda:100.)
    def test_complete_scripts_all_pools_and_773_casting_possibilities_are_retained(self):
        self.assertEqual(set(self.rules),EXPECTED)
        for tid,row in self.rules.items():
            self.assertEqual(row['script'],self.rows[str(tid)]['other_effect'])
            self.assertEqual([p['pool_id']for p in row['cached_pools']],list(map(int,re.findall(r'LuaActorUseRandomBox\((\d+)\)',row['script']))))
            self.assertTrue(reward_grants(row))
        row=self.rules[1410003]
        self.assertEqual([len(p['groups'][0]['choices'])for p in row['cached_pools']],[393,380])
        self.assertEqual(len(reward_grants(row)),773)
    def test_every_compiled_rule_commits_every_group_with_fixed_rewards_reload_and_retry(self):
        for tid,row in self.rules.items():
            for flags in(0,1):
                with self.subTest(item=tid,source_flags=flags):
                    name=f'{tid}-{flags}';mall,h=self.attach(tid,name,flags);before=dict(mall.store.state.wallets)
                    h.randbelow=lambda n:0
                    reply=h.handle_request(0x3e80,request());self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
                    expected=Counter({g['template_id']:g['count']for g in row['grants']})
                    for pool in row['cached_pools']:
                        for group in pool['groups']:
                            if group['probability']['numerator']:
                                for grant in group['choices'][0]['grants']:expected[grant['template_id']]+=grant['count']*group['rounds']
                    self.assertEqual(totals(mall.store.state),expected)
                    for key in {g['currency']for g in row['wallet_grants']}:
                        amount=sum(g['count']for g in row['wallet_grants']if g['currency']==key)
                        self.assertEqual(mall.store.state.wallets[key],before.get(key,0)+amount)
                    loaded,h2=self.attach(tid,name,flags);self.assertEqual(loaded.store.state,mall.store.state)
                    saved=loaded.store.path.read_bytes();h2.randbelow=lambda n:self.fail('committed replay must not draw')
                    self.assertEqual(struct.unpack_from('>i',h2.handle_request(0x3e80,request())[-1],13)[0],0)
                    self.assertEqual(loaded.store.path.read_bytes(),saved)
    def test_every_weight_interval_both_ends_including_both_large_casting_pools(self):
        for tid,row in self.rules.items():
            for pool_index,pool in enumerate(row['cached_pools']):
                for group_index,group in enumerate(pool['groups']):
                    start=0
                    for choice in group['choices']:
                        for ticket in sorted({start,start+choice['weight']-1}):
                            with self.subTest(box=tid,pool=pool['pool_id'],group=group_index,item=choice['index'],ticket=ticket):
                                # Isolate one original group; keep its full choice
                                # list and target weights, with one round to prove
                                # both exact interval boundaries independently.
                                selected=copy.deepcopy(group);selected['rounds']=1
                                selected['probability']=dict(numerator=1,denominator=1)
                                one=dict(row,grants=[],cached_pools=[dict(pool_id=pool['pool_id'],groups=[selected])])
                                planned,trace=draw_cached(one,lambda n:ticket)
                                self.assertEqual(planned,[(g,1)for g in choice['grants']])
                                self.assertEqual(trace[0]['item_index'],choice['index'])
                        start+=choice['weight']
                    self.assertEqual(start,group['total_weight'])
    def test_every_physical_choice_commits_encodes_and_reloads_with_exact_binding(self):
        for tid,row in self.rules.items():
            for pi,pool in enumerate(row['cached_pools']):
                for gi,group in enumerate(pool['groups']):
                    start=0
                    for selected in group['choices']:
                        with self.subTest(box=tid,pool=pool['pool_id'],group=gi,choice=selected['index']):
                            values=[];expected=Counter()
                            for g in row['grants']:
                                bound=g['bound']if g['bound']is not None else row['binding']in(1,2)
                                expected[g['template_id'],int(bool(bound)or g['binding']==2)]+=g['count']
                            for pindex,p in enumerate(row['cached_pools']):
                                for gindex,g in enumerate(p['groups']):
                                    chance=g['probability']
                                    if chance['numerator']<chance['denominator']:values.append(0)
                                    if not chance['numerator']:continue
                                    for iteration in range(g['rounds']):
                                        choice=selected if(pindex,gindex,iteration)==(pi,gi,0)else g['choices'][0]
                                        values.append(start if choice is selected else 0)
                                        for grant in choice['grants']:
                                            expected[grant['template_id'],int(grant['bound']or grant['binding']==2)]+=grant['count']
                            tickets=iter(values);name=f'all-{tid}-{pi}-{gi}-{selected["index"]}'
                            mall,h=self.attach(tid,name);h.randbelow=lambda stop:next(tickets)
                            reply=h.handle_request(0x3e80,request())
                            self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
                            actual=Counter()
                            for item in mall.store.state.items:actual[item.template_id,item.flags]+=getattr(item,'count',1)
                            self.assertEqual(actual,expected)
                            self.assertEqual(list(tickets),[])
                            loaded,_=self.attach(tid,name)
                            self.assertEqual(loaded.store.state,mall.store.state)
                        start+=selected['weight']
    def test_additional_probability_exact_hit_miss_boundaries_keep_guaranteed_materials(self):
        for tid in(1001876,2490612,2490613,2490915,45110101,45110102,45110103):
            row=self.rules[tid]
            for selected_index,group in enumerate(row['cached_pools'][0]['groups']):
                chance=group['probability'];n,d=chance['numerator'],chance['denominator']
                if n==d:continue
                self.assertGreater(n,0)
                for hit in(True,False):
                    with self.subTest(item=tid,group=selected_index,hit=hit):
                        # Each original fractional chance is represented by the
                        # exact binary32 rational, never a rounded percent.
                        calls=[]
                        def choose(stop):
                            calls.append(stop)
                            return n-1 if stop==d and hit else n if stop==d else 0
                        one=dict(row,cached_pools=[dict(row['cached_pools'][0],groups=[group])],grants=[])
                        planned,trace=draw_cached(one,choose)
                        self.assertEqual(bool(planned),hit);self.assertEqual(bool(trace),hit)
                        self.assertEqual(calls[0],d)
            # In the complete transaction, all optional groups miss but the
            # independent guaranteed groups and literal script still award.
            name=f'miss-{tid}';mall,h=self.attach(tid,name)
            gate_bounds={g['probability']['denominator']for p in row['cached_pools']for g in p['groups']if g['probability']['denominator']!=1}
            h.randbelow=lambda stop:stop-1 if stop in gate_bounds else 0
            self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
            expected=Counter({g['template_id']:g['count']for g in row['grants']})
            for p in row['cached_pools']:
                for g in p['groups']:
                    if g['probability']['numerator']==g['probability']['denominator']:
                        for item in g['choices'][0]['grants']:expected[item['template_id']]+=item['count']*g['rounds']
            self.assertEqual(totals(mall.store.state),expected)
    def test_fifty_and_ten_round_original_scripts_do_not_collapse_to_one_draw(self):
        for tid,rounds in((2490059,50),(2490385,10)):
            mall,h=self.attach(tid,str(tid));calls=[]
            def choose(stop):calls.append(stop);return 0
            h.randbelow=choose;self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
            self.assertEqual(len(calls),rounds)
            event=next(v for k,v in reversed(self.events)if k=='gift_opened')
            self.assertEqual(len(event['weighted_draws']),rounds)
    def test_uncertain_binding_independent_controls_mixed_functions_and_lifetime_stay_rejected(self):
        for tid,reason in((1001548,'conditional_cached_binding'),(2490151,'conditional_cached_binding'),
                           (2490610,'conditional_cached_binding'),(2490611,'conditional_cached_binding'),
                           (1001877,'conditional_cached_binding'),(1801665,'cached_item_control'),
                           (2220197,'cached_item_control'),(1801419,'cached_random_statement'),
                           (9554012,'cached_reward_lifetime_or_limit')):
            with self.subTest(item=tid),self.assertRaisesRegex(ValueError,reason):
                compile_cached(self.rows[str(tid)],self.mall_catalog.items,self.audit)
        row=self.rows['1001547']
        for change in(dict(other_effect=row['other_effect']+';evil()'),dict(cost_item=1),dict(condition='return HasVIP()')):
            with self.assertRaises(ValueError):compile_cached(dict(row,**change),self.mall_catalog.items,self.audit)
        audit=copy.deepcopy(self.audit);audit['item_policies']['2490091']['expire_duration']=60
        with self.assertRaises(ValueError):compile_cached(row,self.mall_catalog.items,audit)
    def test_conditional_server_binding_cannot_change_already_bound_outcomes(self):
        row=self.rows['1001547'];audit=copy.deepcopy(self.audit)
        pool_id=int(re.search(r'LuaActorUseRandomBox\((\d+)\)',row['other_effect'])[1])
        pool=next(p for p in audit['npc_drop_client']['matches']if p['id']==pool_id)
        raw=bytearray.fromhex(pool['raw_hex']);struct.pack_into('<i',raw,0x3c,155);pool['raw_hex']=raw.hex()
        rule=compile_cached(row,self.mall_catalog.items,audit)
        self.assertEqual(rule['cached_pools'],self.rules[1001547]['cached_pools'])
        raw[0x38]=0;pool['raw_hex']=raw.hex()
        parcel=pool['parcels'][0];raw=bytearray.fromhex(parcel['raw_hex']);raw[0x34]=0;parcel['raw_hex']=raw.hex()
        group=parcel['item_groups'][0];raw=bytearray.fromhex(group['raw_hex']);raw[0x2c]=0;group['raw_hex']=raw.hex()
        item=group['items'][0];raw=bytearray.fromhex(item['raw_hex']);raw[0x38]=0;item['raw_hex']=raw.hex()
        tid=str(struct.unpack_from('<i',raw,0x28)[0]);audit['item_policies'][tid]['binding']=0
        with self.assertRaisesRegex(ValueError,'conditional_cached_binding'):
            compile_cached(row,self.mall_catalog.items,audit)
    def test_raw_membership_independent_controls_require_separate_rule_without_breaking_other_gifts(self):
        from gift_welfare_rules import SOURCE
        snapshot=json.loads(SOURCE.read_bytes());audit=copy.deepcopy(self.audit)
        audit['item_policies'].update(snapshot['item_policies']);audit['npc_drop_client']=snapshot['npc_drop_client']
        with self.assertRaisesRegex(ValueError,'cached_item_control'):
            compile_cached(dict(self.rows['1002371'],condition=''),self.mall_catalog.items,audit)
        self.assertEqual(set(self.rules),EXPECTED)
    def test_coordinator_routes_cached_random_to_authoritative_store(self):
        sys.path.insert(0,str(ROOT/'static'))
        from test_career_session_integration import CareerSessionTests
        from gm_core import execute
        case=CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];role['level']=130;case.select(case.session,role)
            mall=case.session.active[2]
            execute(mall,dict(action='grant',template_id=2490059,count=1,bound=1),'f'*32)
            source=next(i for i in mall.store.state.items if i.template_id==2490059)
            before=mall.store.state.wallets.get('bound_silver',0)
            case.session.gifts.randbelow=lambda n:0
            body=struct.pack('>BBHBIHHHi',3,2,source.position,0,0,1,0,0,77)
            packet=struct.pack('>IIIIQI',28+len(body),0x3e80,0,1,role['actor_id'],0x3e80)+body
            response=case.session.handle_request(0x3e80,packet)
            self.assertEqual(struct.unpack_from('>i',response[-1],13)[0],0)
            self.assertFalse(any(i.template_id==2490059 for i in mall.store.state.items))
            self.assertEqual(mall.store.state.wallets['bound_silver'],before+8000000)
        finally:case.tearDown()
    def test_complete_reported_role_copy_keeps_104_slots_bags_and_other_progress(self):
        (self.root/'full-role.mall.json').write_bytes((ROOT/'static/items/reported_discard_input_20261111.json').read_bytes())
        mall,h=self.attach(2490059,'full-role');proposed=copy.deepcopy(mall.store.state)
        occupied={(i.container,i.position)for i in proposed.items}
        slot=next(i for i in range(proposed.bag_slots)if(2,i)not in occupied)
        proposed.items.append(NormalItem(2490059,proposed.next_guid,1,slot,flags=1));proposed.next_guid+=1
        mall.store._commit(proposed);mall._restore();before=copy.deepcopy(mall.store.state)
        h.randbelow=lambda n:0
        self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request(slot=slot))[-1],13)[0],0)
        after=copy.deepcopy(mall.store.state)
        self.assertEqual(after.bag_slots,104);self.assertEqual(after.installed_bags,before.installed_bags)
        self.assertEqual(after.wallets['bound_silver'],before.wallets['bound_silver']+8000000)
        self.assertTrue(all(after.receipts[k]==v for k,v in before.receipts.items()))
        self.assertEqual(len(after.receipts),len(before.receipts)+1)
        after.items=before.items;after.wallets=before.wallets;after.next_guid=before.next_guid;after.receipts=before.receipts
        self.assertEqual(after.gift_ready_at,{**before.gift_ready_at,2490059:100.+self.rules[2490059]['cooldown_ms']/1000})
        after.gift_ready_at=before.gift_ready_at
        self.assertEqual(after,before)
    def test_full_bag_wallet_capacity_and_disk_failure_leave_box_and_all_state_intact(self):
        mall,h=self.attach(2490059);h.randbelow=lambda n:0
        for pos in range(32):
            if pos!=7:mall.items.bag.items[(2,pos)]=NormalItem(2002018,100+pos,9999,pos)
        mall.persist();before=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)
        mall,h=self.attach(2490059,'currency');h.randbelow=lambda n:0
        proposed=copy.deepcopy(mall.store.state);proposed.wallets['bound_silver']=500000000000;mall.store._commit(proposed);before=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before)
        mall,h=self.attach(1001547,'disk');h.randbelow=lambda n:0;mall.persist();before=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):h.handle_request(0x3e80,request())
        self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)


if __name__=='__main__':unittest.main()
