from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_guarded_reward_rules import compile_guarded,apply_rules
from gift_simple_rules import XIUWEI_LIMIT_SOURCE
from gm_core import execute
from money_protocol import build_money_sync
from native_mall_catalog import MallCatalog
from native_system_chat import build_system_chat
from static import test_phase114_batch as common
from static import test_phase133_batch as levels
from static import test_phase58_growth_bundles as growth
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
@cache
def resources():return read(OUT/'phase138_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_both_sources_flags_failed_save_retry_hot_and_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_both_original_level_batch_and_exact_cooldown=levels.BatchRules.test_all26_original_level_batch_and_exact_cooldown_gates
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_two_exact_additions_six_original_records_all4476_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4478,2007))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual(len(b['original_rows']),6)
        raw=(ROOT/next(iter(b['original_rows'].values()))['source']).read_bytes()
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raw[p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        self.assertEqual(self.rules['items']['1002209']['min_level'],105)
        for k in('1001692','1001631','2410175','2410191'):self.assertIn(k,self.rules['unsupported'])

    def test_both_flags_default_single_38_slot_metadata_wallet_and_bag_boundaries(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,1):
                    m,g,_=self.connect(tid,flags=flags,label=f'wire-{tid}-{flags}-{batch}');m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,i+7,i+8,i+9)for i in range(38)]);m.persist();before=deepcopy(m.store.state);wire=bytearray(m.money());raw=request(batch=batch,slot=7,actor=m.actor,indices=(),amounts=());want=common.expected_gift(m,g,r,before.items[0],raw,1,r['grants'],r['wallet_grants']);packets=g.handle_request(0x3e80,raw)
                    self.assertEqual(result(packets),0);self.assertEqual(m.store.state,want)
                    for grant in r['wallet_grants']:struct.pack_into('>Q',wire,20+{'bound_silver':1,'tiankui':9}[grant['currency']]*8,before.wallets.get(grant['currency'],0)+grant['count'])
                    self.assertIn(bytes(wire),packets);cases+=1
                for grant in r['wallet_grants']:
                    currency=grant['currency'];check=next(c for c in r['wallet_capacity_checks']if c['currency']==currency)
                    for over in(0,1):
                        m,g,_=self.connect(tid,flags=flags,label=f'cap-{tid}-{flags}-{currency}-{over}');draft=deepcopy(m.store.state);draft.wallets[currency]=check['maximum']-grant['count']+over;m.store._commit(draft);m._restore();saved=m.store.path.read_bytes();packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
                        if over:
                            self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                            if 'notice'in check:self.assertIn(build_system_chat(check['notice'],server_time=int(self.wall[0])),packets)
                        else:self.assertEqual((result(packets),m.store.state.wallets[currency]),(0,check['maximum']))
                slots=len(r['grants'])
                for available in sorted({0,max(0,slots-2),slots-1}):
                    m,g,_=self.connect(tid,flags=flags,free=list(range(available)),label=f'slots-{tid}-{flags}-{available}');m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if available<slots-1:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    else:self.assertEqual(code,0)
        self.assertEqual(cases,8)

    def test_exact_conditions_scripts_minimum_costs_and_every_lifetime_control(self):
        b=self.baseline;rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];path=ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json';pol=read(path);bindings={int(k):v['binding']for k,v in pol.items()};money=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'];limits=read(XIUWEI_LIMIT_SOURCE)['tables']['xiuwei_limits']
        for tid in b['candidate_ids']:
            row=rows[str(tid)];self.assertEqual(compile_guarded(row,self.mall_catalog.items,bindings,money,limits),self.rules['items'][str(tid)])
            for mutation in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()'),dict(skill=999),dict(batch_max=2)):
                with self.assertRaises(ValueError):compile_guarded(dict(row,**mutation),self.mall_catalog.items,bindings,money,limits)
        with self.assertRaises(ValueError):compile_guarded(dict(rows['1002209'],min_level=73),self.mall_catalog.items,bindings,money,limits)
        reader=Path.read_bytes
        for key in b['original_rows']:
            for field in('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id'):
                changed=deepcopy(pol);changed[key][field]=1;raw=json.dumps(changed).encode()
                with patch.object(Path,'read_bytes',lambda p:raw if p==path else reader(p)):
                    with self.assertRaises(ValueError):apply_rules(deepcopy(self.rules))

