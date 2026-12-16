"""Original wire + real temp PurchaseStore replay/combat; no real game/save."""
import copy,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_native_identity_contracts as f
from achievement_catalog import catalog as achievement_catalog
from achievement_progress import Conditions
from native_identity_assassination import Assassination
import identity_assassination as rules
from identity_assassination_catalog import catalog
from native_purchase_store import PurchaseStore,Offer
from native_items import NormalItem
from skill_protocol import build_cast_visual_probe
from career_profiles import load_profiles
from native_mall_catalog import MallCatalog

class AssassinationTests(unittest.TestCase):
    def test_member_materials_and_reward_freeze_at_accept_grade(self):
        proposed=copy.deepcopy(self.store.state);proposed.wallets['points']=450000;self.store._commit(proposed)
        self.store.purchase(Offer('assassin.member-start',1002371,1,'points',200000,flags=1),1,'assassin-member')
        self.start();self.assertEqual(self.a.state['active']['member_multiple'],3)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==40102007),97)
        self.store.purchase(Offer('assassin.member-later',1002371,1,'points',250000,flags=1),1,'assassin-upgrade')
        self.assertEqual(self.c.membership.maximum_multiple(),4)
        self.begin();before=self.store.state.wallets.get('silver',0);self.kill();self.a.poll_replies()
        self.assertEqual(self.store.state.wallets['silver']-before,180000)
        saved=self.path.read_bytes();self.a.poll_replies();self.assertEqual(self.path.read_bytes(),saved)
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies;cls.profile=load_profiles(130)[5]
    choose=f.ContractRuntimeTests.choose
    def setUp(self):
        f.ContractRuntimeTests.setUp(self);self.choose(10)
        self.c.travel.location['map_id']=10011
        self.c.npcs.template=20104578
        self.c.identity_assassination_broker=lambda rid,point:rid==f.SERVICE and point['template_id']==20104578
        # Harness profile includes the original grant's active metadata; class
        # damage remains the original real Wudu pipeline below, not HP writing.
        self.c.profile['_identity_active_skills']=[dict(skill_id=2115001)]
        p=copy.deepcopy(self.store.state);p.items=[NormalItem(40102007,999,100,0)];self.store._commit(p)
        self.a=Assassination(self.host,terrain=self.terrain,monotonic=self.clock)
    def raw(self,mid,body,flow=1):return f.request(mid,body,flow)
    def start(self,task_id=35,flow=1):
        serial=rules.offer_serial(self.a.state,f.ACTOR,task_id,int(self.clock()))
        raw=self.raw(0x4848,struct.pack('>QQQ',serial,0,f.SERVICE),flow)
        self.assertEqual(self.a.handle_request(0x4848,raw),[])
        self.assertIsNotNone(self.a.pending);self.terrain.complete();out=self.a.poll_replies()
        self.assertTrue(self.a.state['active']);return raw,out
    def approach(self):
        p=self.a.combat.points['target'];self.terrain.pos=(p['x'],p['y'],1000,p['layer'])
        return self.a.poll_replies()
    def begin(self,flow=2):
        self.approach();rid=self.a.state['active']['target_rid']
        return self.a.handle_request(0x4849,self.raw(0x4849,struct.pack('>Q',rid),flow))
    def kill(self,flow=100):
        for i in(2,3,7,8):self.c.profile['fight'][i]=10_000_000
        self.c.profile['fight'][37]=1_000_000
        rid=self.a.state['active']['target_rid'];raw=f.cast(17121901,flow,rid)
        self.assertIsNone(self.a.preflight(0x172,raw))
        out=self.a.accepted([build_cast_visual_probe(17121901,f.ACTOR,flow,routine=0x101)])
        self.assertTrue(self.a.state['active']['death_receipt']);self.assertEqual(self.a.state['active']['hp'][0],0)
        return out
    def streak(self, state):
        requirement = achievement_catalog()['requirements']['274']
        return Conditions(state, self.c.role).value(requirement)
    def test_accept_true_point_original_cost_no_camp14_global_and_reload(self):
        raw,out=self.start();a=self.a.state['active']
        self.assertEqual((a['task_id'],a['template_id'],a['level']),(35,20107850,130))
        self.assertEqual(a['expires']-a['started'],10800);self.assertEqual(a['hp'],[32733,32733])
        self.assertEqual(self.store.state.items[0].count,99);self.assertEqual(self.a.state['daily_used'],1)
        self.assertEqual(self.a.combat.definitions['target']['camp'],14)
        # No 151 camp-info packet or alternate-global hostile update is sent.
        from camp_protocol import build_camp_info
        campmid=int.from_bytes(build_camp_info([0]*256,bytes(32),required_camp_ids=range(256))[4:8],'big')
        self.assertNotIn(campmid,[int.from_bytes(p[4:8],'big')for p in out])
        saved=self.path.read_bytes();reply=self.a.handle_request(0x4848,raw);self.assertEqual(saved,self.path.read_bytes())
        self.assertNotIn(0x485a,[int.from_bytes(p[4:8],'big')for p in reply])
        loaded=PurchaseStore(self.path,f.ACTOR,self.policies,wall_clock=self.clock);self.assertEqual(loaded.state,self.store.state)
    def test_native_mode_and_actual_combat_reward_exact_once(self):
        self.start();self.begin();self.assertTrue(self.a.state['active']['mode'])
        before=copy.deepcopy(self.store.state.wallets);expected=rules.terms(35,130)
        self.kill();self.a.poll_replies();self.assertFalse(self.a.state['active'])
        counters=self.store.state.achievements['counters']
        for rid in ('273','805','21036'):self.assertEqual(counters.get(rid),1)
        self.assertNotIn('21035',counters)
        legacy=copy.deepcopy(self.store.state)
        for rid in ('273','805','21036'):legacy.achievements['counters'].pop(rid)
        conditions=Conditions(legacy,dict(career=5,level=130))
        requirements=achievement_catalog()['requirements']
        for rid in ('273','805','21036'):
            self.assertEqual(conditions.value(requirements[rid]),1)
        self.assertIsNone(conditions.value(requirements['21035']))
        for k,v in expected['wallet_grants'].items():self.assertEqual(self.store.state.wallets.get(k,0)-before.get(k,0),v)
        for g in expected['grants']:
            self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==g['template_id']and i.flags==g['flags']),g['amount'])
        saved=self.path.read_bytes();self.a.poll_replies();self.assertEqual(saved,self.path.read_bytes())
        self.assertEqual(next(iter(self.a.state['completed'].values()))['outcome'],'success')
    def test_delayed_accepted_after_expiry_cannot_damage_or_spend_mp(self):
        self.start();self.begin();self.approach();a=self.a.state['active'];rid=a['target_rid']
        raw=f.cast(17121901,299,rid);self.assertIsNone(self.a.preflight(0x172,raw))
        before=copy.deepcopy(self.store.state);self.clock.now=a['expires']
        out=self.a.accepted([build_cast_visual_probe(17121901,f.ACTOR,299,routine=0x101)])
        self.assertNotIn(0x15f,[int.from_bytes(p[4:8],'big')for p in out])
        self.assertEqual(self.store.state.powers,before.powers);self.assertEqual(self.store.state.wallets,before.wallets)
        self.assertEqual(self.store.state.items,before.items);self.assertFalse(self.a.state['active'])
        self.assertEqual(next(iter(self.a.state['completed'].values()))['outcome'],'expired')
    def test_mode_not_begun_cannot_damage_or_fake_success(self):
        self.start();self.approach();rid=self.a.state['active']['target_rid']
        before=copy.deepcopy(self.store.state);out=self.a.preflight(0x172,f.cast(17121901,77,rid));self.assertTrue(out)
        self.assertEqual(before,self.store.state)
        with self.assertRaises(ValueError):rules.finish(self.a.state,int(self.clock()),'success')
        self.a.handle_request(0x4847,self.raw(0x4847,struct.pack('>QBI',f.ACTOR,0,1)+b'\0'+struct.pack('>QBQ',60000,0,f.SERVICE)))
        self.assertEqual(before,self.store.state)
    def test_broker_zero_unverified_missing_material_and_ground_no_charge(self):
        serial=rules.offer_serial(self.a.state,f.ACTOR,35,int(self.clock()));before=self.path.read_bytes()
        for npc in(0,f.SERVICE+1):self.a.handle_request(0x4848,self.raw(0x4848,struct.pack('>QQQ',serial,0,npc)))
        self.assertEqual(before,self.path.read_bytes())
        self.c.identity_assassination_broker=lambda *a:False
        self.a.handle_request(0x4848,self.raw(0x4848,struct.pack('>QQQ',serial,0,f.SERVICE)));self.assertIsNone(self.a.pending)
        self.c.identity_assassination_broker=lambda *a:True
        raw=self.raw(0x4848,struct.pack('>QQQ',serial,0,f.SERVICE));self.a.handle_request(0x4848,raw);self.terrain.complete(False)
        self.a.poll_replies();self.assertEqual(before,self.path.read_bytes())
        p=copy.deepcopy(self.store.state);p.items=[];self.store._commit(p);before=self.path.read_bytes()
        self.a.handle_request(0x4848,raw);self.terrain.complete();self.a.poll_replies();self.assertEqual(before,self.path.read_bytes())
    def test_accept_disk_failure_no_charge_same_request_retry(self):
        serial=rules.offer_serial(self.a.state,f.ACTOR,35,int(self.clock()));raw=self.raw(0x4848,struct.pack('>QQQ',serial,0,f.SERVICE))
        self.a.handle_request(0x4848,raw);self.terrain.complete();before=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.a.poll_replies()
        self.assertEqual(before,self.path.read_bytes());self.assertFalse(self.a.state['active']);self.assertFalse(self.a.combat.visible)
        self.a.handle_request(0x4848,raw);self.terrain.complete();self.a.poll_replies();self.assertEqual(self.a.state['daily_used'],1)
    def test_hit_disk_failure_hp_mp_and_receipts_retryable(self):
        self.start();self.begin();rid=self.a.state['active']['target_rid'];raw=f.cast(17121901,60,rid)
        self.a.preflight(0x172,raw);before=copy.deepcopy(self.store.state);registry=copy.deepcopy(self.a.combat.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.a.accepted([build_cast_visual_probe(17121901,f.ACTOR,60,routine=0x101)])
        self.assertEqual(before,self.store.state);self.assertEqual(registry,self.a.combat.state)
        self.a.accepted([build_cast_visual_probe(17121901,f.ACTOR,60,routine=0x101)])
        self.assertLess(self.a.state['active']['hp'][0],before.identity['activities']['assassination']['active']['hp'][0])
    def test_reward_disk_failure_preserves_owned_death_for_retry(self):
        self.start();self.begin();self.kill();before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.a.poll_replies()
        self.assertEqual(before,self.store.state);self.assertEqual(saved,self.path.read_bytes());self.assertTrue(self.a.state['active']['death_receipt'])
        self.assertFalse(self.streak(self.store.state))
        self.a.poll_replies();self.assertFalse(self.a.state['active'])
        counters=self.store.state.achievements['counters']
        for rid in ('273','805','21036'):self.assertEqual(counters.get(rid),1)
        self.assertNotIn('21035',counters)
        self.assertEqual(self.streak(self.store.state), 1)
        saved = self.path.read_bytes()
        self.a.poll_replies()
        self.assertEqual(saved, self.path.read_bytes())
        loaded = PurchaseStore(self.path, f.ACTOR, self.policies, wall_clock=self.clock)
        self.assertEqual(self.streak(loaded.state), 1)

    def test_giveup_breaks_assassination_streak(self):
        self.start()
        self.begin()
        self.kill()
        self.a.poll_replies()
        self.assertEqual(self.streak(self.store.state), 1)

        self.start(flow=3)
        self.begin(flow=4)
        active = self.a.state['active']
        raw = self.raw(0x484a, struct.pack('>Q', active['serial']), 5)
        self.a.handle_request(0x484a, raw)
        self.assertEqual(self.a.state['completed'][active['token']]['outcome'], 'giveup')
        self.assertEqual(self.streak(self.store.state), 0)

        self.start(flow=6)
        self.begin(flow=7)
        self.kill(flow=101)
        self.a.poll_replies()
        self.assertEqual(self.streak(self.store.state), 1)
        loaded = PurchaseStore(self.path, f.ACTOR, self.policies, wall_clock=self.clock)
        self.assertEqual(self.streak(loaded.state), 1)

    def test_giveup_restart_scene_death_and_deadline_no_reward(self):
        for how in('giveup','restart','scene','death','deadline'):
            if self.a.state['active']:self.a.close()
            self.c.npcs.scene='owned-scene';p=copy.deepcopy(self.store.state);p.powers[0]=(self.profile['fight'][0],)*2;self.store._commit(p)
            self.start(flow=self.flow);self.flow+=1;wallet=copy.deepcopy(self.store.state.wallets)
            if how=='giveup':
                serial=self.a.state['active']['serial'];self.a.handle_request(0x484a,self.raw(0x484a,struct.pack('>Q',serial),self.flow))
            elif how=='restart':self.a=Assassination(self.host,terrain=self.terrain,monotonic=self.clock);self.a.initial()
            else:
                if how=='scene':self.c.npcs.scene='changed'
                elif how=='death':
                    p=copy.deepcopy(self.store.state);p.powers[0]=(0,self.profile['fight'][0]);self.store._commit(p)
                else:self.clock.now=self.a.state['active']['expires']
                self.a.poll_replies()
            self.assertFalse(self.a.state['active']);self.assertEqual(wallet,self.store.state.wallets)
        self.assertEqual(self.a.state['daily_used'],5)
    def test_daily15_and_utc8_rollover_not_core_reset(self):
        for i in range(15):self.start(flow=i+1);self.a.close()
        self.assertEqual(self.a.state['daily_used'],15)
        self.assertEqual(rules.offers(self.a.state,f.ACTOR,130,10011,int(self.clock())),[])
        core=copy.deepcopy(self.store.state.identity['core']);self.choose(4);self.choose(10)
        self.assertEqual(self.a.state['daily_used'],15)
        self.clock.now=(rules.day(int(self.clock()))+1)*86400-28800
        self.start(flow=999);self.assertEqual(self.a.state['daily_used'],1)
    def test_old_accept_and_giveup_replay_do_not_reset_new_mode(self):
        accept,_=self.start();serial=self.a.state['active']['serial'];raw=self.raw(0x484a,struct.pack('>Q',serial),5)
        self.a.handle_request(0x484a,raw);self.start(flow=10);self.begin(flow=11)
        saved=self.path.read_bytes();current=copy.deepcopy(self.a.state['active'])
        for mid,packet in((0x4848,accept),(0x484a,raw)):
            reply=self.a.handle_request(mid,packet)
            self.assertNotIn(0x4855,[int.from_bytes(p[4:8],'big')for p in reply])
            self.assertNotIn(0x485b,[int.from_bytes(p[4:8],'big')for p in reply])
            self.assertEqual(saved,self.path.read_bytes());self.assertEqual(current,self.a.state['active'])
    def test_all_original_composition_sources_and_item_terms(self):
        c=catalog()
        for row in c.tasks.values():
            q=rules.terms(row['task_id'],130)
            for r in(*q['template_costs'],*q['grants']):self.assertIn(r['template_id'],self.policies)
        for nid in c.npcs:
            d=rules.compose(int(nid),130);self.assertGreater(d['hp'],0);self.assertEqual(d['camp'],14);self.assertEqual(d['attributes']['nTmplID'],0)
    def test_original_first_manual_talent_reachable_without_seed_exp(self):
        import identity_core
        role={'level':130,'gender':1};core=identity_core.initial_core(130,1,1000)
        q=identity_core.quote(role,core,dict(action='change',identity_id=10,identity_index=1),1000)
        q=identity_core.quote(role,q['progress'],dict(action='learn',identity_id=10,talent_id=49,talent_level=1),1000)
        self.assertEqual(q['costs'],dict(talent_exp=0,money=0,cultivation_exp=0,items=[]))
        self.assertEqual([e['param1']for e in q['effects']],[2115001,2116001,2119101,2119111])
        self.assertEqual(q['progress']['identities'][0]['talents'],[dict(talent_id=49,talent_level=1)])
    def test_unrecovered_assassin_percent_effect_not_false_flat_success(self):
        self.start();self.begin();rid=self.a.state['active']['target_rid'];before=copy.deepcopy(self.store.state)
        out=self.a.preflight(0x172,f.cast(2115001,250,rid));self.assertTrue(out);self.assertEqual(before,self.store.state)
        self.assertFalse(self.a.allows_activity_skill(2119001,rid))
    def test_broker_original_template_function103_exact_points_and_default(self):
        from identity_assassination_services import merge_world_catalog,broker_template
        worlds=merge_world_catalog({});self.assertEqual(len(worlds),8)
        self.assertEqual(sum(len(w[0]['npcs'])for w in worlds.values()),25)
        m,fns=worlds[10011];self.assertEqual([p['instance_id']for p in m['npcs']],[3687,3688])
        self.assertEqual(fns['npcs']['20104578']['unconditional_roots'],[2010457800])
        self.assertFalse(broker_template(20104718));del self.c.identity_assassination_broker
        self.start();self.assertTrue(self.a.state['active'])

if __name__=='__main__':unittest.main()
