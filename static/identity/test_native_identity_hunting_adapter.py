"""Temporary actual PurchaseStore replay; no live actor or real save access."""
import copy,json,random,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_identity import Identity
from native_identity_hunting import NativeHunting,ShotPolicy
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from native_items import EquipmentItem,response,build_update
from career_profiles import load_profiles
import identity_core,identity_hunting_protocol as wire,identity_hunting_resources as original
from identity_effects import compose_sources
from static.identity.test_native_identity_contracts import Clock,Terrain,Publishers,ACTOR,request

class HuntingAdapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies;cls.profile=load_profiles(130)[5]
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'only-temp-role.json'
        self.clock=Clock();self.clock.now=1000.;self.terrain=Terrain();profile=copy.deepcopy(self.profile);profile.setdefault('_ratings',{})['gongli']=20000
        self.store=PurchaseStore(self.path,ACTOR,self.policies,initial_powers={0:(profile['fight'][0],)*2,1:(10000,10000)},wall_clock=self.clock)
        mall=NS(actor=ACTOR,store=self.store,_restore=lambda:None,snapshot=lambda:build_update(self.store.state.items),money=lambda:response(99,bytes(4)))
        mall.snapshot_packets=lambda:[mall.snapshot()]
        self.entry_skills=NS(state=None,scope=None,clock=self.clock)
        self.c=NS(active=[NS(entry_skills=self.entry_skills),NS(),mall],role=dict(career=5,level=130,model='00000000'),session_nonce='hunting-test',scene_ready=True,
            instance_id=0,travel=NS(location={'map_id':10011}),npcs=Publishers(),profile=profile)
        self.events=[];self.host=Identity(self.c,lambda e,**k:self.events.append((e,k)),clock=self.clock,rng=random.Random(0))
        role=dict(level=130,gender='SEX_MALE');core=identity_core.quote(role,self.host.state['core'],dict(action='change',identity_id=7,identity_index=1),1000)['progress']
        # The real original zero-cost entry; no forced skill or free paid node.
        q=identity_core.quote(role,core,dict(action='learn',identity_id=7,talent_id=120,talent_level=1),1000)
        self.assertEqual(q['costs']['talent_exp'],0)
        # Real strict growth composition, rather than accepting an unhandled
        # No-Add skill in a dummy prepare_identity_profile callback.
        compose_sources(q['progress'],strict=True)
        p=copy.deepcopy(self.store.state);p.identity['core']=q['progress']
        p.equipped=[EquipmentItem(4021001,101,1,0,container=7,flags=1),EquipmentItem(4022001,102,2,0,container=7,flags=1,use_count=50)]
        self.store._commit(p)
        point=next(p for p in original.map_points(10011)if p['template_id']==30104001)
        self.terrain.pos=(point['x']-1000,point['y'],1000,0);self.point=point
        self.resources=NS(map_points=lambda mid:[copy.deepcopy(point)]if mid==10011 else[])
        self.rt=NativeHunting(self.host,terrain=self.terrain,policy=ShotPolicy(10000,2000,100,10000),resources=self.resources,monotonic=self.clock,
            reward_resolver=lambda entry,token:dict(source='original-drop-resolver',grants=[]))
        self.flow=1
    def send(self,kind):
        fields={k:0 for k in wire.FIELDS[kind]}
        if kind<2:fields['angle_x']=1.
        if kind>0:fields['strength']=9999.;fields['target']=999 # Untrusted target must not select target.
        raw=request(0x48e6,wire.request_payload(kind,fields),self.flow);self.flow+=1
        return self.rt.handle_request(0x48e6,raw)
    def spawn(self):
        self.rt.poll_replies();self.assertFalse(self.rt.visible);self.terrain.complete();self.clock.now+=.3
        out=self.rt.poll_replies();self.assertEqual(len(self.rt.visible),1)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x58d for p in out))
        return next(iter(self.rt.visible))
    def shot(self):
        self.send(0);self.clock.now+=2;return self.send(1)
    def enable_mount(self):
        self.entry_skills.scope=(ACTOR,self.c.travel.location['map_id'],self.c.npcs.scene,self.c.instance_id)
        self.entry_skills.state=dict(buffs={str(ACTOR):{'11017':dict(id=11017,until=self.clock.now+60,
            native=True,source=ACTOR,group=11017,serial=17)}},virtual={},combos={},air_until=0.,version=0,status={},windows={})
    def sync_achievements(self):
        self.c.fitting_lottery=NS(shop=NS(completed_achievements=lambda:{}))
        self.c.cultivation=NS(_condition_state_sent=True)
        self.c.social=NS(family_for=lambda actor:None,achievement_family_context=lambda:(None,None))
        self.c.profile['_ratings']['zhanli']=0
        from native_achievements import Achievements
        return Achievements(self.c,lambda *a,**kw:None).sync()
    def test_actual_arrows_damage_lifecycle_and_reload(self):
        initial=copy.deepcopy(self.store.state.identity);rid=self.spawn();self.rt.handle_request(0x172,self.mode_packet());out=self.shot();self.assertTrue(self.rt.owns_target(rid))
        self.assertEqual(next(i.use_count for i in self.store.state.equipped if i.position==2),49)
        life=self.rt.state['animals'][str(rid)+':1'];self.assertEqual(life['hp'],300)
        self.assertNotIn('21042',self.store.state.achievements.get('counters',{}))
        self.assertNotIn('790',self.store.state.achievements.get('counters',{}))
        self.assertEqual(int.from_bytes(out[0][4:8],'big'),0x3e82)
        self.assertEqual(self.store.state.identity['vitality']['current'],initial['vitality']['current'])
        self.shot();self.assertTrue(self.rt.state['animals'][str(rid)+':1']['dead'])
        self.assertEqual(self.store.state.achievements['counters']['21042'],1)
        self.assertNotIn('790',self.store.state.achievements['counters'])
        self.assertEqual(self.store.state.identity['vitality']['current'],initial['vitality']['current']-5)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][5]['practice_value'],5)
        self.assertEqual(self.store.state.identity['core']['talent_exp']['exp'],initial['core']['talent_exp']['exp']+30)
        self.assertEqual(next(i.use_count for i in self.store.state.equipped if i.position==2),48)
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock);self.assertEqual(loaded.state,self.store.state)
        self.assertEqual(loaded.state.achievements['counters']['21042'],1)
        from achievement_catalog import catalog as achievements
        from achievement_progress import Conditions
        self.assertTrue(Conditions(loaded.state,self.host.role).eligible(
            achievements()['definitions']['21055'],int(self.clock.now)))
        from achievement_protocol import build_requirement_value
        synced=self.sync_achievements()
        self.assertIn(build_requirement_value(21042,1),synced)
        ready=next(packet for packet in synced if int.from_bytes(packet[4:8],'big')==0x1d79)
        count,=struct.unpack_from('>i',ready,12)
        self.assertIn(21042,struct.unpack_from(f'>{count}I',ready,16))
        self.assertNotIn('790',loaded.state.achievements['counters'])
        self.assertFalse(Conditions(loaded.state,self.host.role).eligible(
            achievements()['definitions']['349'],int(self.clock.now)))
        self.clock.now+=4;out=self.rt.poll_replies();self.assertFalse(self.rt.visible)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x597 for p in out))
    def test_horseback_shooting_death_counts_condition_790_atomically(self):
        self.spawn();self.enable_mount();self.rt.handle_request(0x172,self.mode_packet());self.shot()
        self.assertNotIn('790',self.store.state.achievements.get('counters',{}))
        self.shot()
        self.assertEqual(self.store.state.achievements['counters']['21042'],1)
        self.assertEqual(self.store.state.achievements['counters']['790'],1)
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        from achievement_catalog import catalog as achievements
        from achievement_progress import Conditions
        self.assertTrue(Conditions(loaded.state,self.host.role).eligible(
            achievements()['definitions']['349'],int(self.clock.now)))
        from achievement_protocol import build_requirement_value
        synced=self.sync_achievements()
        self.assertIn(build_requirement_value(790,1),synced)
        ready=next(packet for packet in synced if int.from_bytes(packet[4:8],'big')==0x1d79)
        count,=struct.unpack_from('>i',ready,12)
        self.assertIn(790,struct.unpack_from(f'>{count}I',ready,16))
    def test_riding_without_hunting_mode_does_not_count_condition_790(self):
        self.spawn();self.enable_mount();self.shot();self.shot()
        self.assertEqual(self.store.state.achievements['counters']['21042'],1)
        self.assertNotIn('790',self.store.state.achievements['counters'])
    def test_native_success_has_no_economic_authority_or_ammo_debit(self):
        self.spawn();before=self.path.read_bytes();out=self.send(2)
        self.assertEqual(before,self.path.read_bytes());self.assertEqual(int.from_bytes(out[0][4:8],'big'),0x48e7)
    def mode_packet(self,spell=910035,owner=ACTOR):
        raw=request(0x172,struct.pack('>IIHBffQB',spell,spell,12,3,0.,0.,0,0),100)
        return raw[:16]+owner.to_bytes(8,'big')+raw[24:]
    def test_real_native_entry_exact_skill_buff_and_scene_revoke_without_economic_write(self):
        raw=self.mode_packet();before=self.path.read_bytes();out=self.rt.handle_request(0x172,raw)
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in out],[0x15f,0x161])
        self.assertEqual(int.from_bytes(out[1][24:28],'big'),1140)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(self.rt.handle_request(0x172,raw),out)
        self.rt.poll_replies();self.assertIsNotNone(self.rt.mode) # First point load must not revoke freshly entered mode.
        self.c.npcs.scene='another-scene';out=self.rt.poll_replies() # Poll throttle.
        self.clock.now+=.3;out+=self.rt.poll_replies()
        self.assertIsNone(self.rt.mode);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in out))
    def test_entry_requires_original_talent_tools_owner_and_exact_handler(self):
        self.assertIsNone(self.rt.handle_request(0x172,self.mode_packet(910034)))
        self.assertEqual(self.rt.handle_request(0x172,self.mode_packet(owner=ACTOR+1)),[])
        p=copy.deepcopy(self.store.state);p.equipped=[];self.store._commit(p)
        out=self.rt.handle_request(0x172,self.mode_packet());self.assertIsNone(self.rt.mode)
        self.assertFalse(any(int.from_bytes(x[4:8],'big')==0x161 for x in out))
    def test_lethal_insufficient_vitality_preserves_arrow_hp_reward_and_practice(self):
        self.spawn();self.shot();p=copy.deepcopy(self.store.state);p.identity['vitality']['current']=4;self.store._commit(p)
        before=copy.deepcopy(self.store.state);self.shot()
        self.assertEqual(self.store.state.equipped,before.equipped)
        self.assertEqual(self.rt.state['animals'],before.identity['activities']['hunting']['animals'])
        self.assertEqual(self.store.state.items,before.items)
        self.assertEqual(self.store.state.identity['activities']['practice'],before.identity['activities']['practice'])
        self.assertEqual(self.store.state.identity['vitality']['current'],4)
    def test_lethal_io_failure_rolls_back_practice_vitality_and_retry_charges_once(self):
        self.spawn();self.shot();self.send(0);self.clock.now+=2;before=copy.deepcopy(self.store.state)
        self.assertNotIn('21042',before.achievements.get('counters',{}))
        fields={k:0 for k in wire.FIELDS[1]};fields['angle_x']=1.;packet=request(0x48e6,wire.request_payload(1,fields),123)
        with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk')):
            with self.assertRaises(OSError):self.rt.handle_request(0x48e6,packet)
        self.assertEqual(self.store.state,before)
        self.assertNotIn('21042',self.store.state.achievements.get('counters',{}))
        self.rt.handle_request(0x48e6,packet)
        self.assertEqual(self.store.state.identity['vitality']['current'],before.identity['vitality']['current']-5)
        self.assertEqual(self.store.state.identity['activities']['practice']['rows'][5]['practice_value'],5)
        self.assertEqual(self.store.state.achievements['counters']['21042'],1)
        self.assertNotIn('790',self.store.state.achievements['counters'])
        after=self.path.read_bytes();self.rt.handle_request(0x48e6,packet);self.assertEqual(self.path.read_bytes(),after)
        self.assertEqual(self.store.state.achievements['counters']['21042'],1)
    def test_explicit_local_single_material_quote_commits_with_death_and_arrow(self):
        # Temporary fixture exercises a proposed LOCAL reward. It is not a
        # claim that DROP_Shenfen_Liehu01 was decoded or approved for live use.
        self.rt.reward_resolver=lambda entry,token:dict(source='offline-hunting-single-original-material-v1',
            grants=[dict(template_id=530032,amount=1,flags=1)])
        self.spawn();self.shot();self.assertEqual(self.store.state.items,[])
        self.shot();self.assertEqual([(i.template_id,i.count,i.flags)for i in self.store.state.items],[(530032,1,1)])
        before=self.path.read_bytes();self.send(2);self.assertEqual(before,self.path.read_bytes())
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
        self.assertEqual(loaded.state,self.store.state);self.assertEqual(next(i.use_count for i in loaded.state.equipped if i.position==2),48)
    def test_io_failure_rolls_back_ammo_hp_receipts_then_same_release_retries(self):
        self.spawn();self.send(0);self.clock.now+=2;before=copy.deepcopy(self.store.state);raw=self.path.read_bytes()
        fields={k:0 for k in wire.FIELDS[1]};fields['angle_x']=1.;body=wire.request_payload(1,fields)
        packet=request(0x48e6,body,99)
        with patch('native_purchase_store.os.replace',side_effect=OSError('temp disk unavailable')):
            with self.assertRaises(OSError):self.rt.handle_request(0x48e6,packet)
        self.assertEqual(raw,self.path.read_bytes());self.assertEqual(before,self.store.state)
        self.rt.handle_request(0x48e6,packet)
        self.assertEqual(next(i.use_count for i in self.store.state.equipped if i.position==2),49)
        done=self.path.read_bytes();self.rt.handle_request(0x48e6,packet);self.assertEqual(done,self.path.read_bytes())
    def test_scene_cancel_preserves_ammo_and_no_reload_refill(self):
        self.spawn();self.send(0);self.c.npcs.scene='changed';self.clock.now+=1;self.rt.poll_replies()
        self.assertEqual(self.rt.state['pending'],{});self.assertEqual(next(i.use_count for i in self.store.state.equipped if i.position==2),50)
        self.assertFalse(self.rt.visible)
    def test_no_ground_no_actor_and_bounded_nearby_generation(self):
        self.rt.poll_replies();self.terrain.complete(False);self.clock.now+=.3;self.rt.poll_replies();self.assertFalse(self.rt.visible)
        self.assertEqual(self.store.state.items,[])
    def test_actual_terrain_contract_allows_fractional_physical_height(self):
        self.rt.poll_replies();self.terrain.complete()
        for result in self.terrain.results.values():
            for row in result['points']:row['physical_z']=1000.75
        self.clock.now+=.3;self.rt.poll_replies();self.assertEqual(len(self.rt.visible),1)
        self.assertEqual(self.rt.targets()[0]['position'][2],1000)
        self.shot();self.assertEqual(next(i.use_count for i in self.store.state.equipped if i.position==2),49)
    def test_original_catalog_excludes_lord_and_alias_uses_original_animal_id(self):
        self.assertEqual(original.coverage()['definitions'],63)
        with self.assertRaises(ValueError):original.definition(30105011)
        self.assertEqual(original.definition(30104038)['animal_id'],30104017)
        self.assertEqual(original.initial_uses(4022001),50);self.assertEqual(original.initial_uses(4022008),100)

if __name__=='__main__':unittest.main()
