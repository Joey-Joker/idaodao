"""Actual existing public/private registries in isolated owner fixtures."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.combat import test_entry_world as public
from static.combat import audit_normal_skill_routes as private
from native_entry_world import snapshot
from native_entry_runtime import _snapshot
import native_career_target_registry as targets
from native_career_mechanic_facts import augment


class CareerTargetRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        public.WorldEntryTests.setUpClass();private.fixture.RuntimeTests.setUpClass()
        cls.profiles=private.load_profiles(130)
    def world(self):
        f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        e=f.skills.entry_skills;ctx=snapshot(f.w,dict(spell=17103001,flow=0,target=0))
        return f,e,ctx,targets.bind(f.w,e,ctx)
    def test_public_target_selected_and_cas_resource_position_generation(self):
        f,e,ctx,reg=self.world();actor=next(iter(f.w.state['mobs']))
        for field,value in [('generation',999),('hp',(1,112)),('physical_position',(0,0,0,0))]:
            snap=targets.selected(reg,actor);old=copy.deepcopy(snap.node)
            snap.node[field]=value
            with self.assertRaisesRegex(ValueError,'changed'):targets.validate(snap)
            snap.node.clear();snap.node.update(old)
            self.assertTrue(targets.validate(targets.selected(reg,actor)))
    def test_public_filter_rejects_service_dead_hidden_foreign_scene(self):
        f,e,ctx,reg=self.world();actor=next(iter(f.w.state['mobs']));node=f.w.state['mobs'][actor]
        for change in(dict(service=True),dict(enemy=False),dict(alive=False),dict(visible=False),
                      dict(hp=(0,node['hp'][1])),dict(scene='other'),dict(map_id=1)):
            original=copy.deepcopy(node);node.update(change)
            with self.assertRaises(ValueError):targets.selected(reg,actor)
            node.clear();node.update(original)
        with self.assertRaises(ValueError):targets.selected(reg,e.actor)
    def test_sphere_requires_same_layer_and_three_dimensional_radius(self):
        f,e,ctx,reg=self.world();actor=next(iter(f.w.state['mobs']));node=f.w.state['mobs'][actor]
        origin=ctx['position'];node['physical_position']=(origin[0],origin[1],origin[2]+501,origin[3])
        self.assertNotIn(actor,[t.actor for t in targets.within(reg,origin,500)])
        node['physical_position']=(*origin[:3],origin[3]+1)
        self.assertNotIn(actor,[t.actor for t in targets.within(reg,origin,500)])
        with self.assertRaises(ValueError):targets.within(reg,origin,10001)
    def test_service_registry_change_and_unsealed_registry_rejected(self):
        f,e,ctx,reg=self.world();actor=next(iter(f.w.state['mobs']))
        f.c.npcs.by_actor[actor]={}
        with self.assertRaisesRegex(ValueError,'registry changed'):targets.selected(reg,actor)
        with self.assertRaisesRegex(ValueError,'Sealed'):targets.within(dict(scope=reg.scope),ctx['position'],500)
    def test_private_same_rid_replacement_revokes_old_lifetime_token(self):
        c=private.RouteCase(self.profiles[2]);self.addCleanup(c.close);e=c.skills.entry_skills
        ctx=_snapshot(c.r,dict(spell=15305001,flow=0,target=0,observe_only=True))
        reg=targets.bind(c.r,e,ctx);snap=targets.selected(reg,c.r.boss['actor'])
        self.assertEqual(snap.generation,id(c.r.boss))
        c.r.boss=copy.deepcopy(c.r.boss)
        with self.assertRaisesRegex(ValueError,'lifetime changed'):targets.validate(snap)
    def test_facts_preserve_unknown_native_statuses_and_real_target_hp(self):
        from native_career_description_gate import project
        c=private.RouteCase(project(self.profiles[2]));self.addCleanup(c.close);e=c.skills.entry_skills
        ctx=_snapshot(c.r,dict(spell=15305001,flow=0,target=0,observe_only=True))
        out=augment(c.r,e,ctx,root=15305001,flow=0,generation=1)
        self.assertEqual(out['target_powers'][0],c.r.boss['hp'])
        self.assertTrue(out['target_is_boss']);self.assertFalse(out['target_is_player'])
        self.assertIsNone(out['native_target_super_armor']);self.assertIsNone(out['native_target_control_immune'])
        self.assertFalse(out['target_super_armor']);self.assertFalse(out['target_is_elite'])
        self.assertFalse(out['party_authorized']);self.assertEqual(out['party_members'],[])
        self.assertNotIn('now',ctx)


if __name__=='__main__':unittest.main()
