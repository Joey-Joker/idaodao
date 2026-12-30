"""Real temp store/Travel journal + original city codecs, no game/process."""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_native_identity_contracts as f
from native_identity_city import City
from native_travel import Travel
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from career_profiles import load_profiles
import identity_city as rules

class CityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies;cls.profile=load_profiles(130)[5]
    choose=f.ContractRuntimeTests.choose
    def setUp(self):
        f.ContractRuntimeTests.setUp(self)
        self.mall.snapshot_packets=lambda:[self.mall.snapshot()]
        self.scene_calls=[]
        def begin(target,*,prepare,instance_id=0):
            self.scene_calls.append((copy.deepcopy(target),prepare,instance_id))
            # Existing main thread owns actual3FD actor encoding. The fixture
            # records its arguments; it never fabricates a client-readable3FD.
            if not prepare:self.c.instance_id=instance_id;self.c.npcs.scene='owned-city-scene';self.c.scene_ready=False
            return []
        origin=dict(map_id=10011,x=250802,y=232904,z=500,layer=0,direction=0)
        self.travel=Travel(self.mall,dict(actor_id=f.ACTOR),self.c.session_nonce,lambda *a,**k:None,begin,origin,terrain=self.terrain,clock=self.clock)
        self.c.travel=self.travel;self.a=City(self.host,terrain=self.terrain,monotonic=self.clock)
    def raw(self,mid,body,flow=1):return f.request(mid,body,flow)
    def select(self,npc=26000102,flow=1):
        return self.a.handle_request(0x8af8,self.raw(0x8af8,struct.pack('>2i',260001,npc),flow))
    def attributes(self,values=(3,6,2,4),flow=2):
        return self.a.handle_request(0x8ad7,self.raw(0x8ad7,struct.pack('>6i',260001,26000102,*values),flow))
    def enter(self):
        self.select();self.attributes();self.enter_raw=self.raw(0x8ad9,bytes(4),3)
        reply=self.a.handle_request(0x8ad9,self.enter_raw)
        self.assertIsNotNone(self.store.state.travel['instance']);self.assertIsNotNone(self.store.state.travel['pending'])
        self.assertTrue(self.travel.loaded(202618,self.c.npcs.scene));self.c.scene_ready=True
        return reply
    def start(self,units=5,flow=4):
        p=rules.catalog().job(277001)['point'];self.terrain.pos=(p['x'],p['y'],1000,0)
        raw=self.raw(0x8b3b,struct.pack('>2i',277001,units),flow)
        reply=self.a.handle_request(0x8b3b,raw);self.assertEqual(reply,[]);self.assertIsNotNone(self.a.pending)
        self.terrain.complete();out=self.a.poll_replies();self.assertEqual(rules.current(self.a.state)['job']['status'],'running')
        return raw,out
    def tick(self,seconds):
        out=[]
        for _ in range(seconds):self.clock.now+=1;out.extend(self.a.poll_replies())
        return out
    def reward(self,flow=5):
        raw=self.raw(0x8b3f,struct.pack('>i',277001),flow);return raw,self.a.handle_request(0x8b3f,raw)
    def test_true_role_attr_native_transfer_and_private_journal_reload(self):
        reply=self.enter();context=self.store.state.travel['instance']
        self.assertEqual((context['plane_id'],context['map_id']),(202618,202618))
        self.assertEqual((self.travel.location['x'],self.travel.location['y'],self.travel.location['z']),(172100,85800,0))
        self.assertEqual(context['origin']['map_id'],10011);self.assertEqual(context['phase'],'active')
        self.assertIn(0x8ada,[int.from_bytes(p[4:8],'big')for p in reply]);self.assertEqual(len(self.scene_calls),2)
        self.assertEqual(self.a.state['selected'],26000102);self.assertEqual(rules.current(self.a.state)['energy'],300)
        loaded=PurchaseStore(self.path,f.ACTOR,self.policies,wall_clock=self.clock);self.assertEqual(loaded.state,self.store.state)
    def test_actual_five_connected_minutes_private_coin_and_points_once(self):
        self.enter();self.start();wallet=copy.deepcopy(self.store.state.wallets);bag=copy.deepcopy(self.store.state.items)
        vitality=copy.deepcopy(self.host.state['vitality']);self.tick(299)
        r=rules.current(self.a.state);self.assertEqual(r['job']['completed'],4)
        self.reward();self.assertEqual(rules.current(self.a.state)['items'],{})
        self.tick(1);r=rules.current(self.a.state);self.assertEqual(r['job']['status'],'claimable');self.assertEqual(r['energy'],295)
        raw,out=self.reward(50);r=rules.current(self.a.state)
        self.assertEqual(r['items'],{'99001':10});self.assertEqual(r['skills']['277001']['points'],5);self.assertEqual(r['job'],{})
        self.assertEqual(self.store.state.wallets,wallet);self.assertEqual(self.store.state.items,bag)
        self.assertEqual((self.host.state['vitality']['current'],self.host.state['vitality']['maximum']),(vitality['current'],vitality['maximum']))
        saved=self.path.read_bytes();self.a.handle_request(0x8b3f,raw);self.assertEqual(self.path.read_bytes(),saved)
        loaded=PurchaseStore(self.path,f.ACTOR,self.policies,wall_clock=self.clock);self.assertEqual(loaded.state,self.store.state)
    def test_same_live_scene_initial_does_not_cancel_current_round_but_new_session_does(self):
        self.enter();self.start();self.tick(60);saved=self.path.read_bytes()
        self.a.initial();self.assertEqual(saved,self.path.read_bytes());self.assertEqual(rules.current(self.a.state)['job']['status'],'running')
        # Native initial/full sync may be retransmitted; a newly constructed
        # adapter still represents a real reconnect and must revoke old work.
        new=City(self.host,terrain=self.terrain,monotonic=self.clock);new.initial()
        self.assertEqual(rules.current(new.state)['job'],{});self.assertEqual(rules.current(new.state)['energy'],299)
    def test_native_locked_third_role_bad_attrs_no_progress_mint(self):
        before=self.path.read_bytes();self.select(26000103)
        self.assertEqual(before,self.path.read_bytes());self.assertEqual(self.a.state['selected'],0)
        self.select();before=self.path.read_bytes();self.attributes((16,0,0,0));self.assertEqual(before,self.path.read_bytes())
        self.a.handle_request(0x8ad9,self.raw(0x8ad9,bytes(4)));self.assertIsNone(self.store.state.travel['instance'])
    def test_entry_disk_failure_cannot_emit_success_or_reserve_scene(self):
        self.select();self.attributes();before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.a.handle_request(0x8ad9,self.raw(0x8ad9,bytes(4),30))
        self.assertEqual(before,self.store.state);self.assertEqual(saved,self.path.read_bytes());self.assertEqual(self.c.instance_id,0)
        self.assertEqual(len(self.scene_calls),1);self.assertTrue(self.scene_calls[0][1])
    def test_start_ground_disk_and_actual_location_fences_no_energy_loss(self):
        self.enter();p=rules.catalog().job(277001)['point'];self.terrain.pos=(p['x'],p['y'],1000,0)
        raw=self.raw(0x8b3b,struct.pack('>2i',277001,5));before=self.path.read_bytes()
        self.a.handle_request(0x8b3b,raw);self.terrain.complete(False);self.a.poll_replies();self.assertEqual(before,self.path.read_bytes())
        self.a.handle_request(0x8b3b,raw);self.terrain.complete();self.terrain.pos=(p['x']+1000,p['y'],1000,0)
        self.a.poll_replies();self.assertEqual(before,self.path.read_bytes())
        self.terrain.pos=(p['x'],p['y'],1000,0);self.a.handle_request(0x8b3b,raw);self.terrain.complete()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.a.poll_replies()
        self.assertEqual(before,self.path.read_bytes());self.assertFalse(rules.current(self.a.state)['job'])
    def test_per_unit_disk_failure_retries_without_double_charge(self):
        self.enter();self.start();self.tick(59);before=copy.deepcopy(self.store.state);saved=self.path.read_bytes();self.clock.now+=1
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.a.poll_replies()
        self.assertEqual(before,self.store.state);self.assertEqual(saved,self.path.read_bytes())
        self.a.poll_replies();r=rules.current(self.a.state);self.assertEqual((r['energy'],r['job']['completed']),(299,1))
    def test_reward_disk_failure_no_coin_or_points_or_receipt_then_retry(self):
        self.enter();self.start();self.tick(300);before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.reward()
        self.assertEqual(before,self.store.state);self.assertEqual(saved,self.path.read_bytes())
        self.reward();self.assertEqual(rules.current(self.a.state)['items'],{'99001':10})
    def test_scene_death_distance_and_restart_under_min_no_reward_keeps_spent_energy(self):
        for how in('scene','death','distance','restart'):
            if self.store.state.travel.get('instance')is None:self.enter()
            self.c.npcs.scene='owned-city-scene';self.c.scene_ready=True
            p=copy.deepcopy(self.store.state);p.powers[0]=(self.profile['fight'][0],)*2;self.store._commit(p)
            self.start(flow=self.flow);self.flow+=1;self.tick(120);r=rules.current(self.a.state);energy=r['energy']
            if how=='scene':self.c.npcs.scene='other'
            elif how=='death':
                p=copy.deepcopy(self.store.state);p.powers[0]=(0,self.profile['fight'][0]);self.store._commit(p)
            elif how=='distance':self.terrain.pos=(0,0,1000,0)
            else:self.a=City(self.host,terrain=self.terrain,monotonic=self.clock);self.a.initial()
            if how!='restart':self.a.poll_replies()
            r=rules.current(self.a.state);self.assertFalse(r['job']);self.assertEqual(r['energy'],energy);self.assertFalse(r['items'])
    def test_manual_stop_after_min_claimable_and_replay_cannot_refill_old_work(self):
        self.enter();start,_=self.start(10);self.tick(300)
        stop=self.raw(0x8b3d,struct.pack('>2i',277001,1),42);self.a.handle_request(0x8b3d,stop)
        self.assertEqual(rules.current(self.a.state)['job']['status'],'claimable');self.reward(44)
        self.start(5,flow=45);r=copy.deepcopy(rules.current(self.a.state));saved=self.path.read_bytes()
        for mid,raw in((0x8b3b,start),(0x8b3d,stop)):
            self.a.handle_request(mid,raw);self.assertEqual(saved,self.path.read_bytes());self.assertEqual(rules.current(self.a.state),r)
    def test_offline_time_jump_not_work_credit_and_idle_original_recovery(self):
        self.enter();self.start();self.clock.now+=10000;self.a.poll_replies()
        r=rules.current(self.a.state);self.assertEqual(r['job']['completed'],0);self.assertEqual(r['energy'],300)
        self.tick(58);self.assertEqual(rules.current(self.a.state)['energy'],299)
        self.a.close();self.clock.now+=5;self.a.poll_replies();self.assertEqual(rules.current(self.a.state)['energy'],299)
        self.clock.now+=1;self.a.poll_replies();self.assertEqual(rules.current(self.a.state)['energy'],300)
    def test_role_energy_not_refilled_by_reselect_or_reset_requests(self):
        self.enter();self.start();self.tick(60);self.a.close();before=self.path.read_bytes()
        for mid,body in((0x8ae7,struct.pack('>2i',260001,26000102)),(0x8af2,struct.pack('>3i',1,260001,26000102))):
            self.a.handle_request(mid,self.raw(mid,body));self.assertEqual(before,self.path.read_bytes())
        # Actual original return journal, not deleting private progress.
        context=self.store.state.travel['instance'];target=context['origin'];self.travel.change_instance(target,None,'a'*64,[])
        self.travel.loaded(target['map_id'],'return-scene');self.c.scene_ready=True
        self.select(26000101,90);self.select(26000102,91)
        self.assertEqual(rules.current(self.a.state)['energy'],299)
    def test_original_malformed_or_missing_work_points_not_guessed(self):
        self.enter()
        for wid in(277002,277006):
            with self.assertRaises(ValueError):rules.catalog().job(wid)
        self.assertEqual(rules.catalog().roles[26000103]['unlocked'],'0')
    def test_original_generic_return_actual_travel_rollback_and_replay(self):
        self.enter();self.start();self.tick(120);energy=rules.current(self.a.state)['energy']
        raw=self.raw(0x4e2f,bytes(4),400);out=self.a.handle_request(0x4e2f,raw)
        self.assertIn(0x4e30,[int.from_bytes(p[4:8],'big')for p in out]);self.assertEqual(self.travel.location['map_id'],10011)
        self.assertIsNone(self.store.state.travel['instance']);self.assertFalse(rules.current(self.a.state)['job'])
        self.assertEqual(rules.current(self.a.state)['energy'],energy);self.assertFalse(rules.current(self.a.state)['items'])
        self.assertTrue(self.travel.loaded(10011,'return-scene'));saved=self.path.read_bytes()
        self.assertTrue(self.a.owns_exit_receipt(0x4e2f,raw))
        self.assertFalse(self.a.owns_exit_receipt(0x4e2f,raw[:16]+(f.ACTOR+1).to_bytes(8,'big')+raw[24:]))
        self.assertFalse(self.a.owns_exit_receipt(0x4e2f,self.raw(0x4e2f,bytes(4),401)))
        out=self.a.handle_request(0x4e2f,raw);self.assertEqual(saved,self.path.read_bytes());self.assertEqual(len(out),1)
    def test_original_waypoint_exit_not_arbitrary_map_and_entry_timeout_returns(self):
        self.enter();before=self.path.read_bytes()
        self.a.handle_request(0xcab,self.raw(0xcab,struct.pack('>3i',0,10001,0),500));self.assertEqual(before,self.path.read_bytes())
        self.a.handle_request(0xcab,self.raw(0xcab,struct.pack('>3i',0,10011,0),501))
        self.assertEqual(self.travel.location['map_id'],10011);self.assertIsNone(self.store.state.travel['instance'])
        # The existing load deadline journal can restore its previous private
        # context if leaving fails; no false completed travel is fabricated.
        self.clock.now+=61;self.travel.poll_replies();self.assertEqual(self.travel.location['map_id'],202618)
        self.assertIsNotNone(self.store.state.travel['instance'])
    def test_original_noon_scenery_own_sources_grounded_noncombat_bounded(self):
        from identity_city_scenery import CityScenery,catalog
        self.enter();self.terrain.pos=(223255,92208,1000,0);scenery=CityScenery(self.a)
        self.assertEqual(len(catalog()['rows']),45);self.assertEqual(scenery.poll_replies(),[])
        self.terrain.complete();out=scenery.poll_replies()
        self.assertTrue(out);self.assertLessEqual(len(scenery.visible),24);self.assertNotIn('26000102',scenery.visible)
        self.assertTrue(all(int.from_bytes(p[4:8],'big')==0x58d for p in out))
        self.assertEqual(scenery.poll_replies(),[])
        self.c.npcs.scene='other-scene';leaves=scenery.poll_replies()
        self.assertTrue(all(int.from_bytes(p[4:8],'big')==0x597 for p in leaves));self.assertFalse(scenery.visible)
    def test_noon_scenery_wrong_ground_scope_never_spawns(self):
        from identity_city_scenery import CityScenery
        self.enter();self.terrain.pos=(223255,92208,1000,0);scenery=CityScenery(self.a);scenery.poll_replies();self.terrain.complete()
        token,_,_=self.terrain.calls[-1];self.terrain.results[token]['actor']=str(f.ACTOR+1)
        self.assertEqual(scenery.poll_replies(),[]);self.assertFalse(scenery.visible)

if __name__=='__main__':unittest.main()
