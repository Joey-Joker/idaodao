"""Unwired event candidate tests, including isolated proposed quote hook.

The candidate quote is compiled from a detached copy of the frozen function;
no production module or source file is changed. Runtime tests use temporary
Store fixtures and a scoped injected quote dependency, never the live game.
"""
import copy
import ast
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import sys
import re
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/combat')]
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_entry_skills import EntrySkills
import native_knack_semantics as nk
import native_skill_event_modifiers as ev
import native_dungeon_damage as damage

ACTOR = 0x10000034fa033
NPC = 0x2000000000049


class Rolls:
    def __init__(self, *values):
        self.values = iter(values)

    def random(self):
        return next(self.values)


def candidate_quote():
    """Apply the actual delivered patch in memory, compile only its function."""
    # These hooks are now installed in the actual calculator. Keep the older
    # candidate harness for historical baselines, and exercise production here.
    if 'event_modifiers'in __import__('inspect').signature(damage.quote_attack).parameters:
        return damage.quote_attack
    original=(ROOT/'native_dungeon_damage.py').read_text(encoding='utf8').splitlines(keepends=True)
    patch_lines=(Path(__file__).parent/'event_modifiers/integration_hunks.patch').read_text(encoding='utf8').splitlines(keepends=True)
    cursor=0;out=[];active=False
    for line in patch_lines:
        if line.startswith(('---','+++')):
            continue
        match=re.match(r'@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@',line)
        if match:
            start=int(match[1])-1
            if start<cursor:raise AssertionError('overlapping candidate patch')
            out.extend(original[cursor:start]);cursor=start;active=True
            continue
        if not active:continue
        if line[0]in(' ','-'):
            if original[cursor]!=line[1:]:raise AssertionError('original candidate hook context changed')
            if line[0]==' ':out.append(original[cursor])
            cursor+=1
        elif line[0]=='+':out.append(line[1:])
        else:raise AssertionError('unexpected unified patch record')
    out.extend(original[cursor:]);proposed=''.join(out)
    node=next(n for n in ast.parse(proposed).body if isinstance(n,ast.FunctionDef)and n.name=='quote_attack')
    source=ast.get_source_segment(proposed,node)
    namespace = dict(damage.__dict__)
    exec(compile(source, '<isolated-event-quote-candidate>', 'exec'), namespace)
    return namespace['quote_attack']


class EventModifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = load_profiles(130)
        cls.quote = staticmethod(candidate_quote())

    def selected(self, did):
        data = nk.resources()['catalog']
        gid = data['definitions'][str(did)]['group_id']
        career = data['server_meta'][str(gid)]['career']
        p = copy.deepcopy(self.profiles[career])
        p.update(_knack_deco_groups=[gid], deco_ids=data['groups'][str(gid)])
        e = EntrySkills(ACTOR, enhance_profile(p), clock=lambda: 100.)
        context = dict(scope=(ACTOR, 10001, 'event-fixture', 0), target=NPC,
            target_is_player=False, target_is_boss=True, target_powers={0:(10000,10000)},
            powers={0:(1000,1000),1:(100,100),9:(2,5),10:(0,100)},
            position=(0,0,0,0), distance=100, battle=True, private=False,
            native_height=0, native_status={})
        return e, e.fresh_state(context['scope']), context

    def prepare(self, e, state, context, root, skill=None, flow=7, phase='phase-1'):
        return ev.prepare(e, root, root if skill is None else skill, state, context,
                          flow=flow, generation=1, phase=phase)

    def category10_fixture(self,state):
        # Explicit synthetic predicate fixture: no native ID or real Buff
        # template/category assignment is asserted or sent to a game.
        state['buffs'][str(NPC)]={'fixture-category10':dict(id=999001,
            group=999001,categories=[10,0,0,0],effective_categories=[10,0,0,0],
            definition_captured=True,categories_complete=True,source=ACTOR,
            layers=1,until=101)}

    def combatants(self, sid, *, crit=.8):
        node = dict(id=sid,fields=dict(m_eLifeDamageType=1,m_nLifeDamageValue=100,
            m_fLifeDamageFactor=0,m_fLifeDamageParam=0,m_fGongLiDamageFactor=0),
            selection=dict(distanceMin=0,distanceMax=1000,range=0),
            declared_subskills=[],functions={},has_logic=False,cooldown=dict(length_ms=0),cost_mp=0)
        caster = damage.Combatant(ACTOR,'player',10000,10000,level=130,
            stats=damage.CombatStats(crit_rate=crit,crit_damage=2),
            learned_skills=(sid,),skill_catalog=dict(nodes={str(sid):node}))
        target = damage.Combatant(NPC,'npc',10000,10000,level=130,position=(100,0,0,0))
        return caster,target

    def test_original_sixteen_statement_inventory(self):
        calls = []
        for did, tail in nk.resources()['tails'].items():
            for f in tail['functions']['PreCastFunc']['frames']:
                calls.extend((int(did),op)for op in f['operations']if op['operation_name']=='ModifyEventSkill')
        self.assertEqual(len(calls),16)
        self.assertEqual({op['arguments'][0]['value']for _,op in calls}, {'CritRatio','ReadingTime','TotalDamage'})

    def test_source_bound_shenwei_crit_add_immutable_no_profile_change(self):
        e,state,context = self.selected(15305300)
        before = copy.deepcopy((e.profile,state,context))
        modifier = self.prepare(e,state,context,15305001)
        self.assertEqual(modifier.crit_add,.5)
        self.assertEqual(modifier.operands[0].row_id,15305300)
        self.assertTrue(modifier.complete)
        with self.assertRaises(FrozenInstanceError):
            modifier.crit_add = .25
        self.assertEqual((e.profile,state,context),before)

    def test_baseline_point8_retained_and_selected_add_caps_at1(self):
        e,state,context = self.selected(15305300)
        modifier = self.prepare(e,state,context,15305001)
        a,b = self.combatants(15305001)
        plain = self.quote(15305001,a,b,policy=damage.POLICY,rng=Rolls(0,.99,.95))
        selected = self.quote(15305001,a,b,policy=damage.POLICY,rng=Rolls(0,.99,.95),event_modifiers=modifier)
        self.assertEqual(plain['hits'][0]['crit_chance'],.8)
        self.assertFalse(plain['hits'][0]['critical'])
        self.assertEqual(selected['hits'][0]['crit_chance'],1)
        self.assertTrue(selected['hits'][0]['critical'])
        self.assertEqual(selected['damage'],2*plain['damage'])

    def test_miss_and_block_do_not_gain_fake_critical_damage(self):
        e,state,context = self.selected(15305300)
        modifier = self.prepare(e,state,context,15305001)
        a,b = self.combatants(15305001)
        miss = self.quote(15305001,a,b,policy=damage.POLICY,rng=Rolls(.99),event_modifiers=modifier)
        self.assertEqual(miss['damage'],0)
        self.assertFalse(miss['hits'][0]['critical'])
        b=replace(b,stats=damage.CombatStats(block_rate=.5,block_absorb=.5))
        blocked = self.quote(15305001,a,b,policy=damage.POLICY,rng=Rolls(0,0),event_modifiers=modifier)
        self.assertTrue(blocked['hits'][0]['blocked'])
        self.assertFalse(blocked['hits'][0]['critical'])

    def test_actual_taibai_reading_time_uses_sword_prestate(self):
        e,state,context = self.selected(16122300)
        before=copy.deepcopy(context)
        modifier=self.prepare(e,state,context,16106001)
        self.assertEqual(modifier.reading_ms,320)
        stage=dict(delay=999,open_routine=0x21,hold=1.8)
        self.assertEqual(ev.stage_timing(stage,modifier),dict(delay=320,open_routine=3,hold=1.8))
        self.assertEqual(stage['delay'],999)
        self.assertEqual(context,before)

    def test_all_nine_original_taibai_reading_branches(self):
        e,state,context=self.selected(16122300)
        for sword,want in ((2,320),(3,480),(4,800),(5,1600)):
            context['powers'][9]=(sword,5)
            self.assertEqual(self.prepare(e,state,context,16106001).reading_ms,want)

        # Original condition uses the exact161020 ID; this is an explicit
        # detached owned ledger fixture, not a grant or duration reconstruction.
        state['buffs'][str(ACTOR)]={'161020':dict(id=161020,layers=1,source=ACTOR,until=101)}
        for sword,want in ((1,320),(2,640),(3,960),(4,1600),(5,3200)):
            context['powers'][9]=(sword,5)
            self.assertEqual(self.prepare(e,state,context,16106001).reading_ms,want)

    def test_shendao_exact_second_channel_child_reading1000(self):
        e,state,context=self.selected(19113201)
        result=self.prepare(e,state,context,19108001,skill=19108201)
        self.assertEqual(result.reading_ms,1000)
        self.assertTrue(result.complete)

    def test_wudu_only_actual_category10_condition_doubles(self):
        e,state,context=self.selected(19003200)
        plain=self.prepare(e,state,context,17121901)
        self.assertEqual(plain.damage_factor,1)
        self.category10_fixture(state)
        chosen=self.prepare(e,state,context,17121901)
        self.assertEqual(chosen.damage_factor,2)
        self.assertEqual(chosen.operands[0].arguments,('TotalDamage','Mul','1','None','0'))
        self.assertEqual(ev.damage_amount(100,chosen),200)
        self.assertIn('双倍伤害',nk.resources()['tails']['19003200']['tips'])

    def test_wudu_two_phases_do_not_accumulate_factor_exponentially(self):
        e,state,context=self.selected(19003200)
        self.category10_fixture(state)
        first=self.prepare(e,state,context,17121901,phase='1')
        second=self.prepare(e,state,context,17121901,phase='2')
        self.assertEqual(sum(ev.damage_amount(100,m)for m in(first,second)),400)
        self.assertEqual(first.damage_factor,second.damage_factor)
        self.assertEqual(self.prepare(e,state,context,17121901,phase='1'),first)

    def test_wudu_damage_adjustment_before_hp_cap(self):
        e,state,context=self.selected(19003200)
        self.category10_fixture(state)
        modifier=self.prepare(e,state,context,17121901)
        a,b=self.combatants(17121901,crit=0)
        b=replace(b,hp=150)
        q=self.quote(17121901,a,b,policy=damage.POLICY,rng=Rolls(0,.99,.99),event_modifiers=modifier)
        self.assertEqual(q['incoming_damage'],200)
        self.assertEqual(q['damage'],150)
        self.assertEqual(q['new_hp'],(0,10000))

    def test_target_hp_condition_reads_target_not_source(self):
        e,state,context=self.selected(13102120)
        # This original CritRatio condition explicitly references target Life
        # or target Rage. At full targetHP, first frame adds.2 despite sourceHP1.
        context['powers'][0]=(1,1000)
        context['target_powers'][9]=(0,100)
        modifier=self.prepare(e,state,context,13102101,skill=13102201)
        self.assertEqual(modifier.crit_add,.2)
        context['target_powers'][0]=(1,10000)
        low=self.prepare(e,state,context,13102101,skill=13102201)
        self.assertEqual(low.crit_add,0)

    def test_changed_actor_target_scope_flow_or_phase_rejected(self):
        e,state,context=self.selected(15305300)
        modifier=self.prepare(e,state,context,15305001)
        args=dict(actor=ACTOR,target=NPC,root=15305001,skill=15305001,
                  scope=context['scope'],flow=7,generation=1,phase='phase-1')
        ev.validate_binding(modifier,**args)
        for key,value in [('actor',ACTOR+1),('target',NPC+1),('flow',8),('generation',2),('phase','later'),('scope',(ACTOR,10002,'x',0))]:
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'binding changed'):
                ev.validate_binding(modifier,**dict(args,**{key:value}))
        a,b=self.combatants(15305001)
        with self.assertRaisesRegex(ValueError,'identity changed'):
            ev.validate_quote(modifier,15305001,a,replace(b,actor_id=NPC+1),leaf_ids=[15305001])

    def test_reject_aggregate_hidden_or_forged_operand(self):
        e,state,context=self.selected(15305300)
        modifier=self.prepare(e,state,context,15305001)
        a,b=self.combatants(15305001)
        with self.assertRaisesRegex(ValueError,'one actual'):
            ev.validate_quote(modifier,15305001,a,b,leaf_ids=[1,2])
        with self.assertRaisesRegex(ValueError,'learned'):
            self.prepare(e,state,context,15305101)
        with self.assertRaisesRegex(ValueError,'closure'):
            self.prepare(e,state,context,15305001,skill=17121901)
        row=next(r for r in e.profile['resources']['rows']if r['id']==15305001)
        row['functions']['PreCastFunc']['frames'][0]['operations'][0]['arguments'][2]['value']='99'
        with self.assertRaisesRegex(ValueError,'differs'):
            self.prepare(e,state,context,15305001)

    def test_unknown_local_property_diagnostic_not_completed(self):
        e,state,context=self.selected(15305300)
        # Explicit synthetic compatibility fixture, not a new native fact.
        modified=copy.deepcopy(nk.resources())
        original=modified['tails']['15305300']['functions']['PreCastFunc']['frames'][0]
        original['operations'][0]['arguments'][0]['value']='UnknownFutureEvent'
        row=next(r for r in e.profile['resources']['rows']if r['id']==15305001)
        row['functions']['PreCastFunc']['frames'][0]['operations']=copy.deepcopy(original['operations'])
        with patch('native_knack_semantics.resources',return_value=modified):
            result=self.prepare(e,state,context,15305001)
        self.assertFalse(result.complete)
        self.assertEqual(result.diagnostics[0].kind,'unimplemented_event_property')
        with self.assertRaisesRegex(ValueError,'remain unimplemented'):
            ev.critical_chance(.8,result)

    def test_unavailable_target_condition_stays_diagnostic_not_free_bonus(self):
        e,state,context=self.selected(13102120)
        result=self.prepare(e,state,context,13102101,skill=13102201)
        self.assertFalse(result.complete)
        self.assertTrue(any('target resource' in d.reason for d in result.diagnostics))

    def test_all_conditions_share_one_precast_time_and_state(self):
        e,state,context=self.selected(16122300)
        state['buffs'][str(ACTOR)]={'161020':dict(id=161020,layers=1,source=ACTOR,until=100.5)}
        clock_calls=[]
        def advancing_clock():
            value=100+len(clock_calls);clock_calls.append(value);return value
        e.clock=advancing_clock
        before=copy.deepcopy((state,context))
        result=self.prepare(e,state,context,16106001)
        self.assertEqual(result.reading_ms,640)
        self.assertEqual(clock_calls,[100])
        self.assertEqual((state,context),before)

    def test_same_physical_callback_projection_root_and_child_not_double_applied(self):
        e,state,context=self.selected(15305300)
        frames=tuple(ev._frames(e,ev._row(e,15305001)))
        # Synthetic projection-only fixture: simulate a planner supplying one
        # exact authenticated source on both actual root and child. No source
        # row/group is changed or claimed as an original inheritance fact.
        with patch('native_skill_event_modifiers._frames',return_value=frames):
            result=self.prepare(e,state,context,15303001,skill=15303101)
        self.assertEqual(result.crit_add,.5)
        self.assertEqual(len(result.operands),1)


class EventRuntimeCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import audit_normal_skill_routes as routes
        cls.routes=routes
        routes.fixture.RuntimeTests.setUpClass()
        cls.profiles=load_profiles(130)
        cls.quote=staticmethod(candidate_quote())

    def profile(self):
        p=copy.deepcopy(self.profiles[2])
        p.update(_knack_deco_groups=[15305300],deco_ids=nk.resources()['catalog']['groups']['15305300'])
        return enhance_profile(p)

    def case(self):
        c=self.routes.RouteCase(self.profile())
        self.addCleanup(c.close)
        return c

    def test_normal_preview_owned_snapshot_and_no_selected_zero_sample(self):
        c=self.case()
        before=c.store.path.read_bytes()
        result=ev.preview_normal(c.skills,15305001,71,c.r.boss['actor'],phase='normal-open')
        self.assertEqual(result.crit_add,.5)
        self.assertEqual(result.identity.target,c.r.boss['actor'])
        self.assertEqual(c.store.path.read_bytes(),before)
        with patch.object(c.skills.entry_skills,'authority',side_effect=AssertionError('must not sample')):
            self.assertIsNone(ev.preview_normal(c.skills,15303001,72,c.r.boss['actor'],phase='no-modifier'))

    def test_actual_private_owner_io_retry_and_repeated_same_issued_flow(self):
        c=self.case();root=15305001;flow=81
        raw=self.routes.fixture.request(root,flow,c.r.boss['actor'])
        self.assertIsNone(c.r.preflight(0x172,raw))
        issued=c.skills.handle_request(0x172,raw)
        original_hp=c.r.boss['hp']
        original_commit=c.r._commit
        failure=[False]
        calls=[]
        def quote(sid,caster,target,**kwargs):
            e=c.skills.entry_skills
            actual=kwargs.get('resolved_spell')or sid
            context=e.authority('snapshot',dict(spell=root,flow=flow,target=target.actor_id,observe_only=True))
            modifier=ev.prepare(e,root,actual,e.fresh_state(context['scope']),context,
                                flow=flow,generation=e.generation,phase='private-issued81')
            calls.append(modifier)
            return self.quote(sid,caster,target,**dict(kwargs,event_modifiers=modifier))
        def commit(proposed):
            hp=proposed.travel['instance']['hp'].get(str(c.r.boss['actor']))
            if hp!=list(original_hp)and not failure[0]:
                failure[0]=True
                raise OSError('isolated proposed HP write failed')
            return original_commit(proposed)
        # Accommodate both the retained direct dependency and the new cold
        # Shenbing quote bridge, which imports the same pure damage function.
        with patch('native_dungeon_runtime.quote_player_attack',side_effect=quote), \
             patch('native_dungeon_damage.quote_player_attack',side_effect=quote):
            with patch.object(c.r,'_commit',side_effect=commit):
                with self.assertRaisesRegex(OSError,'HP write failed'):
                    c.r.accepted(issued)
            self.assertEqual(c.r.boss['hp'],original_hp)
            self.assertFalse(c.r.casts[(root,flow)]['hit'])
            after_failure=copy.deepcopy(c.store.state.powers)
            c.r.accepted(issued)
            hp_after=c.r.boss['hp']
            disk=c.store.path.read_bytes()
            self.assertLess(hp_after[0],original_hp[0])
            self.assertTrue(c.r.casts[(root,flow)]['hit'])
            self.assertEqual(c.store.state.powers,after_failure)
            c.r.accepted(issued)
            self.assertEqual(c.r.boss['hp'],hp_after)
            self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0],calls[1])


class EventPublicPreviewCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.combat.test_entry_owned_authority import OwnedEntryTests
        cls.fixture=OwnedEntryTests
        OwnedEntryTests.setUpClass()
        cls.profiles=load_profiles(130)

    def test_actual_public_lease_preview_uses_same_pure_event_result(self):
        from native_entry_owned_authority import owned_entry_request
        f=self.fixture('test_scoped_snapshot_uses_exact_preflight_owner_then_restores')
        f.setUp();self.addCleanup(f.doCleanups)
        p=copy.deepcopy(self.profiles[2]);p.update(_knack_deco_groups=[15305300],
            deco_ids=nk.resources()['catalog']['groups']['15305300']);p=enhance_profile(p)
        f.c.profile=p;f.c.role['career']=2;f.skills.update_profile(p)
        raw=f.preflight(sid=15305001,flow=91)
        before=f.f.path.read_bytes()
        with owned_entry_request(f.c,f.owner,raw):
            result=ev.preview_normal(f.skills,15305001,91,f.target,phase='public-open')
        self.assertEqual(result.crit_add,.5)
        self.assertEqual(result.identity.target,f.target)
        self.assertEqual(result.identity.scope,(f.skills.actor,10001,'owned-scene',0))
        self.assertEqual(f.f.path.read_bytes(),before)


if __name__=='__main__':
    unittest.main()
