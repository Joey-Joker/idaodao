"""Original topology remains unknown;offline root still requires real XP.

Pure retained resources + real Skills/Runtime/temp Store. No production patch.
"""
from pathlib import Path
import copy,sys,unittest
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE.parent/'dungeons')]
import test_dungeon_runtime as fixture
from career_profiles import load_profiles
from native_gameplay import Skills
from native_dungeon_damage import catalog_from_profile,_resolve,DamageRejected

ROOT_SKILL=13400001
CHILDREN=(13400101,13400201,13401001,13401101,13401201,13401301,13401401,13401501,13401601,13401701)

class GaibangRootBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.RuntimeTests.setUpClass();cls.profile=load_profiles(130)[3]
    def setUp(self):
        self.f=fixture.RuntimeTests('test_terrain_before_spawn_and_original_hp_and_physical_coordinates')
        self.f.setUp();self.addCleanup(self.f.doCleanups);self.f.spawn()
        self.r=self.f.rt;self.profile=copy.deepcopy(type(self).profile);self.r.c.profile=self.profile
        self.skills=Skills(CORE/'player_speed_candidate.dat',self.r.emit,profile=self.profile,actor=fixture.ACTOR,clock=self.f.clock)
        self.skills.skillbar.root=Path(self.f.tmp.name);self.skills.skillbar.path=Path(self.f.tmp.name)/'isolated.skillbar.json'
        self.r.c.active[0]=self.skills;self.r.wudu_tracking=None
        self.f.terrain.point=(self.r.boss['physical'][0]+100,*self.r.boss['physical'][1:])
        state=copy.deepcopy(self.f.store.state);state.powers[0]=(self.profile['fight'][0],self.profile['fight'][0]);self.f.store._commit(state)
    def route(self,spell,flow):
        # Synthetic schema-valid C2S, not claimed as an observed Gai input.
        frame=fixture.request(spell,flow,self.r.boss['actor'])
        pre=self.r.preflight(0x172,frame)
        return pre if pre is not None else self.r.accepted(self.skills.handle_request(0x172,frame) or[])
    def test_missing_original_xp_pair_rejects_root_before_any_child_visual_or_damage(self):
        hp=self.r.boss['hp'];raw=self.f.store.path.read_bytes();powers=copy.deepcopy(self.f.effect.powers)
        packets=self.route(ROOT_SKILL,51)
        self.assertTrue(packets);self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x17D])
        self.assertTrue(any(e=='dungeon_cast_rejected' and row.get('spell')==ROOT_SKILL and row.get('reason')=='xp_unavailable' for e,row in self.f.events))
        self.assertNotIn((ROOT_SKILL,51),self.r.casts)
        self.assertEqual(self.r.boss['hp'],hp);self.assertEqual(self.f.store.path.read_bytes(),raw)
        self.assertEqual(self.f.effect.powers,powers);self.assertEqual(self.r.context['casts'],[]);self.assertEqual(self.r.cooldowns,{})
    def test_all_ten_children_are_not_current_cast_permissions_or_normal_chain(self):
        before=self.f.store.path.read_bytes();hp=self.r.boss['hp']
        for i,child in enumerate(CHILDREN,100):
            self.assertNotIn(child,self.skills.spells);self.assertNotIn(child,self.profile['skills'])
            packets=self.route(child,i)
            self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x17D])
            self.assertTrue(any(e=='unsupported_spell' and row.get('spell')==child for e,row in self.f.events))
        self.assertEqual(self.r.boss['hp'],hp);self.assertEqual(self.f.store.path.read_bytes(),before)
        self.assertEqual(self.r.context['casts'],[])
    def test_resource_edges_have_unknown_topology_not_a_proven_executable_default(self):
        rows={r['id']:r for r in self.profile['resources']['rows']};root=rows[ROOT_SKILL]
        self.assertEqual(root['subSkills']['values'],list(CHILDREN));self.assertEqual(root['behaviorID'],0)
        self.assertEqual(root['logicFunction'],'0x0');self.assertEqual(root['preCastFunction'],'0x0')
        self.assertNotIn(ROOT_SKILL,self.profile['branches']);self.assertFalse(self.profile.get('script_casts'))
        # This snapshot only collected0x80 words plus listed scalar fields.
        # In particular it did not read NeedsStatus: absence is not a null gate.
        self.assertEqual(len(root['words']),32)
        self.assertFalse(any('needsstatus'in k.lower() for r in rows.values() for k in r))
        data=catalog_from_profile(self.profile)
        with self.assertRaisesRegex(DamageRejected,'variant_children_require_resolved_spell'):_resolve(ROOT_SKILL,data,None,True)
        for child in CHILDREN:
            self.assertEqual(rows[child]['group_at8'],child)
        leaves,_=_resolve(ROOT_SKILL,data,13400101,True)
        self.assertEqual([leaf['skill_id'] for leaf in leaves],[13400101])
        self.assertGreater(leaves[0]['node']['fields']['m_fLifeDamageFactor'],0)
        # The positive quote is conditional on an already accepted child; the
        # normal routes require a separately declared scoped offline scheduler;
        # the generic resolver must not silently aggregate ten original edges.

if __name__=='__main__':unittest.main()
