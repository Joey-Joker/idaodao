"""Real Shaolin inputs/quotes/Store commits, including original4269 decoding.

The only resource setup empties the isolated player's existing Zen pool so
the original third-hit+10 grant can be observed. No damage/phase is fabricated.
"""
import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/mall')]
from audit_normal_skill_routes import RouteCase,fixture
from test_basic_attack_real_routes import consume_one,positive_feedback,decode_visual
from career_profiles import load_profiles
from cooldown_protocol import decode_cooldown
from native_skill_cooldowns import binding
from emulate_empty_actor import CPU,OUTPUT
import native_basic_attack_hit_effects as effects

ROOT=11001001;CD=11003101

def cd_rows(packets):
    rows=[]
    for p in packets:
        if int.from_bytes(p[4:8],'big')!=0x4269:continue
        cpu=CPU(p[12:]);result=cpu.run(0x3be7fb0)
        if result!=(0,len(p)-12):raise AssertionError(('original4269 rejected packet',result))
        decoded=decode_cooldown(p)[1]
        for index,row in enumerate(decoded):
            if [cpu.read(OUTPUT+4+index*16+i*4,4)for i in range(4)]!=[row.type,row.id,row.left,row.total]:
                raise AssertionError('native4269 row differs from pure decoder')
        rows.extend(row for row in decoded if row.id==binding(CD)['cd_id'])
    return rows

class ShaolinHitEffectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.RuntimeTests.setUpClass();cls.profile=load_profiles(130)[6]
    def setUp(self):
        self.c=RouteCase(self.profile);self.addCleanup(self.c.close)
        cur,maximum=self.c.effect.powers[9];self.c.effect.powers[9]=(0,maximum)
        self.key=self.c.r._cd_key(CD)
    def start_cd(self):
        out=self.c.route(CD,701);rows=cd_rows(out)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0].total,15000)
        self.assertEqual(self.c.r.cooldowns[self.key],self.c.clock()+15)
        return out
    def one(self,flow):
        before=self.c.r.boss['hp'][0];out=self.c.route(ROOT,flow)
        self.assertTrue(self.c.skills.entry_skills.last_result['accepted'],self.c.skills.entry_skills.last_result)
        out,raw=consume_one(self.c.skills,self.c.clock,self.c.r.accepted,out,lambda:self.c.r.boss['hp'][0])
        hits=positive_feedback(out);self.assertEqual(len(hits),1)
        self.assertEqual(hits[0][1]['amount'],before-self.c.r.boss['hp'][0])
        return out,raw
    def third_default(self):
        self.one(711);self.one(712);start=self.c.route(ROOT,713)
        self.assertFalse(positive_feedback(start))
        for _ in range(5):
            p=self.c.skills.entry_skills.pending;self.c.clock.now=max(self.c.clock.now,p['next_at'])+.00001
            raw=self.c.skills.poll_replies()
            if any(self.c.skills.entry_skills.authorize(q).get('kind')=='default'for q in raw):return raw
            self.assertFalse(positive_feedback(self.c.r.accepted(raw)))
        self.fail('real third DEFAULT was not issued')
    def test_original_2_2_3_second_reduction_preserves_total_and_zen_only_third_hit(self):
        self.start_cd();mp=self.c.effect.powers[1];maximum=self.c.effect.powers[9][1]
        for flow,child,reduction,zen in((721,11001101,2,0),(722,11001201,2,0),(723,11001301,3,10),(724,11001101,2,10)):
            old=self.c.r.cooldowns[self.key];out,raw=self.one(flow);hits=positive_feedback(out)
            self.assertEqual(hits[0][0]['skill'],child);self.assertEqual(self.c.r.cooldowns[self.key],old-reduction)
            rows=cd_rows(out);self.assertEqual(len(rows),1);self.assertEqual(rows[0].type,1);self.assertEqual(rows[0].total,15000)
            self.assertEqual(rows[0].left,round((self.c.r.cooldowns[self.key]-self.c.clock())*1000))
            self.assertEqual(self.c.effect.powers[9],(min(maximum,zen),maximum));self.assertEqual(self.c.effect.powers[1],mp)
            self.assertFalse(self.c.skills.entry_skills._buff(self.c.skills.entry_skills.state,self.c.skills.actor,110100,self.c.clock()))
            saved=self.c.store.path.read_bytes();after=self.c.r.boss['hp'][0];deadline=self.c.r.cooldowns[self.key]
            self.assertEqual(self.c.route(ROOT,flow),[]);self.assertFalse(cd_rows(self.c.r.accepted(raw)))
            self.assertEqual(self.c.r.cooldowns[self.key],deadline);self.assertEqual(self.c.r.boss['hp'][0],after)
            self.assertEqual(self.c.store.path.read_bytes(),saved)
    def test_does_not_start_an_absent_cd(self):
        self.assertNotIn(self.key,self.c.r.cooldowns)
        for flow in(731,732,733):
            out,_=self.one(flow);self.assertFalse(cd_rows(out));self.assertNotIn(self.key,self.c.r.cooldowns)
        self.assertEqual(self.c.effect.powers[9][0],10)
    def test_sync_preserves_the_effective_total_that_real_charge_used(self):
        # Explicit isolated effective-CD fixture. The immutable captured
        # display binding remains15s; the actual real charge below uses12s.
        row=next(r for r in self.c.profile['resources']['rows']if r['id']==CD);row['cdLength']=12000
        started=cd_rows(self.c.route(CD,734));self.assertEqual(len(started),1)
        self.assertEqual((started[0].total,binding(CD)['native_cd_ms']),(12000,15000))
        deadline=self.c.r.cooldowns[self.key];out,_=self.one(737);reduced=cd_rows(out)
        self.assertEqual(len(reduced),1);self.assertEqual(reduced[0].total,started[0].total)
        self.assertEqual(self.c.r.cooldowns[self.key],deadline-2)
        self.assertEqual(reduced[0].left,round((deadline-2-self.c.clock())*1000))
    def test_short_existing_cd_clamps_to_zero_then_expired_cd_is_not_restarted(self):
        self.start_cd();self.c.clock.now+=14
        out,_=self.one(735);rows=cd_rows(out)
        self.assertEqual(len(rows),1);self.assertEqual((rows[0].left,rows[0].total),(0,15000))
        self.assertEqual(self.c.r.cooldowns[self.key],self.c.clock())
        deadline=self.c.r.cooldowns[self.key];out,_=self.one(736)
        self.assertFalse(cd_rows(out));self.assertEqual(self.c.r.cooldowns[self.key],deadline)
    def test_third_whiff_does_not_reduce_cd_or_grant_zen(self):
        self.start_cd();self.one(741);self.one(742);deadline=self.c.r.cooldowns[self.key]
        self.assertFalse(positive_feedback(self.c.route(ROOT,743)))
        # Accepted entry, but a fresh native-position fixture moves out of the
        # actual original reach before CHANT/DEFAULT. No fake damage is fed in.
        x,y,z,layer=self.c.f.terrain.point;self.c.f.terrain.point=(x+10000,y,z,layer)
        out,raw=consume_one(self.c.skills,self.c.clock,self.c.r.accepted,[],lambda:self.c.r.boss['hp'][0])
        self.assertFalse(positive_feedback(out));self.assertFalse(cd_rows(out))
        self.assertEqual(self.c.r.cooldowns[self.key],deadline);self.assertEqual(self.c.effect.powers[9][0],0)
    def test_real_private_hp_io_failure_cannot_reduce_cd_grant_zen_or_consume_phase(self):
        self.start_cd();raw=self.third_default();before=self.c.r.boss['hp'][0]
        saved=self.c.store.path.read_bytes();deadline=self.c.r.cooldowns[self.key];state=copy.deepcopy(self.c.skills.entry_skills.state)
        with patch.object(self.c.r,'_commit',side_effect=OSError('isolated HP commit failure')):
            with self.assertRaises(OSError):self.c.r.accepted(raw)
        self.assertEqual(self.c.r.boss['hp'][0],before);self.assertEqual(self.c.store.path.read_bytes(),saved)
        self.assertEqual(self.c.r.cooldowns[self.key],deadline);self.assertEqual(self.c.skills.entry_skills.state,state)
        self.assertEqual(self.c.effect.powers[9][0],0)
        self.assertTrue(all(not self.c.skills.entry_skills.authorize(q).get('done')for q in raw))
        out=self.c.r.accepted(raw);self.assertEqual(len(positive_feedback(out)),1);self.assertEqual(len(cd_rows(out)),1)
        self.assertEqual(self.c.r.cooldowns[self.key],deadline-3);self.assertEqual(self.c.effect.powers[9][0],10)
        self.assertFalse(cd_rows(self.c.r.accepted(raw)));self.assertEqual(self.c.r.cooldowns[self.key],deadline-3)
    def test_preencoding_failure_and_missing_binding_leave_hp_and_deadline_unchanged(self):
        for mode in('encode','binding'):
            with self.subTest(mode=mode):
                if mode=='binding':self.setUp()
                self.start_cd();start=self.c.route(ROOT,751);p=self.c.skills.entry_skills.pending
                self.c.clock.now=max(self.c.clock.now,p['next_at'])+.00001;raw=self.c.skills.poll_replies()
                before=self.c.r.boss['hp'][0];deadline=self.c.r.cooldowns[self.key];saved=self.c.store.path.read_bytes()
                target='build_skill_cooldown'if mode=='encode'else'binding'
                kwargs={'side_effect':ValueError('preencoding failed')}if mode=='encode'else{'return_value':None}
                with patch.object(effects,target,**kwargs):
                    with self.assertRaises(ValueError):self.c.r.accepted(raw)
                self.assertEqual(self.c.r.boss['hp'][0],before);self.assertEqual(self.c.r.cooldowns[self.key],deadline)
                self.assertEqual(self.c.store.path.read_bytes(),saved)
    def test_delayed_committed_job_cannot_overwrite_changed_deadline_or_repeat(self):
        self.start_cd();jobs=[];original=effects.prepare
        def capture(*args):
            job=original(*args);jobs.append(job);return job
        with patch.object(effects,'prepare',side_effect=capture),patch.object(effects,'committed',return_value=[]):
            self.one(761)
        job=next(j for j in jobs if j is not None);self.assertTrue(job.phase['done'])
        newer=self.c.clock()+4;self.c.r.cooldowns[self.key]=newer;saved=self.c.store.path.read_bytes()
        self.assertEqual(effects.committed(self.c.r,job),[]);self.assertEqual(self.c.r.cooldowns[self.key],newer)
        self.c.r.cooldowns[self.key]=job.old_deadline
        self.assertEqual(effects.committed(self.c.r,job),[]);self.assertEqual(self.c.r.cooldowns[self.key],job.old_deadline)
        self.assertEqual(self.c.store.path.read_bytes(),saved)
    def test_slow_hp_commit_uses_preencoded_zero_instead_of_reviving_expired_display(self):
        self.start_cd();jobs=[];original=effects.prepare
        def capture(*args):
            job=original(*args);jobs.append(job);return job
        with patch.object(effects,'prepare',side_effect=capture),patch.object(effects,'committed',return_value=[]):
            self.one(765)
        job=next(j for j in jobs if j is not None);self.c.clock.now=job.new_deadline+.1
        with patch.object(effects,'build_skill_cooldown',side_effect=AssertionError('must never encode after HP commit')):
            out=effects.committed(self.c.r,job)
        rows=cd_rows(out);self.assertEqual(len(rows),1);self.assertEqual((rows[0].left,rows[0].total),(0,15000))
        self.assertEqual(self.c.r.cooldowns[self.key],job.new_deadline);self.assertFalse(effects.committed(self.c.r,job))

class ShaolinPublicKillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.world_mobs.test_world_mob_runtime import RuntimeTests
        RuntimeTests.setUpClass()
    def test_original_public_npc_killing_hit_still_reduces_existing_cd_after_cancel(self):
        from static.world_mobs import test_world_mob_runtime as wf
        from native_gameplay import Skills
        from native_item_effects import ItemEffects
        from native_movement_state import MovementState
        from native_entry_world import authority
        f=wf.RuntimeTests();f.setUp();self.addCleanup(f.doCleanups)
        profile=load_profiles(130)[6];f.c.profile=profile
        powers={i:(v,v)for i,v in enumerate(profile['powers'])if i in(0,1,4)or v>0}
        from native_power4 import aligned_pair
        powers[4]=aligned_pair(profile)
        f.effect=ItemEffects(wf.ACTOR,powers,clock=f.clock);f.c.active[1].bag.effect_handler=f.effect
        state=copy.deepcopy(f.store.state);state.powers={i:f.effect.powers[i]for i in(0,1,4)};f.store._commit(state)
        skills=Skills(CORE/'player_speed_candidate.dat',lambda e,**kw:f.events.append((e,kw)),profile=profile,actor=wf.ACTOR,
            clock=f.clock,movement=MovementState(wf.ACTOR,f.terrain.pos))
        skills.skillbar.root=Path(f.tmp.name);skills.skillbar.path=Path(f.tmp.name)/'shaolin.skillbar.json'
        skills.bind_power_effect(f.effect);f.c.active[0]=skills;skills.entry_skills.bind_authority(lambda a,p:authority(f.rt,a,p));f.spawn()
        targets=sorted(f.rt.visible);target,other=targets;key=binding(CD)['cd_id']
        def route(sid,flow,rid):
            raw=wf.request(sid,flow,rid);pre=f.rt.preflight(0x172,raw)
            return pre if pre is not None else f.rt.accepted(skills.handle_request(0x172,raw)or[])
        cd_rows(route(CD,771,other));self.assertIn(key,f.rt.cooldowns)
        for flow in range(772,780):
            old=f.rt.cooldowns[key];before=f.rt.state['mobs'][target]['hp'][0]
            out,raw=consume_one(skills,f.clock,f.rt.accepted,route(ROOT,flow,target),lambda:f.rt.state['mobs'][target]['hp'][0])
            hits=positive_feedback(out);self.assertEqual(len(hits),1)
            skill=hits[0][0]['skill'];reduction=effects.REDUCTION_MS[skill]/1000
            self.assertEqual(f.rt.cooldowns[key],max(f.clock(),old-reduction));self.assertEqual(len(cd_rows(out)),1)
            if f.rt.state['mobs'][target]['hp'][0]==0:
                self.assertTrue(hits[0][1]['amount']==before)
                self.assertTrue(any(not p['valid']and p.get('done')for p in skills.entry_skills.issued.values()if p['kind']=='default'))
                after=f.rt.cooldowns[key];self.assertFalse(cd_rows(f.rt.accepted(raw)));self.assertEqual(f.rt.cooldowns[key],after)
                break
        else:self.fail('actual original public NPC never died')

if __name__=='__main__':unittest.main()
