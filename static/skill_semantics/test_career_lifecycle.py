"""Actual Entry lifecycle, temporary owner fixtures, no game execution."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.combat import audit_normal_skill_routes as fixture
from native_career_mechanic_state import profile_fingerprint
from native_career_mechanic_dispatch import Builder
import native_career_effects as effects


class CareerLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
    def case(self,career):
        p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
        c=fixture.RouteCase(p);self.addCleanup(c.close)
        e=c.skills.entry_skills;e.scope=(e.actor,c.r.context['map_id'],c.c.npcs.scene,c.r.context['id'])
        e.state=e.fresh_state(e.scope)
        return c,e
    def seed_snow_icds(self,c,e):
        now=e.clock()
        e.state['career_semantics']={'11':dict(scope=e.scope,profile_sha=profile_fingerprint(e.profile),
            statuses={'temporary':dict(until=now+20)},once=[],counters=dict(rebirth_ready_at=now+180,sister_ready_at=now+30))}
    def test_scene_reset_retains_same_actor_icds_and_clears_temporary_states(self):
        c,e=self.case(11);self.seed_snow_icds(c,e);scope=e.scope
        before=e.state['career_semantics']['11']['counters'].copy();disk=c.store.path.read_bytes()
        e.reset();self.assertIsNone(e.state)
        fresh=e.fresh_state((scope[0],10001,'b'*32,0))
        self.assertEqual(fresh['career_semantics']['11']['counters'],before)
        self.assertEqual(fresh['career_semantics']['11']['statuses'],{})
        self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertEqual(fresh['career_semantics']['11']['scope'],[scope[0],10001,'b'*32,0])
    def test_each_career_can_resume_after_two_scene_changes(self):
        for career in sorted(self.profiles):
            with self.subTest(career=career):
                c,e=self.case(career)
                for scene in ('a'*32,'b'*32,'c'*32):
                    scope=(e.actor,10001,scene,0)
                    state=e.fresh_state(scope)
                    ctx=dict(scope=scope,powers=copy.deepcopy(c.effect.powers),root=0,now=e.clock(),
                        flow=0,generation=e.generation,ordinal=0,event_id='scene-tick:'+scene,battle=False)
                    if career==11:
                        ctx['sister']=dict(identity_verified=True,state_verified=True,pose_fresh=True,
                            owner=e.actor,scope=scope,revision_kind='presence_transition',revision=1,exists=False)
                    b=Builder(e.profile,state,ctx);b.add('tick')
                    e.state=b.finish().apply_to_state(state);e.scope=scope
                    e.reset()
                self.doCleanups()
    def test_profile_change_retains_icd_but_rebases_namespace_profile_guard(self):
        c,e=self.case(11);self.seed_snow_icds(c,e)
        new=copy.deepcopy(e.profile);new['fight'][7]+=1
        before=e.state['career_semantics']['11']['counters'].copy();e.update_profile(new)
        own=e.state['career_semantics']['11']
        self.assertEqual(own['counters'],before);self.assertEqual(own['statuses'],{})
        self.assertEqual(own['profile_sha'],profile_fingerprint(new))
    def test_clear_sends_tagged_native_removal_once_and_never_refunds_or_writes(self):
        c,e=self.case(5)
        ctx=dict(scope=e.scope,now=e.clock(),root=17103001)
        p=effects.prepare(e,[dict(kind='buff_lease_request',source_root=17103001,buff=171214,milliseconds=5000)],e.state,ctx)
        c.store._commit(copy.deepcopy(c.store.state));effects.install(p)
        before=copy.deepcopy(c.effect.powers);disk=c.store.path.read_bytes()
        out=e.clear();removes=[p for p in out if int.from_bytes(p[4:8],'big')==0x162]
        self.assertEqual(len(removes),1)
        self.assertEqual(c.effect.powers,before);self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertFalse(e._career_cleanup)
    def test_backwater_reset_cannot_refill_rage_or_rewrite_server_cooldown(self):
        c,e=self.case(2)
        ctx=dict(scope=e.scope,powers=copy.deepcopy(c.effect.powers),root=15311001,now=e.clock(),
            flow=5,generation=1,ordinal=1,target=c.r.boss['actor'],target_is_player=False)
        b=Builder(e.profile,e.state,ctx);b.add('cast');e.state=b.finish().apply_to_state(e.state)
        c.effect.powers[9]=(7,100);c.r.cooldowns[123]=e.clock()+20
        old=copy.deepcopy((c.effect.powers,c.r.cooldowns));e.reset()
        self.assertEqual((c.effect.powers,c.r.cooldowns),old)
        self.assertFalse(e.fresh_state(ctx['scope'])['career_semantics']['2']['statuses'])


if __name__=='__main__':unittest.main()
