from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog
from gift_simple_rules import compile_simple
from gift_cached_random_rules import compile_cached,draw_cached
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_item_lifetime import rules as lifetimes
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from gm_core import execute
import charm_reward_items as titles
import wardrobe_title
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase123_batch as timed
from static import test_phase126_batch as dyes
from static import test_phase136_batch as title_tests
from static import test_phase90_dye_title_bundles as title_use
from static import test_phase113_batch as sales
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())

@cache
def resources():return read(OUT/'phase145_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_both_parents_original_level_batch_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_title_both_flags_default_single_atomic_and_cold=title_tests.BatchRules.test_all_three_title_flags_default_single_atomic_original_notice_and_cold
    test_title_duplicate_batch_and_level_rejections=title_tests.BatchRules.test_three_title_duplicate_batch_and_level_rejections_preserve_items
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_three_exact_additions18_original_records_and4510_unchanged(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4513,1974))
        self.assertEqual(set(self.rules['items'])-b['existing_rule_sha256'].keys(),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(map(str,b['candidate_ids'])))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        binaries={p:(ROOT/p).read_bytes()for p in{v['source']for v in b['original_rows'].values()}}
        self.assertEqual(len(b['original_rows']),18)
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233)
            self.assertEqual(sha256(binaries[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        self.assertEqual(lifetimes(),b['existing_lifetimes'])
        old=read(Path(b['snapshot'])/b['original_title_resource']);current=read(titles.FASHION_TITLES)
        self.assertEqual(current['items'],old['items']|b['original_title_definitions'])

    def test_eight_parent_flag_default_single_full_state_atomic_hot_cold(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,1):
                    label=f'open-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist()
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,_=common.plan(rule);want=common.expected_gift(m,g,rule,before.items[0],raw,1,grants,wallets)
                    with patch.object(g,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase145 parent'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    rng=Mock(side_effect=tickets)
                    with patch.object(g,'randbelow',rng):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);self.assertEqual(m.store.state,want)
                    for item in m.store.state.items:self.assertEqual((item.flags,item.expire_time,item.expire_duration),(1,0,604800 if str(item.template_id)in self.baseline['original_aliases']else 0))
                    saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',side_effect=AssertionError('hot replay drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                    cold,h,_=self.connect(tid,flags=flags,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                    with patch.object(h,'randbelow',side_effect=AssertionError('cold replay drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));cases+=1
        self.assertEqual(cases,8)

    def test_all_seven_original_groups_weight_edges_strict_scripts_and_wallet_cap(self):
        b=self.baseline;rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json');limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'];bindings={int(k):v['binding']for k,v in pol.items()};pools={int(k):v for k,v in b['original_pools'].items()};audit=dict(item_policies=pol,money_limits=limits,npc_drop_client=dict(matches=[]));checks=0
        rule=self.rules['items']['1000851']
        for pi,pool in enumerate(rule['cached_pools']):
            for gi,group in enumerate(pool['groups']):
                for edge in(False,True):
                    grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),edge=edge);rng=Mock(side_effect=tickets)
                    self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets));self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
        self.assertEqual(checks,14)
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()'),dict(skill=999)):
                with self.assertRaises(ValueError):
                    if tid==1001569:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
                    else:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools,restored_lifetimes={k:{f:v[f]or 0 for f in('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes')}for k,v in lifetimes().items()})
        rule=self.rules['items']['1001569'];cap=rule['wallet_capacity_checks'][0]['maximum']
        for over in(0,1):
            m,g,_=self.connect(1001569,label=f'cap-{over}');draft=deepcopy(m.store.state);draft.wallets['bound_silver']=cap-3000000+over;m.store._commit(draft);m._restore();saved=m.store.path.read_bytes();code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
            if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
            else:self.assertEqual((code,m.store.state.wallets['bound_silver']),(0,cap))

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
    collect=timed.BatchSessions.collect
    ack=timed.BatchSessions.ack
    dose=sessions.BatchSessions.dose
    use_raw=sessions.BatchSessions.use_raw
    dye=dyes.BatchSessions.dye
    stock=staticmethod(lambda m,tid:sum(i.count for i in m.store.state.items if i.template_id==tid))
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_actual_music_parent_title_wear_six_pills_jingmai_dye_old_voucher_and_cold(self):
        from static import test_npc_shops as shops
        shops.ShopTests.setUpClass();dye=read(OUT/'phase61_pet_life_bundles_baseline_20261201.json')['original_dye_consumers']['2490092'];self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                draft=deepcopy(base);draft.fashion_owned[386]=0;draft.fashion_sets={1:build_set_wire([386]+[0]*34).hex()};draft.fashion_active=1;m.store._commit(draft);m._restore()
                history=[self.source(f,s,m,1001569,flags,failure=True)];self.assertEqual(self.stock(m,2490092),10)
                item=next(i for i in m.store.state.items if i.template_id==1001567);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
                title_use.use_title(self,m,s.gifts,raw,item,f.mono[0],f.wall[0],699,failure=True);history.append((s.gifts.nonce,raw))
                slots=[0]*8;slots[3]=699;select=self.packet(f,wardrobe_title.SELECT,struct.pack('>8H',*slots));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase145 title wear'))as failed:s.handle_request(wardrobe_title.SELECT,select)
                self.assertTrue(failed.called);self.unchanged(m,before,saved);s.handle_request(wardrobe_title.SELECT,select);self.assertEqual(wardrobe_title.selected(m.store.state),slots)
                self.assertEqual(self.stock(m,150021),6);balance=m.store.state.wallets['xiuwei'];history.append(self.gift(f,s,m,150021,count=6,failure=True));self.assertEqual(m.store.state.wallets['xiuwei'],balance+3000000)
                packets=s.handle_request(0x458c,self.packet(f,0x458c,struct.pack('>BBBBH',0,3,0,0,0)));ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x458d);self.assertEqual(struct.unpack_from('>i',ack,12)[0],0);self.assertEqual(m.store.state.wallets['xiuwei'],balance+2999999)
                dye_raw=self.dye(f,s,m,dye);self.assertEqual(self.stock(m,2490092),9)
                handler,sale_raw=sales.BatchSessions.sell(self,f,s,m,9554002,1350);self.assertEqual(m.store.state.wallets['bound_points'],base.wallets['bound_points']+1350)
                want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(wardrobe_title.selected(m.store.state),slots);self.assertEqual(m.store.state.fashion_dyes,want.fashion_dyes)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();handler.mall=m;handler.handle_request(0x37de,sale_raw);s.handle_request(0x48a,dye_raw);s.handle_request(wardrobe_title.SELECT,select);self.unchanged(m,before,saved)
                self.consumer_cases.append(dict(source=1001569,flags=flags,title=699,title_worn=True,pills=6,xiuwei_credit=3000000,dye_used=1,dye_remaining=9,legacy_voucher_sale=1350,cold_replay=True))
            finally:s.close()

    def test_actual_deer_adoption_five_seven_day_collections_projection_medicine_and_cold(self):
        self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                history=[self.source(f,s,m,1000851,flags,failure=True)];ids=[0]*35;ends=[]
                for tid in map(int,self.baseline['original_aliases']):
                    item=next(i for i in m.store.state.items if i.template_id==tid);self.assertEqual((item.flags,item.expire_time,item.expire_duration),(1,0,604800));_,_,alias,end=self.collect(f,s,m,item,failure=tid==6003963);ids[alias['positions'][0]-16]=alias['fashion_id'];ends.append(end)
                self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+build_set_wire(ids)+bytes(4)))),0)
                self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,1,0)))),0)
                for alias in self.baseline['original_aliases'].values():self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][alias['positions'][0]],alias['canonical_template'])
                item=next(i for i in m.store.state.items if i.template_id==30101111);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase145 deer adoption'))as failed:
                    with self.assertRaises(OSError):s.handle_request(0x3e80,raw)
                self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertEqual(self.stock(m,30101111),0)
                pet,=m.store.state.identity['activities']['pets']['owned'].values();self.assertEqual(pet['type_id'],30101111);self.assertEqual(pet['gender'],1)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(0x3e80,raw);self.unchanged(m,before,saved);identity_nonce=s.identity.tx.nonce
                self.assertEqual(self.stock(m,9554005),5);self.dose(f,s,m,9554005);self.assertEqual(self.stock(m,9554005),4)
                want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.identity['activities']['pets']['owned'],want.identity['activities']['pets']['owned'])
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(s.identity.tx,'nonce',identity_nonce):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
                self.unchanged(m,before,saved)
                for alias in self.baseline['original_aliases'].values():
                    slot=alias['positions'][0];end=m.store.state.fashion_owned[alias['fashion_id']];self.assertEqual(project_role_fashion(m.store.state,now=end-1)['equipment'][slot],alias['canonical_template']);self.assertEqual(project_role_fashion(m.store.state,now=end)['equipment'][slot],0)
                self.consumer_cases.append(dict(source=1000851,flags=flags,pet=30101111,adopted=True,collections=5,duration=604800,medicine_used=1,expiry_projection=True,cold_replay=True))
            finally:s.close()

if __name__=='__main__':unittest.main()
