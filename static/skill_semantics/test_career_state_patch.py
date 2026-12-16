"""One-write state composition including actual Bianfu recovery cleanup."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_career_state_patch import make,apply,compose,validate_native_instances
from static.skill_semantics import test_bianfu_local_bridge as fixture
import native_bianfu_local_bridge as bianfu
import native_career_effects as effects


class StatePatchTests(unittest.TestCase):
    def test_disjoint_namespace_and_buff_removal_never_restore_deleted_buff(self):
        base={'buffs':{'1':{'171091':{'until':115}}},'career_semantics':{'5':{}}}
        removed=copy.deepcopy(base);del removed['buffs']['1']['171091']
        career=copy.deepcopy(base);career['career_semantics']['5']['counter']=1
        after=compose(base,[removed,career])
        self.assertNotIn('171091',after['buffs']['1']);self.assertEqual(after['career_semantics']['5']['counter'],1)
    def test_creation_of_empty_mapping_preserves_other_effect_added_fields(self):
        a={'buffs':{'1':{'native':1}},'status':{'a':1},'version':1}
        b={'buffs':{},'status':{'b':2},'version':1}
        self.assertEqual(compose(None,[a,b]),dict(buffs={'1':{'native':1}},status={'a':1,'b':2},version=1))
    def test_conflicting_writes_fail_before_mutating_source(self):
        base={'status':{'value':1}};before=copy.deepcopy(base)
        with self.assertRaisesRegex(ValueError,'conflict'):compose(base,[{'status':{'value':2}},{'status':{'value':3}}])
        self.assertEqual(base,before)
    def test_identical_write_is_idempotent_and_missing_differs_from_none(self):
        base={'x':None};p=make(base,{'x':2,'y':None})
        self.assertEqual(apply(apply(base,p),p),{'x':2,'y':None})
        with self.assertRaisesRegex(ValueError,'conflict'):apply({},p)
    def test_dict_removal_detects_later_nested_changes(self):
        p=make({'a':{'x':1}},{});
        with self.assertRaisesRegex(ValueError,'conflict'):apply({'a':{'x':2}},p)
    def test_independent_native_allocator_collision_is_explicit(self):
        a={'buffs':{'1':{'10':dict(native=True,source=1,serial=7)}}}
        b={'buffs':{'1':{'11':dict(native=True,source=1,serial=7)}}}
        with self.assertRaisesRegex(ValueError,'allocators collided'):validate_native_instances(compose({},[a,b]),1)
    def test_infinity_lifetime_is_preserved_without_nan(self):
        x={'buffs':{'scene':{'until':float('inf')}}};self.assertEqual(apply({},make({},x)),x)
        with self.assertRaises(ValueError):make({},dict(x=float('nan')))


class BianfuCareerCompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.LocalBridgeWorldTests.setUpClass()
    def test_actual_recovery_buff_break_and_career_effect_share_one_store(self):
        f=fixture.LocalBridgeWorldTests();f.setUp();self.addCleanup(f.doCleanups)
        f.opened();e=f.e;f.effect.powers[9]=(10,1000);ctx=f.context()
        shield=e.bianfu_controller;quote=shield.quote_damage(ctx['scope'],'one-actual-hit',70,ctx['powers'],expected_hp=ctx['powers'][0])
        self.assertTrue(quote.before.instance);self.assertFalse(quote.after.instance)
        local=bianfu.prepare(e,quote,ctx,registry=bianfu.world_registry(f.w,e,ctx))
        draft=e.fresh_state(ctx['scope']);draft['career_semantics']={'5':{'test_counter':1}}
        actor=next(iter(f.w.state['mobs']))
        from native_career_target_registry import bind
        career=effects.prepare(e,[dict(kind='target_stat',source_root=17103001,target=actor,
            field='external_defense',multiplier=.9,seconds=5)],draft,dict(ctx,root=17103001),registry=bind(f.w,e,ctx))
        predicted=compose(e.state,[local.state_after,career.state]);validate_native_instances(predicted,e.actor)
        self.assertNotIn('171091',predicted.get('buffs',{}).get(str(e.actor),{}))
        bianfu.validate(local,ctx['powers']);effects.validate(career)
        proposed=copy.deepcopy(f.store.state);f.store._commit(proposed)
        shield.commit(quote,ctx['powers']);bianfu.committed(local,ctx['powers'])
        effects.install(career,merge_state=True)
        self.assertEqual(e.state,predicted)
        self.assertEqual(e.state['career_semantics']['5']['test_counter'],1)


if __name__=='__main__':unittest.main()
