"""Real normal172/Skills/cost/hit flows for Entry and ordinary drinking."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import test_entry_world as public_fixture
from static.combat import audit_normal_skill_routes as private_fixture
from static.world_mobs import test_world_mob_runtime as world_fixture
from native_gameplay import Skills
from native_movement_state import MovementState
from native_item_effects import ItemEffects
from native_shenbing_passive_entry import bind
from native_shenbing_combat_runtime import runtime_part
from native_entry_world import authority as public_authority
from native_entry_runtime import authority as private_authority
from native_career_enhancements import enhance_profile
from career_profiles import load_profiles


class RoutedGodTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        public_fixture.WorldEntryTests.setUpClass();private_fixture.fixture.RuntimeTests.setUpClass()
        cls.profiles=load_profiles(130)
    def setup_profile(self,career):
        profile=copy.deepcopy(self.profiles[career]);profile['fight'][0]=1000;profile['powers'][0]=1000
        return profile
    def progress(self,store):
        proposed=copy.deepcopy(store.state);proposed.powers[0]=(100,1000)
        proposed.shenbing['rows'][11]=dict(level=32,zhiliao={},zhuhun=1);store._commit(proposed)
    def public(self,career,description_semantics=False):
        f=public_fixture.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        c=f.c;w=f.w;c.profile=self.setup_profile(career)
        if description_semantics:
            c.profile['_description_semantics_enabled']=True;c.profile=enhance_profile(c.profile)
        c.npcs.scene=w.scene='a'*32;w.state['scene']=w.scene
        for mob in w.state['mobs'].values():
            mob['scene']=w.scene;mob['hp']=(max(1,mob['hp'][1]*25//100),mob['hp'][1])
            w.entries[mob['point_id']]['hp']=mob['hp']
        self.progress(f.f.store)
        effect=ItemEffects(world_fixture.ACTOR,{**f.effect.powers,**f.f.store.state.powers},clock=f.f.clock)
        c.active[1].bag.effect_handler=effect
        skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,profile=c.profile,actor=world_fixture.ACTOR,
            clock=f.f.clock,movement=MovementState(world_fixture.ACTOR,f.f.terrain.pos))
        skills.skillbar.root=Path(f.f.tmp.name);skills.skillbar.path=Path(f.f.tmp.name)/'route.skillbar.json'
        skills.bind_power_effect(effect);c.active[0]=skills;f.skills=skills
        bind(skills.entry_skills,f.f.store,session_nonce='public',wall_clock=lambda:1000.)
        skills.entry_skills.bind_authority(lambda a,p:public_authority(w,a,p))
        return f,skills
    def private(self,career):
        case=private_fixture.RouteCase(self.setup_profile(career));self.addCleanup(case.close)
        case.c.npcs.scene=case.r.scene='b'*32
        self.progress(case.store);case.effect.powers.update(case.store.state.powers)
        b=case.r.boss;b['hp']=(max(1,b['hp'][1]*25//100),b['hp'][1])
        proposed=copy.deepcopy(case.store.state);proposed.travel['instance']['hp'][str(b['actor'])]=list(b['hp']);case.store._commit(proposed)
        bind(case.skills.entry_skills,case.store,session_nonce='private',wall_clock=lambda:1000.)
        case.skills.entry_skills.bind_authority(lambda a,p:private_authority(case.r,a,p))
        return case
    def run_hit(self,public,ordinary):
        import native_shenbing_hit
        plans=[];original=native_shenbing_hit.quote
        def record(*args,**kw):
            plan=original(*args,**kw);plans.append(plan);return plan
        sid=17121901 if ordinary else 12104001
        if public:
            f,skills=self.public(5 if ordinary else 7);store=f.f.store
            self.assertEqual(skills.entry_skills.handles(sid),not ordinary)
            with patch('native_shenbing_hit.quote',side_effect=record):
                f.route(sid,201);f.drain(5)
        else:
            case=self.private(5 if ordinary else 7);store=case.store
            self.assertEqual(case.skills.entry_skills.handles(sid),not ordinary)
            with patch('native_shenbing_hit.quote',side_effect=record):
                case.route(sid,201);case.drain()
        self.assertTrue(plans,'actual hit path did not execute drinking quote')
        self.assertTrue(any(p['shenbing_drinking']['operations']for p in plans))
        self.assertEqual(store.state.powers[0],(1000,1000))
        rose=runtime_part(store.state.shenbing_runtime,'rose',actor=store.actor)
        self.assertEqual(rose['last_cast_serial'],1);self.assertEqual(rose['ready_at'],1030.)
    def test_public_entry_actual_cast_damage_and_single_heal(self):self.run_hit(True,False)
    def test_private_entry_actual_cast_damage_and_single_heal(self):self.run_hit(False,False)
    def test_public_ordinary_actual_cast_damage_and_single_heal(self):self.run_hit(True,True)
    def test_private_ordinary_actual_cast_damage_and_single_heal(self):self.run_hit(False,True)
    def test_shaolin_bodhi_actual_entry_commits_independent_rose_ledger_once(self):
        f,skills=self.public(6,description_semantics=True);store=f.f.store;sid=11003101
        self.assertTrue(skills.entry_skills.handles(sid))
        f.route(sid,401);f.drain(5)
        rose=runtime_part(store.state.shenbing_runtime,'rose',actor=store.actor)
        self.assertEqual(rose['last_cast_serial'],1)
        self.assertEqual(rose['ready_at'],1030.)
        self.assertEqual(store.state.powers[0],(1000,1000))
        self.assertEqual(skills.entry_skills.effect.powers[0],(1000,1000))
        state=copy.deepcopy(store.state)
        f.route(sid,401);f.drain(2)
        self.assertEqual(store.state,state)
        f.route(11015001,402);f.drain(5)
        self.assertEqual(runtime_part(store.state.shenbing_runtime,'rose',actor=store.actor),rose)
    def test_shaolin_bodhi_public_heal_failed_store_then_same_flow_retry_once(self):
        f,skills=self.public(6,description_semantics=True);store=f.f.store;e=skills.entry_skills
        bridge=e.shenbing_passive_entry
        before=copy.deepcopy((e.state,f.w.state,f.w.cooldowns,e.effect.powers,store.state,bridge._last_installed))
        saved=store.path.read_bytes()
        with patch.object(store,'_commit',side_effect=OSError('少林公共神兵回血存档失败')):
            f.route(11003101,403)
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual((e.state,f.w.state,f.w.cooldowns,e.effect.powers,store.state,bridge._last_installed),before)
        self.assertEqual(store.path.read_bytes(),saved)
        with patch.object(store,'_commit',wraps=store._commit)as saves:
            f.route(11003101,403)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(saves.call_count,1)
        self.assertEqual(store.state.powers[0],(1000,1000));self.assertEqual(e.effect.powers[0],(1000,1000))
        rose=runtime_part(store.state.shenbing_runtime,'rose',actor=store.actor)
        self.assertEqual((rose['last_cast_serial'],rose['ready_at'],bridge._last_installed),(1,1030.,1))
        self.assertEqual(len(rose['events']),1)
        before=copy.deepcopy((e.state,f.w.state,f.w.cooldowns,e.effect.powers,store.state,bridge._last_installed))
        saved=store.path.read_bytes()
        with patch.object(store,'_commit',wraps=store._commit)as saves:
            f.route(11003101,403)
        self.assertEqual(saves.call_count,0)
        self.assertEqual((e.state,f.w.state,f.w.cooldowns,e.effect.powers,store.state,bridge._last_installed),before)
        self.assertEqual(store.path.read_bytes(),saved)
    def test_shaolin_bodhi_elite_finish_retries_with_independent_rose_receipt(self):
        f,skills=self.public(6,description_semantics=True);store=f.f.store;e=skills.entry_skills
        sid=11003101;target=f.f.target();mob=f.w.state['mobs'][target]
        mob['original_definition']=copy.deepcopy(mob['original_definition'])
        attrs=mob['original_definition']['attributes'];attrs['enumNpcType']='ET_ELITE'
        target_max=1_000_000;attrs['nMAX_HP']=target_max
        mob['hp']=(target_max,target_max);f.w.entries[mob['point_id']]['hp']=mob['hp']
        f.route(sid,404);f.drain(1)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        mob=f.w.state['mobs'][target];self.assertGreater(mob['hp'][0],0)
        rose=runtime_part(store.state.shenbing_runtime,'rose',actor=store.actor)
        self.assertEqual(rose['last_cast_serial'],1)
        deadline=f.w.cooldowns[sid];self.assertGreater(deadline,f.f.clock())

        maximum=store.state.powers[0][1];low=(maximum//2,maximum)
        draft=copy.deepcopy(store.state);draft.powers[0]=low;store._commit(draft)
        e.effect.powers[0]=low
        mob=f.w.state['mobs'][target];mob['hp']=(1,target_max)
        f.w.entries[mob['point_id']]['hp']=mob['hp']
        f.route(sid,405)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        rose=runtime_part(store.state.shenbing_runtime,'rose',actor=store.actor)
        self.assertEqual((rose['last_cast_serial'],rose['ready_at']), (2,1030.))
        self.assertEqual(store.state.powers[0],low)
        self.assertEqual(f.w.cooldowns[sid],deadline)

        before=copy.deepcopy((e.state,f.w.state,f.w.cooldowns,e.effect.powers,store.state))
        saved=store.path.read_bytes()
        with patch.object(store,'_commit',side_effect=OSError('少林精英饮血奖励存档失败')):
            f.drain(.5)
        self.assertEqual((e.state,f.w.state,f.w.cooldowns,e.effect.powers,store.state),before)
        self.assertEqual(store.path.read_bytes(),saved)

        f.drain(1)
        self.assertEqual(f.w.state['mobs'][target]['hp'][0],0)
        self.assertEqual(store.state.powers[0],(low[0]+maximum*30//100,maximum))
        self.assertEqual(e.effect.powers[0],store.state.powers[0])
        self.assertLessEqual(f.w.cooldowns[sid],f.f.clock())
        rose=runtime_part(store.state.shenbing_runtime,'rose',actor=store.actor)
        self.assertEqual((rose['last_cast_serial'],len(rose['events'])),(2,2))
        committed=copy.deepcopy((e.state,f.w.state,f.w.cooldowns,e.effect.powers,store.state))
        saved=store.path.read_bytes()
        with patch.object(store,'_commit',wraps=store._commit)as saves:
            f.route(sid,405)
        self.assertEqual(saves.call_count,0)
        self.assertEqual((e.state,f.w.state,f.w.cooldowns,e.effect.powers,store.state),committed)
        self.assertEqual(store.path.read_bytes(),saved)
    def test_public_ordinary_disk_failure_has_no_heal_cooldown_or_target_install(self):
        f,skills=self.public(5);before=copy.deepcopy(f.w.state);raw=f.f.store.path.read_bytes()
        with patch.object(f.f.store,'_commit',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):f.route(17121901,301)
        self.assertEqual(f.f.store.path.read_bytes(),raw);self.assertEqual(f.w.state,before)
        self.assertEqual(runtime_part(f.f.store.state.shenbing_runtime,'rose',actor=f.f.store.actor),{})

if __name__=='__main__':unittest.main()
