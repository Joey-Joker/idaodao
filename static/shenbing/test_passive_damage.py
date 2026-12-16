from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_passive_damage import POLICY,project,quote,original_rows
from native_shenbing_passives import PassiveRejected,resources
from native_dungeon_damage import Combatant,CombatStats,_raw_node
from shenbing_state import default_progress

ACTOR=0x1000000000123;NPC=0x2000000000123
def progress(level):
    p=default_progress();p['rows'][11]=dict(level=level,zhuhun=int(level>16),zhiliao={});return p
def pair(root,hp=20000):
    c=Combatant(ACTOR,'player',1000,1000,level=130,position=(0,0,0,0),
        stats=CombatStats(external_attack=(1000,1000),internal_attack=(500,500),crit_rate=0),
        learned_skills=(root,),skill_catalog={'nodes':{str(root):_raw_node(original_rows()[root])}})
    n=Combatant(NPC,'npc',hp,100000,level=130,position=(100,0,0,0),
        stats=CombatStats(external_defense=400,internal_defense=400,block_rate=0))
    return c,n
class Rolls:
    def __init__(self,values=(.1,.99,.1)*8):self.values=iter(values)
    def random(self):return next(self.values)

class DrinkingDamageTests(unittest.TestCase):
    def plan(self,root=17121901,hp=20000,level=0,**kw):
        c,n=pair(root,hp);return project(progress(level),c,n,root_skill=root,policy=POLICY,**kw)
    def test_explicit_offline_rate_and_total_damage_policy_changes_real_quote(self):
        p=self.plan();node=p.caster.skill_catalog['nodes']['17121901']
        base=original_rows()[17121901];self.assertEqual(node['fields']['m_nLifeDamageValue'],26)
        self.assertEqual(p.caster.stats.crit_rate,999)
        result=quote(p,rng=Rolls());hit=result['hits'][0]
        self.assertEqual(hit['crit_chance'],.8);self.assertTrue(hit['critical'])
        self.assertGreater(hit['raw_damage'],0);self.assertLess(result['damage'],p.target.hp)
        self.assertFalse(result['resources_consumed']);self.assertFalse(result['shenbing_drinking']['original_server_arithmetic'])
        self.assertEqual(base['words'][25],13)
    def test_rate_addition_keeps_shared_eighty_percent_cap_and_is_not_claimed_forcecrit(self):
        result=quote(self.plan(),rng=Rolls((.1,.99,.99)))
        self.assertFalse(result['hits'][0]['critical']);self.assertEqual(result['hits'][0]['crit_chance'],.8)
    def test_original_thresholds_and_group_exclusions_control_projection(self):
        self.assertEqual(self.plan(hp=20001).operations,())
        self.assertEqual(self.plan(level=28,hp=24001).operations,())
        self.assertTrue(self.plan(level=32,hp=29999).operations)
        self.assertEqual(self.plan(level=32,hp=29999,target_buff_groups=[151110]).operations,())
    def test_conditional_logic_is_extra_literal_hit_not_uniform_double_base(self):
        for root,dtype,factor,flat,param in((14114001,5,.105,1,.13125),(20002001,2,.46,16,.575)):
            with self.subTest(root=root):
                p=self.plan(root=root)
                self.assertEqual(len(p.supplemental),1)
                f=p.supplemental[0]['fields']
                self.assertEqual((f['m_eLifeDamageType'],f['m_fLifeDamageFactor'],f['m_nLifeDamageValue'],f['m_fLifeDamageParam']),
                    (dtype,factor,flat,param))
                original=_raw_node(original_rows()[root])['fields']
                self.assertEqual(p.caster.skill_catalog['nodes'][str(root)]['fields'],original)
                result=quote(p,rng=Rolls());self.assertEqual(len(result['hits']),2)
                extra=result['hits'][1]
                self.assertEqual(extra['ignored_LifeDamageParam'],param)
                self.assertEqual(extra['original_conditional_DoDamage']['arguments'][0],{5:'HideWeapon',2:'ROD'}[dtype])
                self.assertEqual(result['damage'],sum(h['damage']for h in result['hits']))
                self.assertEqual(result['feedback']['power_sync']['powers'][0],result['new_hp'])
    def test_soul_and_weather_survive_drinking_followup_and_image_hp_rebase(self):
        from dataclasses import replace
        from native_career_image_area import rebase
        from native_dungeon_damage import damage_row
        root=20002001;c,n=pair(root)
        c=replace(c,stats=replace(c.stats,extra_attack=(1000,1000),weather_attack_bonus=200))
        plan=quote(project(progress(32),c,n,root_skill=root,policy=POLICY),rng=Rolls())
        first,follow=plan['feedback']['event37']
        self.assertEqual(first[0],NPC);self.assertEqual(follow[0],NPC)
        self.assertTrue(all(0<row[5]<row[4]<row[1] for row in (first,follow)))
        self.assertEqual(damage_row(NPC,plan)[4:],(first[4]+follow[4],first[5]+follow[5]))
        capped=rebase(plan,(90,n.max_hp))
        self.assertEqual(capped['feedback']['event37'],[(NPC,90,0,1,35,6),(NPC,0,0,1)])
        self.assertEqual(damage_row(NPC,capped),(NPC,90,0,1,35,6))

    def test_conditional_logic_disabled_above_threshold_and_after_killing_base(self):
        p=self.plan(root=20002001,hp=20001)
        self.assertEqual(p.supplemental,());self.assertEqual(len(quote(p,rng=Rolls())['hits']),1)
        p=self.plan(root=20002001,hp=1)
        result=quote(p,rng=Rolls());self.assertTrue(result['killed']);self.assertEqual(len(result['hits']),1)
    def test_selected_child_only_preserves_current_overlay_and_no_sibling_sum(self):
        root=11118001;c,n=pair(root)
        child=11118101;source=_raw_node(original_rows()[child]);source['fields']['m_nLifeDamageValue']=123
        c.skill_catalog['nodes'][str(child)]=copy.deepcopy(source)
        p=project(progress(32),c,n,root_skill=root,resolved_skill=child,policy=POLICY)
        self.assertEqual(p.caster.skill_catalog['nodes'][str(child)]['fields']['m_nLifeDamageValue'],246)
        result=quote(p,rng=Rolls());self.assertEqual([h['skill_id']for h in result['hits']],[child])
        self.assertEqual(c.skill_catalog['nodes'][str(child)]['fields']['m_nLifeDamageValue'],123)
    def test_fresh_projection_and_original_learned_permissions_required(self):
        p=self.plan()
        with self.assertRaisesRegex(PassiveRejected,'already_projected'):
            project(progress(32),p.caster,p.target,root_skill=17121901,policy=POLICY)
        c,n=pair(17121901)
        from dataclasses import replace
        with self.assertRaisesRegex(PassiveRejected,'root_not_learned'):
            project(progress(32),replace(c,learned_skills=()),n,root_skill=17121901,policy=POLICY)
        with self.assertRaisesRegex(PassiveRejected,'policy_required'):
            project(progress(32),c,n,root_skill=17121901,policy='official')
    def test_all_twenty_eight_original_definitions_project_without_family_guessing(self):
        edges=resources()['drinking_native']['edges'];seen=set()
        for row in resources()['drinking_roots']:
            root=row['skill_id'];descendants={root}
            for _ in range(8):descendants|={e['child']for e in edges if e['parent']in descendants}
            c,n=pair(root)
            for sid in descendants:
                p=project(progress(32),c,n,root_skill=root,resolved_skill=sid,policy=POLICY)
                self.assertEqual(p.resolved_skill,sid);seen.add(sid)
        self.assertEqual(len(seen),28)

if __name__=='__main__':unittest.main()
