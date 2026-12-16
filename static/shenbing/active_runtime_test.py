"""Actual original KongQueLing five-rank routes, never live state or save IO."""
from pathlib import Path
import copy,sys,unittest
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_shenbing_active as active

ACTOR=0x1000000001234;TARGET=0x2000000001234

def progress(level):return dict(rows={13:dict(level=level,zhiliao={},zhuhun=1)},qls_enabled=0,last_toggle=0)
def profile(level=28):
    root=active.ROOTS[level]
    return active.project(dict(id=5,skills=[17101001,root],_shenbing_skills=[root],resources={'rows':[]}),progress(level))
def context(height=0):return dict(target=TARGET,target_is_player=False,target_is_boss=True,distance=100,
    native_height=height,powers={0:(100,200),1:(50,100)},scope=(ACTOR,10001,'scene',0))
def controller(p=None):return SimpleNamespace(actor=ACTOR,profile=p or profile(),check=lambda *_:None,fresh_state=lambda _:{})

class ActiveTests(unittest.TestCase):
    def test_all_five_owned_roots_have_exact_source_metadata_and_no_hidden_grant(self):
        for level,root in active.ROOTS.items():
            with self.subTest(level=level):
                p=profile(level);data=active.entry_resources(p)
                self.assertEqual(set(data['entries']),{root})
                self.assertEqual(p['skills'],[17101001,root]);self.assertGreater(len(data['rows']),1)
                self.assertTrue(all(sid not in p['skills']for sid in data['rows']if sid!=root))
                self.assertEqual(data['rows'][root]['cdLength'],300000.)
                self.assertEqual(active.cooldown(root)['native_cd_ms'],300000)
                self.assertEqual(next(g['duration_ms']for g in active.cooldown(root)['groups']if g['id']==120),300000.)
    def test_unowned_and_wrong_learned_rank_do_not_become_permissions(self):
        p=dict(id=5,skills=[],_shenbing_skills=[])
        self.assertNotIn('_shenbing_active',active.project(p,progress(27)))
        with self.assertRaises(ValueError):active.project(p,progress(28))
        p=profile();p['skills']=[17101001]
        with self.assertRaises(ValueError):active.entry_resources(p)
    def test_ground_and_air_select_original_target_modes(self):
        for level,root in active.ROOTS.items():
            p=profile(level)
            name,calls=active.route(p,root,0)
            self.assertEqual(name,'ground');self.assertEqual(len(calls),1)
            self.assertEqual(calls[0]['target_mode'],'selected_hostile')
            name,calls=active.route(p,root,1)
            self.assertEqual(name,'air');self.assertEqual([c['target_mode']for c in calls],['self','selected_hostile','selected_hostile'])
            self.assertEqual(calls[0]['skill'],202664036);self.assertEqual(calls[1]['skill'],202664037)
    def test_unknown_height_target_or_air_geometry_reject_before_any_cost(self):
        e=SimpleNamespace(actor=ACTOR,profile=profile());original=context(1)
        for change in ({},{'target':0},{'target':ACTOR},{'native_height':None},{'native_height':float('nan')},{'target_is_player':True}):
            c=dict(original,**change)
            with self.assertRaises(ValueError):active.before_plan(e,202663011,c)
        self.assertEqual(original,context(1))
    def test_phase_self_support_does_not_target_enemy(self):
        p=profile();e=controller(p);c=active.before_plan(e,202663011,context(100),air_motion_supported=True)
        stages=[dict(skill=x['skill'])for x in c['shenbing_active_route']['calls']]
        plan=active.prepare_plan(e,dict(spell=202663011,stages=stages),c)
        phase=dict(root=202663011,skill=stages[0]['skill'],shenbing_active=active.phase_annotation(plan['stages'][0]))
        actual=active.phase_context(e,phase,context(100))
        self.assertEqual(actual['target'],ACTOR);self.assertEqual(actual['distance'],0)
        self.assertEqual(c['target'],TARGET)
        phase['skill']=202663033
        with self.assertRaises(ValueError):active.phase_context(e,phase,c)
    def test_original_gated_support_can_skip_but_damage_phase_cannot_reorder_or_duplicate(self):
        e=controller();c=active.before_plan(e,202663011,context(100),air_motion_supported=True)
        calls=c['shenbing_active_route']['calls'];valid=[dict(skill=x['skill'])for x in calls[1:]]
        self.assertEqual(len(active.prepare_plan(e,dict(spell=202663011,stages=valid),c)['stages']),2)
        for stages in ([valid[1],valid[0]],valid+[valid[1]],[valid[0]]):
            with self.assertRaises(ValueError):active.prepare_plan(e,dict(spell=202663011,stages=stages),c)
    def test_original_ground_leaves_quote_real_positive_damage(self):
        from native_dungeon_damage import Combatant,CombatStats,_raw_node,quote_player_attack,POLICY
        import random
        for level,root in active.ROOTS.items():
            p=profile(level);_,calls=active.route(p,root,0);sid=calls[-1]['skill']
            row=active.material()['rows'][str(sid)]
            caster=Combatant(ACTOR,'player',1000,1000,position=(0,0,0,0),
                stats=CombatStats(external_attack=(1000,1000),internal_attack=(1000,1000)),
                learned_skills=(sid,),skill_catalog={'nodes':{str(sid):_raw_node(row)}})
            target=Combatant(TARGET,'npc',1000000,1000000,position=(100,0,0,0))
            quote=quote_player_attack(sid,caster,target,policy=POLICY,rng=random.Random(1),aggregate_combo=False)
            self.assertGreater(quote['damage'],0);self.assertLess(quote['new_hp'][0],target.hp)
    def test_existing_entry_runner_executes_clear_groups_and_ground_route(self):
        from career_profiles import load_profiles
        from native_entry_skills import EntrySkills
        root=active.ROOTS[28];p=load_profiles(140)[5]
        p['skills']=[*p['skills'],root];p['_shenbing_skills']=[root]
        p=active.project(p,progress(28));e=EntrySkills(ACTOR,p,clock=lambda:0.)
        recovered=active.entry_resources(p);e.rows.update(recovered['rows']);e.data['entries'].update(recovered['entries'])
        e.entries=frozenset(set(e.entries)|{root})
        c=active.before_plan(e,root,context(0));e.scope=c['scope'];e.state=e.fresh_state(c['scope'])
        e.state['buffs'][str(ACTOR)]={'99':dict(id=99,group=11017,until=100.,native=False,categories=[])}
        plan=active.prepare_plan(e,e.plan(root,42,0.,c),c)
        self.assertNotIn('99',plan['state']['buffs'][str(ACTOR)])
        self.assertEqual(plan['stages'][0]['skill'],202663022)
        self.assertEqual(plan['stages'][0]['shenbing_active']['target_mode'],'selected_hostile')
        self.assertIn('99',e.state['buffs'][str(ACTOR)])

if __name__=='__main__':unittest.main()