class BatchSessions(unittest.TestCase):
    enter=levels.BatchSessions.enter
    packet=levels.BatchSessions.packet
    cold=levels.BatchSessions.cold
    advance=levels.BatchSessions.advance
    unchanged=levels.BatchSessions.unchanged
    replay=levels.BatchSessions.replay
    gift=levels.BatchSessions.gift
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def make_fixture(self):return growth.GrowthBundleSessionTests.make_fixture(self,family=True)

    def test_actual_both_parents_all_reward_consumers_jingmai_family_jade_and_cold(self):
        import family_resource_donation as donation
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                for tid,level in((1002209,105),(2490088,150)):
                    s.close();f.role['level']=level;m.store._commit(deepcopy(base));s,m=self.enter(f);f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1380000000+f.tick:032x}');history=[self.gift(f,s,m,tid,failure=True)]
                    child,quantity,unit=(2500046,1000,40000)if tid==1002209 else(150020,30,100000);self.assertEqual(sum(i.count for i in m.store.state.items if i.template_id==child),quantity);start=m.store.state.wallets['xiuwei']
                    remaining=quantity
                    while remaining:
                        count=min(remaining,999);history.append(self.gift(f,s,m,child,count=count,failure=True));remaining-=count
                    self.assertEqual(m.store.state.wallets['xiuwei'],start+quantity*unit);self.assertFalse(any(i.template_id==child for i in m.store.state.items))
                    if tid==2490088:
                        gem=next(i for i in m.store.state.items if i.template_id==110603);before=deepcopy(m.store.state);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=gem.position,actor=m.actor,indices=(),amounts=());self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertFalse(any(i.guid==gem.guid for i in m.store.state.items));self.assertEqual(len(m.store.state.cultivation['jingmai']['gems']),len(before.cultivation['jingmai']['gems'])+1)
                        jade=next(i for i in m.store.state.items if i.template_id==3000007);self.assertEqual((jade.count,jade.flags),(500,1));guild=deepcopy(s.social.family_for(f.actor));silver=m.store.state.wallets['bound_silver'];raw=self.packet(f,donation.REQUEST,struct.pack('>BQi',donation.BAG,0,jade.position));packets=s.handle_request(donation.REQUEST,raw);ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==donation.RESULT);self.assertEqual(struct.unpack_from('>Qii',ack,12),(f.actor,donation.BAG,0),f.case.events[-3:]);updated=s.social.family_for(f.actor);self.assertEqual(updated['jade']-guild['jade'],2500);self.assertEqual(updated['members'][0]['contribution']-guild['members'][0]['contribution'],500);self.assertEqual(m.store.state.wallets['bound_silver']-silver,2500000);self.assertFalse(any(i.template_id==3000007 for i in m.store.state.items));want,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(donation.REQUEST,raw);self.unchanged(m,want,saved)
                    raw=self.packet(f,0x458c,struct.pack('>BBBBH',0,3,0,0,0));before=deepcopy(m.store.state);packets=s.handle_request(0x458c,raw);ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x458d);self.assertEqual(struct.unpack_from('>i',ack,12)[0],0);self.assertEqual(m.store.state.wallets['xiuwei'],before.wallets['xiuwei']-1)
                    want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.wallets,want.wallets);self.assertEqual(m.store.state.cultivation,want.cultivation);self.assertEqual(m.store.state.social,want.social)
            finally:s.close()

if __name__=='__main__':unittest.main()
