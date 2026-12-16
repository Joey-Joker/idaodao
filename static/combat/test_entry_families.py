"""All78 authentic learned roots through real Skills/Runtime/temporary Store.

No hand-fed damage15F,live process,native write,real save or keyboard input.
Prerequisites are real normal casts;XP seed is an explicit test-only fixture.
"""
from pathlib import Path
from types import SimpleNamespace as NS
import copy,json,struct,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path[:0]=[str(CORE),str(HERE),str(HERE.parent/'mall')]
import audit_normal_skill_routes as audit
from native_entry_skills import resources,fields,POLICY
from native_purchase_store import PurchaseStore
from native_dungeon_packets import _cast_layout
from emulate_empty_actor import CPU,OUTPUT

class EntryFamiliesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=audit.load_profiles(130);audit.fixture.RuntimeTests.setUpClass()
    def case(self,career):
        c=audit.RouteCase(self.profiles[career]);self.addCleanup(c.close)
        c.f.mall._restore=lambda:c.effect.powers.update(c.store.state.powers)
        return c
    def tick(self,c):
        e=c.skills.entry_skills
        if e.pending:c.clock.advance(max(0,e.pending['next_at']-c.clock())+.00001)
        raw=c.skills.poll_replies();out=c.r.accepted(raw)
        # Four reconstructed movement entries now wait for exact bounded
        # native-ground replies. This fixture supplies ground,not arrival.
        for job in list(getattr(c.r,'_entry_motion_jobs',{}).values()):
            c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,
                wire_z=c.f.terrain.wire_z,physical_z=c.f.terrain.point[2])for p in job['points']])
        if getattr(c.r,'_entry_motion_jobs',{}):
            from native_entry_motion import poll
            out+=poll(c.r)
        c.outputs.extend(out);return raw,out
    def drain(self,c):
        rows=[]
        for _ in range(64):
            if c.skills.entry_skills.pending is None:break
            raw,out=self.tick(c);rows.extend(out)
        return rows
    def seedxp(self,c,value):
        state=copy.deepcopy(c.store.state);state.powers[4]=(value,self.profiles[c.profile['id']]['fight'][64]);c.store._commit(state);c.effect.powers[4]=state.powers[4]
    def prepare(self,c,root):
        if resources()['entries'][root]['xp']:self.seedxp(c,500)
        if root==13101001:c.route(13103001,51);self.tick(c);c.clock.advance(1)
        if root==18114001:c.route(18103001,51);self.tick(c)
        if root in(11006001,11008005,11012000):c.route(11010000,51)
        if root in(12102001,12106001,12117001,12119001):c.route(12118001,51)
        if root==11141006:c.route(11141068,51)
        if root==17112001:c.route(17110001,51);self.tick(c);c.clock.advance(1)
        if root in(11161201,11161401,11161501):c.route(11170060,51);self.drain(c)
    def test_all78_roots_have_real_normal_acceptance_after_real_prerequisites(self):
        results=[]
        for root,meta in resources()['entries'].items():
            c=self.case(meta['career']);e=c.skills.entry_skills;before_profile=copy.deepcopy(c.profile)
            self.prepare(c,root)
            if root in(12102001,12106001,12117001,12119001,11161201,11161401,11161501,11001001):
                # Deliberately injured/depleted test-only character so a real
                # support effect is observable rather than capped at fullHP.
                state=copy.deepcopy(c.store.state);index=1 if root==11001001 else 0
                state.powers[index]=(state.powers[index][1]//2,state.powers[index][1]);c.store._commit(state);c.effect.powers.update(state.powers)
            if root in(12119001,17112001):
                cur,maximum=c.effect.powers[9];c.effect.powers[9]=(maximum//2,maximum)
            previous_powers=copy.deepcopy(c.effect.powers);previous_state=copy.deepcopy(e.state)
            hp=c.r.boss['hp'][0];start=len(c.events);out=c.route(root,2)
            with self.subTest(career=meta['career'],root=root):
                self.assertTrue(e.last_result.get('accepted'),e.last_result)
                self.assertEqual(c.r.boss['hp'][0],hp)
                phases=self.drain(c);commits=[v for k,v in c.events[start:]if k=='career_entry_phase_committed']
                self.assertTrue(commits);self.assertEqual(c.profile,before_profile)
                self.assertFalse(any(k in('unsupported_spell','skill_cast_restricted')for k,v in c.events[start:]))
                self.assertTrue(all(v['root']==root for v in commits));self.assertEqual(c.r.context['hp'][str(c.r.boss['actor'])],list(c.r.boss['hp']))
                saved=c.store.path.read_bytes();self.assertEqual(c.route(root,2),[]);self.assertEqual(c.store.path.read_bytes(),saved)
                self.assertNotIn(root,c.profile.get('script_casts',[]))
                changed_powers={str(i):[list(previous_powers.get(i,())),list(pair)]for i,pair in c.effect.powers.items()if previous_powers.get(i)!=pair}
                old_buffs={b['id']for group in(previous_state or{}).get('buffs',{}).values()for b in group.values()}
                new_buffs={b['id']for group in(e.state or{}).get('buffs',{}).values()for b in group.values()}
                results.append(dict(root=root,career=meta['career'],mode=meta['mode'],phase_count=len(commits),damage=hp-c.r.boss['hp'][0],
                    player_hp_delta=c.store.state.powers[0][0]-previous_powers[0][0],resource_changes=changed_powers,
                    buffs_added=sorted(new_buffs-old_buffs),buffs_removed=sorted(old_buffs-new_buffs),
                    owned_state_changed=e.state!=previous_state,owned_buffs=[b['id']for group in(e.state or{}).get('buffs',{}).values()for b in group.values()],
                    owned_status=copy.deepcopy((e.state or{}).get('status',{})),
                    motion_issued=any(k=='career_motion_issued'and v['issued_motion']for k,v in c.events[start:]),
                    native_position_verified=False,reasons=[v['reason']for v in commits if v['reason']]))
        self.assertEqual(len(results),78)
        # Retained pure report used by the parent;all files are test artifacts.
        (HERE/'entry_family_test_results.json').write_text(json.dumps(dict(policy=POLICY,live=False,normal_roots=78,results=results),ensure_ascii=False,indent=2),encoding='utf8')
    def test_scene_reset_revokes_old_tokens_but_allows_native_flow_reuse(self):
        c=self.case(12);e=c.skills.entry_skills;c.route(11150001,2)
        raw,out=self.tick(c);old=next(p for p in raw if int.from_bytes(p[4:8],'big')==0x15f)
        self.assertIsNotNone(e.authorize(old));self.assertIn((11150001,2),e.seen)
        e.reset();self.assertEqual(e.seen,{});self.assertIsNone(e.authorize(old))
        # Scene lifecycle clears runtime casts independently; use a distinct
        # scope and that ordinary reset,not a different client flow number.
        c.r.casts.clear();c.r.cooldowns.clear();c.r.scene=c.c.npcs.scene='b'*32;c.clock.advance(1)
        e.handle_entry(11150001,2,0,0)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(e.scope[2],'b'*32);self.assertIn((11150001,2),e.seen)
    def test_chain_cd_once_not_instant_vector_and_one_leaf_per_phase(self):
        c=self.case(0);e=c.skills.entry_skills;hp=c.r.boss['hp'];c.route(18103001,2);cd=dict(c.r.cooldowns)
        self.assertEqual(c.r.boss['hp'],hp);self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[18103101,18103201,18103301,18103401,18103501])
        times=[]
        for index in range(5):
            raw,out=self.tick(c);times.append(c.clock());self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x15f for p in raw),1)
            self.assertEqual(c.r.cooldowns,cd);self.assertEqual(e.authorize(next(p for p in raw if int.from_bytes(p[4:8],'big')==0x15f))['ordinal'],index+1)
        self.assertTrue(all(b-a>=.8 for a,b in zip(times,times[1:])));self.assertLess(c.r.boss['hp'][0],hp[0])
    def test_zero_cd_basic_continues_numbered_segments_only_on_new_press(self):
        from test_basic_attack_real_routes import consume_one,positive_feedback
        c=self.case(12);e=c.skills.entry_skills;seen=[]
        for flow in(2,3,4,5):
            hp=c.r.boss['hp'][0];start=c.route(11150001,flow)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            # Its postponed final segment must consume DEFAULT before a new
            # press. Observing only CHANT would hide an unconsumed hit.
            out,_=consume_one(c.skills,c.clock,c.r.accepted,start,lambda:c.r.boss['hp'][0])
            hits=positive_feedback(out);self.assertEqual(len(hits),1)
            seen.append(hits[0][0]['skill']);self.assertLess(c.r.boss['hp'][0],hp)
            c.clock.advance(.81)
        self.assertEqual(seen,[11150002,11150003,11150004,11150002])
    def test_real_tiger_base_enhanced_and_original_behavior_override_have_native_feedback(self):
        c=self.case(3);e=c.skills.entry_skills;c.route(13121001,2);raw,out=self.tick(c)
        self.assertTrue(any(k=='dungeon_player_hit'and v['resolved']==13122001 for k,v in c.events))
        c.clock.advance(7.01);c.route(13106001,3);c.route(13121001,4);raw,out=self.tick(c)
        self.assertTrue(any(k=='dungeon_player_hit'and v['resolved']==13120101 for k,v in c.events))
        c.clock.advance(3);c.route(13103001,5);raw,out=self.tick(c);visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
        tags=_cast_layout(visual)[3];self.assertIn(59,tags);self.assertIn(58,tags);self.assertIn(37,tags)
        cpu=CPU(visual[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12));self.assertEqual(cpu.read(OUTPUT,4),13103001)
    def test_original_stance_gates_and_heal_do_not_damage_enemy_or_change_base_stats(self):
        c=self.case(7);hp=c.r.boss['hp'];original=copy.deepcopy(c.profile['fight'])
        c.route(12102001,2);self.assertFalse(c.skills.entry_skills.last_result['accepted'])
        c.route(12118001,3);state=copy.deepcopy(c.store.state);cur,maximum=state.powers[0];state.powers[0]=(cur//2,maximum);c.store._commit(state)
        before=c.store.state.powers[0][0];c.route(12102001,2);self.assertTrue(c.skills.entry_skills.last_result['accepted']);self.drain(c)
        self.assertGreater(c.store.state.powers[0][0],before);self.assertEqual(c.r.boss['hp'],hp);self.assertEqual(c.profile['fight'],original)
        self.assertEqual(c.effect.powers[9],(70,100))
    def test_cost_and_phase_io_failures_are_atomic_retry_safe_and_no_free_followup(self):
        c=self.case(0);e=c.skills.entry_skills;disk=c.store.path.read_bytes();hp=c.r.boss['hp']
        with patch.object(c.r,'_commit',side_effect=OSError('cost failure')):out=c.route(18103001,2)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.pending);self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.r.cooldowns,{})
        c.route(18103001,2);self.assertTrue(e.last_result['accepted']);raw=c.skills.poll_replies();disk=c.store.path.read_bytes();state=copy.deepcopy(e.state)
        with patch.object(c.r,'_commit',side_effect=OSError('phase failure')):
            with self.assertRaises(OSError):c.r.accepted(raw)
        self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(e.state,state);self.assertEqual(c.r.boss['hp'],hp)
        c.r.accepted(raw);self.assertLess(c.r.boss['hp'][0],hp[0]);disk=c.store.path.read_bytes();c.r.accepted(raw);self.assertEqual(c.store.path.read_bytes(),disk)
    def test_original_resource_aliases_are_actual_native_slots_not_virtual_numbers(self):
        c=self.case(3);self.assertEqual(c.effect.powers[9],(100,100));c.route(13101001,2)
        self.assertFalse(c.skills.entry_skills.last_result['accepted'])
        c.route(13103001,3);self.assertEqual(c.effect.powers[9],(0,100));self.tick(c)
        self.assertEqual(c.effect.powers[9],(10,100));c.clock.advance(1);c.route(13101001,2);self.assertTrue(c.skills.entry_skills.last_result['accepted'])
    def test_fresh_range_layer_and_missing_position_whiff_do_not_later_replay_hit(self):
        for kind in('range','height','layer','missing'):
            c=self.case(0);e=c.skills.entry_skills;c.route(18103001,2);hp=c.r.boss['hp'];old=c.f.terrain.point
            if kind=='range':c.f.terrain.point=(old[0]+20000,*old[1:])
            elif kind=='height':c.f.terrain.point=(*old[:2],old[2]+20000,old[3])
            elif kind=='layer':c.f.terrain.point=(*old[:3],1)
            else:c.f.terrain.have_sample=False
            raw=c.skills.poll_replies();out=c.r.accepted(raw);self.assertEqual(c.r.boss['hp'],hp)
            c.f.terrain.point=old;c.f.terrain.have_sample=True;c.r.accepted(raw);self.assertEqual(c.r.boss['hp'],hp)
    def test_scope_exit_death_and_new_normal_cast_cancel_issued_phases(self):
        for kind in('scene','exit','death','other'):
            c=self.case(0);e=c.skills.entry_skills;c.route(18103001,2);raw=c.skills.poll_replies();hp=c.r.boss['hp']
            if kind=='scene':c.c.npcs.scene=43
            elif kind=='exit':c.r.before_leave()
            elif kind=='death':
                state=copy.deepcopy(c.store.state);state.powers[0]=(0,state.powers[0][1]);c.store._commit(state)
            else:c.route(18106001,3);hp=c.r.boss['hp']
            c.r.accepted(raw);self.assertEqual(c.r.boss['hp'],hp);self.assertIsNone(e.pending)
    def test_support_evade_and_control_have_real_combat_effect_and_expire(self):
        c=self.case(0);c.route(18103001,2);self.tick(c);e=c.skills.entry_skills
        self.assertTrue(e.controlled(c.r.boss['actor']));self.assertEqual(c.r._attack(c.f.terrain.point),[])
        c.clock.advance(2.01);self.assertFalse(e.controlled(c.r.boss['actor']))
        c=self.case(9);c.route(20004001,2);self.tick(c);base=c.profile['fight'];player=c.r._player(c.f.terrain.point)
        self.assertGreater(player.stats.evasion_rate,0);self.assertEqual(c.profile['fight'],base)
        c.clock.advance(.81);self.assertEqual(c.r._player(c.f.terrain.point).stats.evasion_rate,0)

if __name__=='__main__':unittest.main()
