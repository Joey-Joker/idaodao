"""Normal request->owned damage->marker->Common roll; temporary Stores only."""
from pathlib import Path
import copy,importlib,importlib.util,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat.build_chuanfeng_integration_candidate import build
from static.combat import test_entry_world as fxt
from static.learning import test_common_motion as private
from native_offline_learning import decorate_profile
from native_wudu_advanced import enhance_profile
from native_gameplay import Skills
from native_movement_state import MovementState
from common_motion_protocol import _one

class ChuanfengIntegrationCandidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fxt.WorldEntryTests.setUpClass();private.CommonMotionTests.setUpClass();cls.mods={}
        for name,path in build().items():
            spec=importlib.util.spec_from_file_location('wind_'+path.stem,path)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);cls.mods[name]=module
    def setUp(self):
        hooks={'native_common_skills.py':['prepare_plan'],'native_entry_effects.py':['apply'],
            'native_entry_world.py':['accept'],'native_entry_runtime.py':['accept']}
        for name,attrs in hooks.items():
            live=importlib.import_module(name[:-3])
            for attr in attrs:
                p=patch.object(live,attr,getattr(self.mods[name],attr));p.start();self.addCleanup(p.stop)
        for name,klass,attrs in [('native_world_mob_runtime.py','WorldMobRuntime',['accepted','_install_hit','_poll_landings']),
            ('native_dungeon_runtime.py','DungeonRuntime',['accepted'])]:
            live=getattr(importlib.import_module(name[:-3]),klass);candidate=getattr(self.mods[name],klass)
            for attr in attrs:
                p=patch.object(live,attr,getattr(candidate,attr));p.start();self.addCleanup(p.stop)
    def public(self):
        f=fxt.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        c=f.c;c.profile=enhance_profile(decorate_profile(c.profile))
        sample=f.f.terrain.player_sample
        f.f.terrain.player_sample=lambda *a:dict(sample(*a),native_status=dict(water=dict(known=True,value=False)))
        s=Skills(CORE/'player_speed_candidate.dat',lambda e,**kw:f.events.append((e,kw)),
            profile=c.profile,actor=fxt.fixture.ACTOR,clock=f.f.clock,movement=MovementState(fxt.fixture.ACTOR,f.f.terrain.pos))
        s.skillbar.root=Path(f.f.tmp.name);s.skillbar.path=Path(f.f.tmp.name)/'wind.skillbar.json'
        stop=struct.pack('>iiiB',1000,1000,500,0)
        inner=struct.pack('>IIQQI',28+len(stop),0xc,0,fxt.fixture.ACTOR,0xc)+stop
        s.movement.observe(0xc,inner)
        s.bind_power_effect(f.effect);c.active[0]=s;f.skills=s
        from native_entry_world import authority
        s.entry_skills.bind_authority(lambda a,p:authority(f.w,a,p))
        return f
    def route(self,f,sid,flow,target=None):
        target=f.f.target()if target is None else target
        raw=fxt.fixture.request(sid,flow,target);pre=f.w.preflight(0x172,raw)
        return pre if pre is not None else f.w.accepted(f.skills.handle_request(0x172,raw)or[])
    def marker(self,e):return e.state.get('buffs',{}).get(str(e.actor),{}).get('171084')if e.state else None
    def default(self,f):
        if f.skills.pending:
            f.f.clock.now=max(f.f.clock.now,f.skills.pending[0][0])+.001
        return f.w.accepted(f.skills.poll_replies())
    def roll(self,f,flow=102):
        mp=f.f.store.state.powers[1][0];self.route(f,1107005,flow,0)
        e=f.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.f.store.state.powers[1][0],mp)
        self.assertFalse(self.marker(e));self.assertEqual(e.pending['plan']['stages'][0]['override'],171191)
    def test_public_generic_first_hit_initializes_ledger_then_free_fast_roll_once(self):
        f=self.public();e=f.skills.entry_skills;self.assertIsNone(e.scope)
        self.route(f,17105001,101);self.default(f);self.assertIsNotNone(self.marker(e));self.roll(f)
        f.f.clock.now+=.9;mp=f.f.store.state.powers[1][0];self.route(f,1107005,103,0)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.f.store.state.powers[1][0],mp-70)
        self.assertNotEqual(e.pending['plan']['stages'][0].get('override'),171191)
    def test_public_owned_entry_phase_installs_marker_after_commit_without_overwrite(self):
        f=self.public();self.route(f,17102001,101)
        f.w.accepted(f.skills.poll_replies());self.assertIsNotNone(self.marker(f.skills.entry_skills));self.roll(f)
    def test_public_lingse_area_two_targets_only_one_marker(self):
        f=self.public();packets=self.route(f,17106001,101,0);packets+=self.default(f)
        self.assertIsNotNone(self.marker(f.skills.entry_skills))
        buffs=[p for p in packets if int.from_bytes(p[4:8],'big')==0x161]
        self.assertEqual(len(buffs),1);self.assertEqual(len([v for k,v in f.events if k=='world_mob_hit']),2)
    def test_public_expiry_and_replayed_cast_do_not_grant_again(self):
        f=self.public();self.route(f,17105001,101);self.default(f);e=f.skills.entry_skills;until=self.marker(e)['until']
        f.f.clock.now+=2;self.assertEqual(self.route(f,17105001,101),[]);self.assertEqual(self.marker(e)['until'],until)
        f.f.clock.now+=1;mp=f.f.store.state.powers[1][0];self.route(f,1107005,102,0)
        self.assertEqual(f.f.store.state.powers[1][0],mp-70);self.assertNotEqual(e.pending['plan']['stages'][0].get('override'),171191)
    def test_foreign_target_and_failed_charge_do_not_install_marker(self):
        f=self.public();self.route(f,17105001,101,fxt.fixture.SERVICE);self.assertFalse(self.marker(f.skills.entry_skills))
        row=next(r for r in f.c.profile['resources']['rows']if r['id']==17105001);row['costMP']=3
        with patch.object(f.f.store,'_commit',side_effect=OSError('temp IO')):
            with self.assertRaises(OSError):self.route(f,17105001,102)
        self.assertFalse(self.marker(f.skills.entry_skills))
    def private(self):
        f=private.CommonMotionTests();f.profiles=private.CommonMotionTests.profiles;self.addCleanup(f.doCleanups)
        c=f.case()
        # Production WorldNpcs uses a UUID string; the older dungeon fixture
        # uses int42 as a convenience and must not relax the actual scope gate.
        c.c.npcs.scene='private-chuanfeng-test';c.r.scene=c.c.npcs.scene;c.f.terrain.scene=c.c.npcs.scene
        return f,c
    def test_private_generic_hit_produces_marker_then_free_fast_roll(self):
        f,c=self.private();c.route(17105001,101);c.clock.advance(.261);c.r.accepted(c.skills.poll_replies());e=c.skills.entry_skills
        self.assertIsNotNone(self.marker(e));mp=c.store.state.powers[1][0]
        c.route(1107005,102);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(c.store.state.powers[1][0],mp);self.assertEqual(e.pending['plan']['stages'][0]['override'],171191)
    def test_private_entry_phase_store_failure_does_not_install_marker(self):
        f,c=self.private();c.route(17102001,101);e=c.skills.entry_skills;disk=c.store.path.read_bytes()
        packets=c.skills.poll_replies()
        with patch.object(c.store,'_commit',side_effect=OSError('phase IO')):
            with self.assertRaises(OSError):c.r.accepted(packets)
        self.assertFalse(self.marker(e));self.assertEqual(c.store.path.read_bytes(),disk)
    def test_private_entry_positive_phase_and_private_generic_io_boundary(self):
        f,c=self.private();c.route(17102001,101);c.r.accepted(c.skills.poll_replies())
        self.assertIsNotNone(self.marker(c.skills.entry_skills))
        f,c=self.private();c.route(17105001,101);c.clock.advance(.261);disk=c.store.path.read_bytes()
        with patch.object(c.store,'_commit',side_effect=OSError('generic damage IO')):
            with self.assertRaises(OSError):c.r.accepted(c.skills.poll_replies())
        self.assertFalse(self.marker(c.skills.entry_skills));self.assertEqual(c.store.path.read_bytes(),disk)
    def test_kuangfeng_real_hit_now_triggers_as_user_required(self):
        f=self.public();self.route(f,17121901,101)
        self.assertIsNotNone(self.marker(f.skills.entry_skills));self.roll(f)
    def test_public_xp_area_real_damage_reaches_passive_once_per_phase(self):
        f=self.public();state=copy.deepcopy(f.f.store.state);state.powers[4]=(1000,1000);f.f.store._commit(state)
        f.effect.powers[4]=(1000,1000)
        for mob in f.w.state['mobs'].values():
            mob['hp']=(1000000,1000000);mob['original_definition']['attributes']['nMAX_HP']='1000000'
            f.w.entries[mob['point_id']]['hp']=mob['hp']
        self.route(f,17120001,101,0)
        for _ in range(66):f.f.clock.now+=.1;f.w.accepted(f.skills.poll_replies())
        e=f.skills.entry_skills;self.assertIsNotNone(self.marker(e))
        receipts=e.state['status']['chuanfeng_hit_receipts'];self.assertEqual(len(receipts),6)
        self.assertEqual(f.f.store.state.powers[4],(500,1000))
        # Keep original XP protection's SkillOut block; wait for its authored
        # final1000ms lease rather than weakening it to make this test pass.
        blocker=e.state['buffs'].get(str(e.actor),{}).get('1025')
        if blocker:f.f.clock.now=max(f.f.clock.now,blocker['until'])+.001
        f.w.accepted(f.skills.poll_replies());self.roll(f)
    def test_feique_visual_does_not_trigger_but_real_original_landing_does(self):
        f=self.public();self.route(f,17104001,101,0);e=f.skills.entry_skills
        self.assertFalse(self.marker(e));f.f.clock.now+=.901;f.w.poll_replies()
        self.assertIsNotNone(self.marker(e));self.roll(f)

if __name__=='__main__':unittest.main()
