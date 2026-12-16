"""Real Entry/public+private authorities and schema22 Store in temp fixtures.

Test-only in-memory source overlays insert the documented three hooks at the
real authority boundaries. No production source or user's role is modified.
"""
from pathlib import Path
import copy,sys,types,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.shenbing.stage_next_runtime import load_for_tests
from static.combat import test_entry_world as public_fixture
from static.combat import audit_normal_skill_routes as private_fixture
from static.world_mobs import test_world_mob_runtime as mob_fixture
from native_shenbing_passive_entry import (bind,project_black_state,PassiveRejected)
from native_shenbing_combat_runtime import runtime_part
from native_entry_skills import EntrySkills
from native_gameplay import Skills
from native_movement_state import MovementState
from native_item_effects import ItemEffects
from career_profiles import load_profiles
from shenbing_state import default_progress

def overlay(kind):
    name='native_entry_world.py'if kind=='world'else'native_entry_runtime.py'
    code=(ROOT/name).read_text(encoding='utf8')
    if 'rose=rose_prepare(e,proposal,context,'in code:
        if 'rose_validate(e,rose,proposal,context)'not in code or 'rose_committed(e,rose)'not in code:
            raise AssertionError('Incomplete Rose authority hooks')
        module=types.ModuleType('_test_shenbing_'+kind);module.__file__=str(ROOT/name)
        exec(compile(code,str(ROOT/name),'exec'),module.__dict__)
        return module
    def insert(old,new):
        nonlocal code
        if code.count(old)!=1:raise AssertionError('fixture hook boundary moved: '+old)
        code=code.replace(old,new,1)
    code='from native_shenbing_passive_entry import prepare as rose_prepare,validate_before_store as rose_validate,committed as rose_committed\n'+code
    if kind=='world':
        insert('    packets=[build_unit_powers(e.actor,powers=changed)]if changed else[]',
            "    rose=rose_prepare(e,proposal,context,w.store,proposed,changed)\n    if rose is not None:proposed,changed=rose.after_state,rose.changes\n    packets=[build_unit_powers(e.actor,powers=changed)]if changed else[]")
        insert("    if 'bianfu_transition'in proposal or any(i in(0,1,4)for i in changed):w.store._commit(proposed)",
            "    rose_validate(e,rose,proposal,context)\n    if rose is not None or 'bianfu_transition'in proposal or any(i in(0,1,4)for i in changed):w.store._commit(proposed)\n    rose_committed(e,rose)")
    else:
        insert('    packets=[build_unit_powers(r.mall.actor,powers=changes)]if changes else[]',
            "    rose=rose_prepare(e,proposal,context,r.store,proposed,changes)\n    if rose is not None:proposed,changes=rose.after_state,rose.changes\n    packets=[build_unit_powers(r.mall.actor,powers=changes)]if changes else[]")
        insert("        if private or 'bianfu_transition'in proposal or any(index in(0,1,4)for index in changes):r._commit(proposed)",
            "        rose_validate(e,rose,proposal,context)\n        if rose is not None or private or 'bianfu_transition'in proposal or any(index in(0,1,4)for index in changes):r._commit(proposed)\n        rose_committed(e,rose)")
    module=types.ModuleType('_test_shenbing_'+kind);module.__file__=str(ROOT/name)
    exec(compile(code,str(ROOT/name),'exec'),module.__dict__)
    return module

class PassiveEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_for_tests(['native_purchase_store.py'])
        cls.Store=sys.modules['native_purchase_store'].PurchaseStore
        public_fixture.WorldEntryTests.setUpClass()
        private_fixture.fixture.RuntimeTests.setUpClass()
        cls.profiles=load_profiles(130);cls.world_code=overlay('world');cls.private_code=overlay('private')
    def setUp(self):
        public_fixture.WorldEntryTests.setUp(self)
        self.c.profile=copy.deepcopy(self.profiles[7])
        self.c.npcs.scene=self.w.scene='a'*32;self.w.state['scene']=self.w.scene
        for row in self.w.state['mobs'].values():row['scene']=self.w.scene
        old=self.f.store
        store=self.Store(old.path,mob_fixture.ACTOR,{},initial_powers=old.state.powers)
        self.f.store=store;self.w.mall.store=store
        proposed=copy.deepcopy(store.state);proposed.powers[0]=(100,1000)
        proposed.shenbing['rows'][11]=dict(level=4,zhuhun=0,zhiliao={})
        store._commit(proposed)
        self.effect=ItemEffects(mob_fixture.ACTOR,{**self.effect.powers,**store.state.powers},clock=self.f.clock)
        self.c.active[1].bag.effect_handler=self.effect
        self.skills=Skills(ROOT/'player_speed_candidate.dat',lambda e,**kw:self.events.append((e,kw)),
            profile=self.c.profile,actor=mob_fixture.ACTOR,clock=self.f.clock,
            movement=MovementState(mob_fixture.ACTOR,self.f.terrain.pos))
        self.skills.skillbar.root=Path(self.f.tmp.name);self.skills.skillbar.path=Path(self.f.tmp.name)/'rose.skillbar.json'
        self.skills.bind_power_effect(self.effect);self.c.active[0]=self.skills
        self.entry=self.skills.entry_skills
        self.bridge=bind(self.entry,store,session_nonce='public-test-session',wall_clock=lambda:1000+self.f.clock()-100)
        self.entry.bind_authority(lambda action,proposal:self.world_code.authority(self.w,action,proposal))
        self.store=store
    def route(self,flow=101,sid=12104001):return public_fixture.WorldEntryTests.route(self,sid,flow)
    def test_actual_public_entry_combines_rose_and_cost_in_one_store_write(self):
        before=copy.deepcopy(self.store.state)
        with patch.object(self.store,'_commit',wraps=self.store._commit)as write:self.route()
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertEqual(write.call_count,1);self.assertEqual(self.store.state.powers[0],(600,1000))
        self.assertEqual(self.effect.powers[0],(600,1000));self.assertEqual(before.shenbing_runtime,{})
        rose=runtime_part(self.store.state.shenbing_runtime,'rose',actor=mob_fixture.ACTOR)
        self.assertEqual((rose['last_cast_serial'],rose['ready_at'],len(rose['events'])),(1,1030.,1))
        self.assertEqual(self.route(),[])
    def test_store_failure_does_not_heal_or_start_icd_and_same_flow_retries(self):
        before=self.store.path.read_bytes();powers=copy.deepcopy(self.effect.powers)
        with patch.object(self.store,'_commit',side_effect=OSError('test disk failure')):self.route()
        self.assertFalse(self.entry.last_result['accepted']);self.assertEqual(self.store.path.read_bytes(),before)
        self.assertEqual(self.effect.powers,powers);self.assertEqual(self.store.state.shenbing_runtime,{})
        self.route();self.assertTrue(self.entry.last_result['accepted']);self.assertEqual(self.store.state.powers[0],(600,1000))
    def test_full_hp_acceptance_still_durably_starts_internal_cooldown(self):
        proposed=copy.deepcopy(self.store.state);proposed.powers[0]=(1000,1000);self.store._commit(proposed);self.effect.powers[0]=(1000,1000)
        with patch.object(self.store,'_commit',wraps=self.store._commit)as write:self.route()
        self.assertTrue(self.entry.last_result['accepted']);self.assertEqual(write.call_count,1)
        self.assertEqual(self.store.state.powers[0],(1000,1000))
        self.assertEqual(runtime_part(self.store.state.shenbing_runtime,'rose',actor=mob_fixture.ACTOR)['ready_at'],1030.)
    def test_reload_keeps_icd_and_next_serial_after_original_skill_cd(self):
        self.route();self.entry.pending=None;self.w.cooldowns.clear();self.f.clock.now=102.
        self.store=self.Store(self.store.path,mob_fixture.ACTOR,{},initial_powers=self.store.state.powers)
        self.w.mall.store=self.f.store=self.store
        self.bridge=bind(self.entry,self.store,session_nonce='relogged-session',wall_clock=lambda:1002.)
        self.route(102);self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertEqual(self.store.state.powers[0],(600,1000))
        rose=runtime_part(self.store.state.shenbing_runtime,'rose',actor=mob_fixture.ACTOR)
        self.assertEqual((rose['last_cast_serial'],rose['ready_at']),(2,1030.))
    def test_original_unlearned_and_hidden_roots_never_prepare(self):
        self.entry.profile['skills'].remove(12104001)
        self.assertFalse(self.entry.handles(12104001));self.route()
        self.assertEqual(self.store.state.shenbing_runtime,{})
    def test_original_black_marker_is_idempotent_and_costextra_debits_once(self):
        profile=copy.deepcopy(self.profiles[5]);e=EntrySkills(mob_fixture.ACTOR,profile,clock=self.f.clock)
        progress=default_progress();progress['rows'][12]=dict(level=24,zhuhun=1,zhiliao={})
        scope=(e.actor,10011,'a'*32,0);base=e.fresh_state(scope)
        base['buffs'][str(e.actor)]={'20268204':dict(id=20268204,group=1199068,until=999,native=False),
            '999':dict(id=999,group=999,until=999,native=False)}
        state,packets=project_black_state(e,base,scope,progress)
        self.assertEqual(set(state['buffs'][str(e.actor)]),{'20268208','999'});self.assertEqual(packets,())
        self.assertEqual(project_black_state(e,state,scope,progress),(state,()))
        row=e.row(2110001);context=dict(powers={4:(1000,1000)},scope=scope)
        for frame in row['functions']['NeedsCostExtraFunc']['frames']:
            self.assertFalse(e.condition(frame['conditions'],state,context))
        _,changes=e.operations(row,'CostExtraFunc',state,context,[])
        self.assertEqual(changes[4],(650,1000)) # ONE original350,not350-150 again
        progress['rows'][12]['level']=0;progress['rows'][12]['zhuhun']=0
        cleared,_=project_black_state(e,state,scope,progress)
        self.assertEqual(set(cleared['buffs'][str(e.actor)]),{'999'})
    def test_actual_private_entry_uses_same_transaction_contract(self):
        case=private_fixture.RouteCase(self.profiles[7]);self.addCleanup(case.close)
        old=case.store;store=self.Store(old.path,private_fixture.ACTOR,{},initial_powers=old.state.powers)
        case.store=case.r.mall.store=store
        case.c.npcs.scene=case.r.scene='b'*32
        proposed=copy.deepcopy(store.state);proposed.powers[0]=(100,1000)
        proposed.shenbing['rows'][11]=dict(level=4,zhuhun=0,zhiliao={});store._commit(proposed)
        case.effect.powers.update(store.state.powers)
        e=case.skills.entry_skills;bind(e,store,session_nonce='private-test-session',wall_clock=lambda:2000.)
        e.bind_authority(lambda action,proposal:self.private_code.authority(case.r,action,proposal))
        with patch.object(store,'_commit',wraps=store._commit)as write:case.route(12104001,91)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(write.call_count,1)
        self.assertEqual(store.state.powers[0],(600,1000))
        self.assertEqual(runtime_part(store.state.shenbing_runtime,'rose',actor=private_fixture.ACTOR)['ready_at'],2030.)

    def prepared(self,flow=111):
        sid=12104001;raw=mob_fixture.request(sid,flow,self.f.target())
        self.assertIsNone(self.w.preflight(0x172,raw))
        context=self.world_code.snapshot(self.w,dict(spell=sid,flow=flow,target=self.f.target()))
        proposal=self.entry.plan(sid,flow,0.,context)
        proposed=copy.deepcopy(self.store.state);changes=copy.deepcopy(proposal['costs'])
        for index,pair in changes.items():
            if index in(0,1,4):proposed.powers[index]=tuple(pair)
        plan=self.bridge.prepare(proposal,context,proposed,changes)
        return plan,proposal,context
    def test_pre_store_cas_rejects_hp_progress_runtime_and_unlearned_changes(self):
        for mutation in('hp','progress','runtime','unlearned','scope'):
            with self.subTest(mutation=mutation):
                plan,proposal,context=self.prepared(110+len(mutation))
                old=copy.deepcopy(self.store.state);profile=copy.deepcopy(self.entry.profile)
                if mutation=='hp':self.store.state.powers[0]=(101,1000)
                elif mutation=='progress':self.store.state.shenbing['rows'][11]['level']=5
                elif mutation=='runtime':self.store.state.shenbing_runtime=plan.after_state.shenbing_runtime
                elif mutation=='unlearned':self.entry.profile['skills'].remove(12104001)
                else:context['scope']=(mob_fixture.ACTOR,10011,'c'*32,0)
                with self.assertRaises(PassiveRejected):self.bridge.validate_before_store(plan,proposal,context)
                self.store.state=old;self.entry.profile=profile
    def test_post_store_guard_rejects_install_before_write_and_duplicate_install(self):
        plan,proposal,context=self.prepared()
        self.bridge.validate_before_store(plan,proposal,context)
        with self.assertRaisesRegex(PassiveRejected,'store_commit_required'):self.bridge.committed(plan)
        self.store._commit(plan.after_state);self.bridge.committed(plan)
        with self.assertRaisesRegex(PassiveRejected,'already_installed'):self.bridge.committed(plan)
    def test_other_qls_namespace_is_preserved_in_same_rose_proposal(self):
        from native_shenbing_advanced_qls import QlsRuntime,runtime_to_dict
        from native_shenbing_combat_runtime import replace_part
        qls=runtime_to_dict(QlsRuntime(version=1,ready_at=9999.,events=('qls-old',)),mob_fixture.ACTOR,'offline-test-qls')
        proposed=copy.deepcopy(self.store.state)
        proposed.shenbing_runtime=replace_part(proposed.shenbing_runtime,'qls',qls,actor=mob_fixture.ACTOR)
        self.store._commit(proposed)
        plan,proposal,context=self.prepared();self.bridge.validate_before_store(plan,proposal,context)
        self.assertEqual(runtime_part(plan.after_state.shenbing_runtime,'qls',actor=mob_fixture.ACTOR),qls)
    def test_nine_non_entry_roots_need_real_issued_root_and_owner_cast_proof(self):
        self.c.profile=copy.deepcopy(self.profiles[5])
        skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**kw:None,profile=self.c.profile,
            actor=mob_fixture.ACTOR,clock=self.f.clock,movement=MovementState(mob_fixture.ACTOR,self.f.terrain.pos))
        skills.skillbar.root=Path(self.f.tmp.name);skills.skillbar.path=Path(self.f.tmp.name)/'ordinary.skillbar.json'
        skills.bind_power_effect(self.effect);self.c.active[0]=skills;e=skills.entry_skills
        bridge=bind(e,self.store,session_nonce='ordinary-session',wall_clock=lambda:3000.)
        sid,flow=17121901,211;self.assertFalse(e.handles(sid))
        raw=mob_fixture.request(sid,flow,self.f.target());self.assertIsNone(self.w.preflight(0x172,raw))
        packets=skills.handle_request(0x172,raw)
        root=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==sid)
        cast=self.w.casts[(sid,flow)]
        context=self.world_code.snapshot(self.w,dict(spell=sid,flow=flow,target=0,observe_only=True))
        proposed=copy.deepcopy(self.store.state)
        plan,proposal=bridge.prepare_accepted_root(self.w,(sid,flow),cast,root,context,proposed,{})
        bridge.validate_before_store(plan,proposal,context);self.store._commit(plan.after_state);bridge.committed(plan)
        self.assertEqual(self.store.state.powers[0],(600,1000));self.assertFalse(e.handles(sid))
        with self.assertRaisesRegex(PassiveRejected,'not_owned'):
            bridge.prepare_accepted_root(self.w,(sid,flow),dict(cast),root,context,proposed,{})
        from skill_protocol import build_cast_visual_probe
        fake=build_cast_visual_probe(sid,mob_fixture.ACTOR,flow,routine=0x101,caster_direction=.5)
        with self.assertRaisesRegex(PassiveRejected,'not_issued'):
            bridge.prepare_accepted_root(self.w,(sid,flow),cast,fake,context,proposed,{})

if __name__=='__main__':unittest.main()
