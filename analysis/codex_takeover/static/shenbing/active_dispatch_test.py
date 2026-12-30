"""Exact proposed hooks in real socket owners, temporary Store/native fixtures.

Shared frozen production files are never edited. Two future accept hunks are
compiled in memory from their current source; ordinary code remains original.
"""
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,hashlib,math,sys,threading,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/dungeons')]
import audit_normal_skill_routes as audit
import native_shenbing_active as active
import native_shenbing_active_dispatch as dispatch
import native_entry_runtime as private
import native_entry_world as public
import native_entry_motion as generic
import native_entry_skills as entry_module
from native_shenbing_entry import attach_active
import test_entry_world as world_fixture
from active_build_dispatch_hunks import proposed_sources


class NativeTerrain:
    """Stamped, scope-bound receiver; query/arrival are explicitly separate."""
    def __init__(self,case,z=1300):
        self.clock=case.clock;self.lock=threading.Lock();self.results={};self.calls=[]
        world=dispatch._public(case.r)
        self.context=dict(scene=case.c.npcs.scene,actor=str(case.r.mall.actor),map_id=case.r.map_id if world else case.r.context['map_id'])
        self.xy=(case.f.terrain.pos if world else case.f.terrain.point)[:2];self.latest_player=None;self.arrive(z)
    def arrive(self,z):
        x,y=self.xy
        self.latest_player=(self.clock(),dict(self.context,physical_position=[x,y,z],position=[math.trunc(x),math.trunc(y),math.trunc(z/2),0],z_factor=2))
    def player_sample(self,scene,actor,map_id):
        if self.context==dict(scene=scene,actor=str(actor),map_id=map_id)and self.clock()-self.latest_player[0]<=1:
            return copy.deepcopy(self.latest_player[1])
    def request(self,scene,actor,map_id,points,seed):
        self.calls.append(dict(id=len(self.calls)+1,scene=scene,actor=str(actor),map_id=map_id,points=points))
        return len(self.calls)
    def take(self,ticket):return self.results.pop(ticket,None)
    def complete(self,z=1000):
        call=self.calls[-1];self.results[call['id']]=dict(scene=call['scene'],actor=call['actor'],map_id=call['map_id'],
            points=[dict(p,ok=True,physical_z=z,wire_z=math.trunc(z/2),z_factor=2)for p in call['points']])


def candidate_module(module,source):
    """Exact reviewable full-source hunk result, in memory, with no disk edit."""
    namespace=dict(module.__dict__);exec(compile(source,module.__file__+':proposed-hooks','exec'),namespace)
    return namespace


class DispatchIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        audit.fixture.RuntimeTests.setUpClass();world_fixture.WorldEntryTests.setUpClass();cls.base=audit.load_profiles(130)[5]
    def create(self,height=300,level=28):
        root=active.ROOTS[level];p=copy.deepcopy(self.base);p['skills']=[*p['skills'],root];p['_shenbing_skills']=[root]
        p=active.project(p,dict(rows={13:dict(level=level)}))
        case=audit.RouteCase(p);self.addCleanup(case.close)
        case.c.npcs.scene='a'*32;case.r.scene=case.c.npcs.scene
        native=NativeTerrain(case,1000+height);case.r.terrain=native
        case.c.skill_facts=NS(height=lambda scope,sample:sample['physical_position'][2]-1000,grounded=lambda scope,sample:sample['physical_position'][2]==1000)
        e=case.skills.entry_skills;e.entries=frozenset(set(e.entries)|set(attach_active(e)))
        e.scope=(e.actor,case.r.context['map_id'],case.c.npcs.scene,case.r.instance);e.state=e.fresh_state(e.scope)
        # Explicit native-air/owned-11053 fixture, not a production auto-grant.
        e.state['status']['owned_air_geometry']=True
        e.state['buffs'][str(e.actor)]={'11053':dict(id=11053,group=11053,until=case.clock()+60,native=False,
            categories=[],layers=1,source=e.actor,group_verified=True)}
        self.wire(e,case.r)
        return case,native,e,root
    def wire(self,e,owner):
        authority=public.authority if dispatch._public(owner)else private.authority
        e.bind_authority(lambda action,proposal:authority(owner,action,proposal))
    def create_world(self,height=300):
        f=world_fixture.WorldEntryTests('test_real_normal_entry_has_one_child_hit_and_no_parent_aggregate');f.setUp();self.addCleanup(f.doCleanups)
        w=f.w;e=f.skills.entry_skills;root=active.ROOTS[28]
        p=copy.deepcopy(self.base);p['skills']=[*p['skills'],root];p['_shenbing_skills']=[root]
        p=active.project(p,dict(rows={13:dict(level=28)}));f.c.profile=p;f.skills.update_profile(p)
        e.entries=frozenset(set(e.entries)|set(attach_active(e)))
        native=NativeTerrain(NS(clock=f.f.clock,c=f.c,r=w,f=f.f),1000+height);w.terrain=native
        f.c.skill_facts=NS(height=lambda scope,s: s['physical_position'][2]-1000,grounded=lambda scope,s:s['physical_position'][2]==1000)
        e.scope=(e.actor,w.map_id,w.scene,0);e.state=e.fresh_state(e.scope)
        e.state['status']['owned_air_geometry']=True
        e.state['buffs'][str(e.actor)]={'11053':dict(id=11053,group=11053,until=w.clock()+60,native=False,
            categories=[],layers=1,source=e.actor,group_verified=True)}
        self.wire(e,w)
        return f,w,native,e,root
    def setUp(self):
        sources=proposed_sources()
        for module,names in((entry_module,('EntrySkills',)),(generic,('prepare','committed','poll')),
            (private,('accept','authority')),(public,('accept','authority'))):
            candidate=candidate_module(module,sources[Path(module.__file__).name][1])
            for name in names:
                p=patch.object(module,name,candidate[name]);p.start();self.addCleanup(p.stop)
    def tick(self,case,native,advance=.81,z=1300):
        case.clock.advance(advance);native.arrive(z)
        return case.r.accepted(case.skills.poll_replies())
    def motion_waiting(self):
        case,native,e,root=self.create();hp=case.r.boss['hp'];out=case.route(root,41)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.tick(case,native,advance=.001)
        self.assertEqual(case.r.boss['hp'],hp,'self InterruptSkill must never damage boss')
        self.tick(case,native)
        self.assertEqual(len(native.calls),1)
        self.assertEqual(next(iter(dispatch._jobs(case.r).values()))['job']['state'],'need_ground')
        return case,native,e,root,hp,out
    def test_real_private_ground_one_charge_one_original_leaf_and_no_child_permission(self):
        case,native,e,root=self.create(height=0);before=case.store.state.powers[1];out=case.route(root,40)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.tick(case,native,advance=.001,z=1000)
        hits=[v for k,v in case.events if k=='dungeon_player_hit']
        self.assertEqual(len(hits),1);self.assertEqual(hits[0]['resolved'],202663022)
        self.assertEqual(case.store.state.powers[1],before)
        self.assertEqual(case.r.cooldowns[('shenbing-active-group',120)],400.)
        self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x4269 for p in out),1)
        self.assertFalse(e.handles(202663022));self.assertEqual(case.route(root,40),[])
    def test_real_private_air_waits_actual_post_issue_ground_then_commits_once(self):
        case,native,e,root,hp,_=self.motion_waiting();native.complete()
        out=generic.poll(case.r)
        record=next(iter(dispatch._jobs(case.r).values()))
        self.assertEqual(record['job']['state'],'await_native_ground');self.assertTrue(out)
        self.tick(case,native)
        self.assertEqual(case.r.boss['hp'],hp)
        self.assertFalse(generic.poll(case.r));self.assertEqual(case.r.boss['hp'],hp)
        case.clock.advance(.01);native.arrive(1000)
        out=generic.poll(case.r);self.assertTrue(out)
        self.assertLess(case.r.boss['hp'][0],hp[0]);self.assertFalse(dispatch._jobs(case.r))
        hits=[v for k,v in case.events if k=='dungeon_player_hit']
        self.assertEqual([v['resolved']for v in hits],[202663033]);self.assertFalse(generic.poll(case.r))
        self.assertEqual(case.r.cooldowns[('shenbing-active-group',120)],400.)
    def test_real_private_phase_store_failure_no_issued_state_and_retry_original_phase(self):
        case,native,e,root,hp,_=self.motion_waiting();native.complete()
        disk=case.store.path.read_bytes();state=copy.deepcopy(e.state)
        with patch.object(case.r,'_commit',side_effect=OSError('isolated phase lock')):
            self.assertEqual(generic.poll(case.r),[])
        record=next(iter(dispatch._jobs(case.r).values()))
        self.assertEqual(record['job']['state'],'need_ground');self.assertIsNone(record['job']['issued_at'])
        self.assertEqual(e.state,state);self.assertEqual(case.store.path.read_bytes(),disk);self.assertEqual(case.r.boss['hp'],hp)
        case.clock.advance(.3);native.arrive(1300);self.assertTrue(generic.poll(case.r))
        self.assertEqual(record['job']['state'],'await_native_ground')
    def test_real_private_late_landing_death_scene_and_target_generation_cancel_without_damage(self):
        for reason in('timeout','death','scene','generation'):
            with self.subTest(reason=reason):
                case,native,e,root,hp,_=self.motion_waiting();native.complete();generic.poll(case.r)
                self.tick(case,native)
                if reason=='timeout':case.clock.advance(3.1)
                elif reason=='death':
                    state=copy.deepcopy(case.store.state);state.powers[0]=(0,state.powers[0][1]);case.store._commit(state)
                elif reason=='scene':case.c.npcs.scene='b'*32
                else:case.r.boss=copy.deepcopy(case.r.boss)
                native.arrive(1000);generic.poll(case.r)
                self.assertEqual(case.r.boss['hp'],hp);self.assertFalse(dispatch._jobs(case.r))
    def test_root_store_failure_does_not_install_group_cd_or_charge(self):
        case,native,e,root=self.create(height=0);disk=case.store.path.read_bytes()
        with patch.object(case.r,'_commit',side_effect=OSError('root save failed')):case.route(root,55)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(case.store.path.read_bytes(),disk)
        self.assertNotIn(('shenbing-active-group',120),case.r.cooldowns)
        self.assertFalse(dispatch._jobs(case.r));self.assertIsNone(e.pending)
    def test_final_damage_store_failure_keeps_hp_receipt_and_job_unadvanced(self):
        case,native,e,root,hp,_=self.motion_waiting();native.complete();generic.poll(case.r)
        self.tick(case,native);case.clock.advance(.01);native.arrive(1000)
        record=next(iter(dispatch._jobs(case.r).values()));before=copy.deepcopy(record['job'])
        disk=case.store.path.read_bytes();state=copy.deepcopy(e.state)
        with patch.object(case.r,'_commit',side_effect=OSError('final phase save lock')):self.assertEqual(generic.poll(case.r),[])
        self.assertEqual(record['job'],before);self.assertEqual(case.r.boss['hp'],hp)
        self.assertEqual(case.store.path.read_bytes(),disk);self.assertEqual(e.state,state)
        case.clock.advance(.3);native.arrive(1000);self.assertTrue(generic.poll(case.r))
        self.assertEqual(len([v for k,v in case.events if k=='dungeon_player_hit']),1)
        self.assertFalse(dispatch._jobs(case.r));self.assertEqual(case.r.cooldowns[('shenbing-active-group',120)],400.)
    def test_actual_ground_air_branch_change_before_root_commit_is_free_rejection(self):
        case,native,e,root=self.create();disk=case.store.path.read_bytes();heights=iter((300,0))
        case.c.skill_facts.height=lambda *args:next(heights)
        case.route(root,58)
        self.assertFalse(e.last_result['accepted']);self.assertIn('branch_changed',e.last_result['reason'])
        self.assertEqual(case.store.path.read_bytes(),disk);self.assertFalse(case.r.cooldowns)
        self.assertIsNone(e.pending);self.assertFalse(dispatch._jobs(case.r))
    def test_group120_blocks_same_system_new_rank_before_any_store_write(self):
        case,native,e,root=self.create(height=0);case.route(root,56)
        # A genuine new rank profile has a different derived root CDID; group120 persists.
        newroot=active.ROOTS[29];p=copy.deepcopy(self.base);p['skills']=[*p['skills'],newroot];p['_shenbing_skills']=[newroot]
        p=active.project(p,dict(rows={13:dict(level=29)}));e.profile=p
        proposal=dict(spell=newroot,flow=57,generation=e.generation+1)
        with self.assertRaisesRegex(ValueError,'cooldown'):dispatch.charge_prepare(case.r,proposal,dict(scope=e.scope))
    def test_exact_hunks_compose_over_prior_mapping_and_are_idempotent(self):
        sources={name:old+'\n# prior independent staged hook survives\n'for name,(old,_)in proposed_sources().items()}
        composed=proposed_sources(sources=sources)
        self.assertEqual(set(composed),set(sources))
        for name,(old,new)in composed.items():
            self.assertEqual(old,sources[name]);self.assertIn('# prior independent staged hook survives',new)
        repeated=proposed_sources(sources={name:new for name,(_,new)in composed.items()})
        for name,(old,new)in repeated.items():self.assertEqual(old,new)
    def test_real_public_owner_same_air_bridge_uses_one_selected_mob_and_original_writer(self):
        f,w,native,e,root=self.create_world();target=f.f.target();other=next(a for a in w.visible if a!=target)
        hp=w.state['mobs'][target]['hp'];otherhp=w.state['mobs'][other]['hp'];out=f.route(root,61)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        f.f.clock.now+=.001;native.arrive(1300);w.accepted(f.skills.poll_replies())
        self.assertEqual(w.state['mobs'][target]['hp'],hp)
        f.f.clock.now+=.81;native.arrive(1300);w.accepted(f.skills.poll_replies());native.complete();generic.poll(w)
        record=next(iter(dispatch._jobs(w).values()));self.assertEqual(record['job']['state'],'await_native_ground')
        f.f.clock.now+=.81;native.arrive(1300);w.accepted(f.skills.poll_replies());self.assertEqual(w.state['mobs'][target]['hp'],hp)
        f.f.clock.now+=.01;native.arrive(1000);self.assertTrue(generic.poll(w))
        self.assertLess(w.state['mobs'][target]['hp'][0],hp[0]);self.assertEqual(w.state['mobs'][other]['hp'],otherhp)
        self.assertFalse(dispatch._jobs(w));self.assertEqual(w.cooldowns[('shenbing-active-group',120)],400.)
        self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x4269 for p in out),1)
    def test_real_public_target_generation_or_controller_cancel_drops_late_landing(self):
        for mode in('generation','cancel'):
            f,w,native,e,root=self.create_world();target=f.f.target();hp=w.state['mobs'][target]['hp'];f.route(root,62)
            f.f.clock.now+=.001;native.arrive(1300);w.accepted(f.skills.poll_replies())
            f.f.clock.now+=.81;native.arrive(1300);w.accepted(f.skills.poll_replies());native.complete();generic.poll(w)
            f.f.clock.now+=.81;native.arrive(1300);w.accepted(f.skills.poll_replies())
            if mode=='generation':w.state['mobs'][target]['generation']+=1
            else:e.cancel('human_other_cast')
            f.f.clock.now+=.01;native.arrive(1000);generic.poll(w)
            self.assertEqual(w.state['mobs'][target]['hp'],hp);self.assertFalse(dispatch._jobs(w))


if __name__=='__main__':unittest.main()
