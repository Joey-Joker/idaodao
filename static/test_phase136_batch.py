from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog
from gift_cached_random_rules import draw_cached
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_system_chat import build_system_chat
from native_item_lifetime import rules as lifetimes
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from achievement_state import ensure
import charm_reward_items as titles
import wardrobe_title
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase119_batch as branches
from static import test_phase125_batch as resets
from static import test_phase90_dye_title_bundles as old_titles
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())

@cache
def resources():return read(OUT/'phase136_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_two_parents_atomic_full_state_both_flags_and_hot_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_two_parents_original_level_batch_capacity_and_exact_cooldown=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_every_parent_branch_both_flags_and_wallet_exact_cap=branches.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources()
        cls.baseline=dict(b,cached_source_ids=b['parent_ids'],candidate_ids=b['parent_ids'])

    def test_five_exact_rules11_original233_records_and4461_preserved_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4466,2019))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['parent_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual(len(b['original_rows']),11)
        binaries={p:(ROOT/p).read_bytes()for p in{v['source']for v in b['original_rows'].values()}}
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233)
            self.assertEqual(sha256(binaries[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        self.assertEqual(lifetimes(),b['existing_lifetimes'])
        original=read(Path(b['snapshot'])/'static/gifts/original_fashion_bundle_title_rows_v4_20261202.json')
        current=read(titles.FASHION_TITLES)
        self.assertEqual(current['items'],original['items']|b['original_title_definitions'])
        for k,v in b['original_title_definitions'].items():
            self.assertEqual(v['nTitle_id'],int(k))
            self.assertFalse(any(v[f]for f in('nExpireTime','nExpireDateArray','nSpell_id','nWear_buff_id','nBehaviorId','bVariable','bResetTimingOnReobtain')))

    def test_original_cached_weight_interval_ends_and_all_original_pools(self):
        pools={str(v['m_nId']):v for v in read(ROOT/'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json')}
        for k,v in self.baseline['original_pools'].items():self.assertEqual(pools[k],v)
        checked=0
        for tid in self.baseline['parent_ids']:
            r=self.rules['items'][str(tid)]
            for pi,p in enumerate(r['cached_pools']):
                for gi,g in enumerate(p['groups']):
                    for ci in range(len(g['choices'])):
                        for edge in(False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(pi,gi),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(r,rng,include_wallets=True),([(v,1)for v in grants],outcomes,wallets))
                            self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checked+=1
        self.assertEqual(checked,20)

    def test_exact_title_script_notice_lifetime_and_resource_hash_guards(self):
        path=ROOT/'static/gifts/item_gift_rows.json';source=read(path);reader=Path.read_bytes
        for k in self.baseline['original_title_items']:
            for field,value in(('other_effect',source['items'][k]['other_effect']+' UnknownCall()'),('condition','return IsVIP()')):
                changed=deepcopy(source);changed['items'][k][field]=value;raw=json.dumps(changed).encode()
                with patch.object(Path,'read_bytes',lambda p:raw if p==path else reader(p)):
                    with self.assertRaises(ValueError):titles.apply_rules(deepcopy(self.rules))
        for k,notice in self.baseline['title_notices'].items():
            changed=deepcopy(source);changed['items'][k]['other_effect']=changed['items'][k]['other_effect'].replace(notice,'错误提示');raw=json.dumps(changed).encode()
            with patch.object(Path,'read_bytes',lambda p:raw if p==path else reader(p)):
                with self.assertRaises(ValueError):titles.apply_rules(deepcopy(self.rules))
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==titles.FASHION_TITLES else reader(p)):
            with self.assertRaisesRegex(ValueError,'Original fashion bundle title definitions changed'):titles.apply_rules(deepcopy(self.rules))

    def test_all_three_title_flags_default_single_atomic_original_notice_and_cold(self):
        for k,title in self.baseline['original_title_items'].items():
            for flags in(0,1):
                for batch in(0,1):
                    label=f'title-{k}-{flags}-{batch}';m,g,_=self.connect(int(k),flags=flags,label=label);m.persist()
                    item=next(i for i in m.store.state.items if i.template_id==int(k));raw=request(batch=batch,slot=item.position,actor=m.actor,indices=(),amounts=());observed=[];handle=g.handle_request
                    def capture(*a):
                        packets=handle(*a);observed.append(packets);return packets
                    with patch.object(g,'handle_request',side_effect=capture):old_titles.use_title(self,m,g,raw,item,self.mono[0],self.wall[0],title,failure=True)
                    notices=[build_system_chat(v,server_time=int(self.wall[0]))for v in self.baseline['title_notices'].values()]
                    for packets in(observed[0],observed[2]):self.assertFalse(set(notices)&set(packets))
                    if k in self.baseline['title_notices']:self.assertIn(build_system_chat(self.baseline['title_notices'][k],server_time=int(self.wall[0])),observed[1])
                    else:self.assertFalse(set(notices)&set(observed[1]))
                    expected=deepcopy(m.store.state);expected.items.sort(key=lambda i:i.position);saved=m.store.path.read_bytes();cold,handler,_=self.connect(int(k),flags=flags,label=label)
                    self.assertEqual(cold.store.state,expected);packets=handler.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);self.assertFalse(set(notices)&set(packets));self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(expected,saved))

    def test_three_title_duplicate_batch_and_level_rejections_preserve_items(self):
        for k,title in self.baseline['original_title_items'].items():
            for label,level,batch,owned in(('duplicate',150,1,True),('batch',150,2,False),('level',0,1,False)):
                m,g,_=self.connect(int(k),label=k+label,level=level);draft=deepcopy(m.store.state)
                if owned:ensure(draft)['titles'][str(title)]=int(self.wall[0])-1
                m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(g.handle_request(0x3e80,request(batch=batch,slot=7,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

class BatchSessions(unittest.TestCase):
    make_fixture=sessions.BatchSessions.make_fixture
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    advance=sessions.BatchSessions.advance
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay
    source=sessions.BatchSessions.source
    gift=sessions.BatchSessions.gift
    identity_ack=resets.BatchSessions.identity_ack
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_all_actual_parents_branches_flags_title_wear_four_fashions_pills_reset_and_cold(self):
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set()
            try:
                for parent,index in((1000584,0),(3000298,0),(3000298,1)):
                    draft=deepcopy(base);draft.wallets['bound_silver']=100000;draft.identity['core']['talent_exp']['exp']=60000
                    m.store._commit(draft);m._restore();s.fashion.completed.clear()
                    history=[self.source(f,s,m,parent,flags,selected=(0,0),index=index,failure=True)]
                    item=next(i for i in m.store.state.items if str(i.template_id)in self.baseline['original_title_items']);title=self.baseline['original_title_items'][str(item.template_id)];self.advance(f)
                    raw=request(tick=f.tick+1,slot=item.position,actor=f.actor,indices=(),amounts=());f.tick+=1
                    old_titles.use_title(self,m,s.gifts,raw,item,f.mono[0],f.wall[0],title,failure=True);history.append((s.gifts.nonce,raw));seen.add(item.template_id)
                    slots=[0]*8;slots[3]=title;select=self.packet(f,wardrobe_title.SELECT,struct.pack('>8H',*slots));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase136 title wear'))as failed:s.handle_request(wardrobe_title.SELECT,select)
                    self.assertTrue(failed.called);self.unchanged(m,before,saved);s.handle_request(wardrobe_title.SELECT,select);self.assertEqual(wardrobe_title.selected(m.store.state),slots)
                    if parent==1000584:
                        pill=next(i for i in m.store.state.items if i.template_id==2500101);self.assertEqual(pill.count,10);before_xiuwei=m.store.state.wallets['xiuwei'];history.append(self.gift(f,s,m,2500101,count=10,failure=True));self.assertEqual(m.store.state.wallets['xiuwei'],before_xiuwei+500000);self.assertFalse(any(i.template_id==2500101 for i in m.store.state.items))
                        token=next(i for i in m.store.state.items if i.template_id==9554010)
                        for ordinal,cost in((1,100000),(2,500000)):
                            self.assertEqual(self.identity_ack(s.handle_request(0xc27,self.packet(f,0xc27,b'\x08\x01')),0xc28),0);before=deepcopy(m.store.state)
                            self.assertEqual(self.identity_ack(s.handle_request(0xc29,self.packet(f,0xc29,b'\x08')),0xc2a),0);self.assertEqual(m.store.state.wallets['bound_silver'],before.wallets['bound_silver']-cost);self.assertEqual(m.store.state.identity['core']['reset_times'],ordinal);self.assertIn(token,m.store.state.items)
                        self.assertEqual(self.identity_ack(s.handle_request(0xc27,self.packet(f,0xc27,b'\x08\x01')),0xc28),0)
                        learn=self.packet(f,0xc4f,bytes((8,16,1)));reply=next(p for p in s.handle_request(0xc4f,learn)if int.from_bytes(p[4:8],'big')==0xc50);self.assertEqual(struct.unpack('>BBBi',reply[12:]),(8,16,1,0))
                        reset=self.packet(f,0xc29,b'\x08');before,saved=deepcopy(m.store.state),m.store.path.read_bytes();reset_nonce=s.identity.tx.nonce
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase136 identity reset'))as failed:
                            with self.assertRaises(OSError):s.handle_request(0xc29,reset)
                        self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertEqual(self.identity_ack(s.handle_request(0xc29,reset),0xc2a),0);self.assertEqual(m.store.state.identity['core']['reset_times'],3);self.assertEqual(m.store.state.wallets,before.wallets);self.assertEqual(m.store.state.items,[i for i in before.items if i.guid!=token.guid]);self.assertEqual((m.store.state.identity['core']['talent_exp']['exp'],m.store.state.identity['core']['talent_exp']['cost_exp']),(60000,0))
                        ids=[0]*35
                        for item in[i for i in m.store.state.items if str(i.template_id)in self.baseline['original_direct_fashions']]:
                            definition=self.baseline['original_direct_fashions'][str(item.template_id)];fid=definition['fashion_id'];raw=self.packet(f,0x48a,struct.pack('>BBHi',1,2,item.position,123));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                            with patch('native_purchase_store.os.replace',side_effect=OSError('phase136 wardrobe collect'))as failed:self.assertLess(self.identity_ack(s.handle_request(0x48a,raw),0x48b),0)
                            self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertEqual(self.identity_ack(s.handle_request(0x48a,raw),0x48b),0);self.assertEqual(m.store.state.fashion_owned[fid],0);self.assertNotIn(item.guid,{i.guid for i in m.store.state.items});ids[definition['allowed_set_slots'][0]]=fid
                        wire=build_set_wire(ids);self.assertEqual(self.identity_ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+wire+bytes(4))),0x48b),0);self.assertEqual(self.identity_ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,1,0))),0x48b),0)
                        for key,definition in self.baseline['original_direct_fashions'].items():self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][definition['allowed_set_slots'][0]+16],int(key))
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.achievements,m.store.state.achievements);self.assertEqual(loaded.state.fashion_owned,m.store.state.fashion_owned)
                    s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(wardrobe_title.selected(m.store.state),slots)
                    if parent==1000584:
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        with patch.object(s.identity.tx,'nonce',reset_nonce):self.assertEqual(self.identity_ack(s.handle_request(0xc29,reset),0xc2a),0)
                        self.unchanged(m,before,saved)
                self.assertEqual(seen,set(self.baseline['consumer_ids']))
            finally:s.close()

if __name__=='__main__':unittest.main()
