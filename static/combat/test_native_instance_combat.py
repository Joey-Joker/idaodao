"""Pure combat quotes preserve original sources and reject invalid world state."""
from pathlib import Path
import copy,json,sys,unittest
HERE=Path(__file__).resolve().parent;BASE=HERE.parents[1];sys.path.insert(0,str(BASE))
from native_instance_combat import quote_player_attack,quote_npc_attack,CombatRejected,LOCAL_POLICY

PLAYER=0x10000034fa033;NPC=0x2000000000049

def profile():
    fight=[0]*169;fight[0]=6000;fight[2]=100;fight[3]=300;fight[7]=1000;fight[8]=1200;fight[91]=12345
    return dict(actor_id=PLAYER,fight=fight,skills=[17100001,17105001,17106001,17107001,26261],branches={17100001:17100101})

def monster(template=10105649):
    doc=json.loads((BASE/'static/dungeons/single_longshoushan_spawns.json').read_text(encoding='utf-8'))
    value=copy.deepcopy(next(r for r in doc['bosses'] if r['template_id']==template))
    value.update(actor=NPC,enemy=True,position=(0,0,0,0),next_attack_at=0)
    return value

def cast(spell=17106001,target=NPC):return dict(spell_id=spell,request_flow=7,selected_target_id=target)

class InstanceCombatTests(unittest.TestCase):
    def quote(self,req=None,mob=None,pos=(100,0,0,0),p=None):
        return quote_player_attack(req or cast(),p or profile(),[mob or monster()],pos,policy=LOCAL_POLICY,now=10)
    def test_dynamic_child_exact_source_and_no_mutation(self):
        req=cast();p=profile();mob=monster();before=copy.deepcopy((req,p,mob))
        result=self.quote(req,mob,p=p)
        self.assertEqual(result['source']['path'],[17106001,17106501])
        self.assertEqual(result['damage_skill'],17106501);self.assertEqual(result['maximum_reach'],'1400')
        self.assertEqual(result['raw_damage'],325)
        self.assertEqual(result['new_hp'],(9406-325,9406))
        self.assertEqual(result['feedback']['event37'],(NPC,325,9406-325,0))
        self.assertEqual((req,p,mob),before)
    def test_explicit_existing_combo_branch_and_unknown_logic_rejection(self):
        result=self.quote(cast(17100001))
        self.assertEqual(result['source']['path'],[17100001,17100101])
        self.assertEqual(result['maximum_reach'],'500')
        with self.assertRaisesRegex(CombatRejected,'Combined/conditional'):self.quote(cast(26261))
    def test_damage_changes_with_current_attack_and_does_not_default_to_constant(self):
        low=self.quote();p=profile();p['fight'][7]*=2;p['fight'][8]*=2
        high=self.quote(p=p)
        self.assertGreater(high['damage'],low['damage']);self.assertNotEqual(low['damage'],100)
    def test_life_boundary_clamps_overkill_and_never_negative(self):
        mob=monster();mob['hp']=[1,9406]
        result=self.quote(mob=mob)
        self.assertEqual((result['damage'],result['new_hp'],result['killed']),(1,(0,9406),True))
        self.assertEqual(result['feedback']['unit_dead_actor'],NPC)
        mob['hp'][0]=0
        with self.assertRaises(CombatRejected):self.quote(mob=mob)
    def test_selected_enemy_visibility_identity_and_geometry_are_required(self):
        for req in (cast(target=0),cast(target=PLAYER),cast(target=NPC+1)):
            with self.assertRaises(CombatRejected):self.quote(req)
        for changed in (dict(enemy=False),dict(visible=False),dict(position=(0,0,None,0)),dict(position=(0,0,0,1))):
            mob=monster();mob.update(changed)
            with self.assertRaises(CombatRejected):self.quote(mob=mob)
        self.quote(pos=(1400,0,0,0))
        with self.assertRaisesRegex(CombatRejected,'target_out_of_range'):self.quote(pos=(1401,0,0,0))
        with self.assertRaisesRegex(CombatRejected,'target_out_of_range'):self.quote(pos=(0,0,1401,0))
    def test_npc_original_stats_range_cooldown_and_cas_fields(self):
        p=profile();mob=monster();before=copy.deepcopy((p,mob))
        result=quote_npc_attack(mob,p,(320,0,0,0),(6000,6000),10,policy=LOCAL_POLICY)
        self.assertEqual((result['damage_skill'],result['raw_damage'],result['damage']),(62105,65,65))
        self.assertEqual(result['new_hp'],(5935,6000));self.assertEqual(result['next_attack_at'],11.5)
        self.assertEqual(result['expected_next_attack_at'],0)
        self.assertEqual((p,mob),before)
        self.assertIsNone(quote_npc_attack(mob,p,(321,0,0,0),(6000,6000),10,policy=LOCAL_POLICY))
        mob['next_attack_at']=11.5
        self.assertIsNone(quote_npc_attack(mob,p,(100,0,0,0),(6000,6000),11.49,policy=LOCAL_POLICY))
    def test_eagle_ranged_minimum_and_three_distinct_original_sources(self):
        p=profile();xu=monster(10105653);eagle=monster(10105666)
        result=quote_npc_attack(xu,p,(100,0,0,0),(6000,6000),10,policy=LOCAL_POLICY)
        self.assertEqual((result['damage_skill'],result['damage'],result['cooldown_ms']),(61001,230,2000))
        self.assertIsNone(quote_npc_attack(eagle,p,(699,0,0,0),(6000,6000),10,policy=LOCAL_POLICY))
        result=quote_npc_attack(eagle,p,(700,0,0,0),(6000,6000),10,policy=LOCAL_POLICY)
        self.assertEqual((result['damage_skill'],result['damage'],result['next_attack_at']),(66601,465,15))
    def test_bad_stats_policy_state_and_duplicate_visibility_fail_closed(self):
        p=profile();p['fight'][7]=-1
        with self.assertRaises(CombatRejected):self.quote(p=p)
        with self.assertRaises(CombatRejected):quote_player_attack(cast(),profile(),[monster(),monster()],(0,0,0,0),policy=LOCAL_POLICY,now=1)
        with self.assertRaises(CombatRejected):quote_player_attack(cast(),profile(),[monster()],(0,0,0,0),policy='official',now=1)
        with self.assertRaises(CombatRejected):quote_player_attack(cast(),profile(),[monster()],(0,0,0,0),policy=LOCAL_POLICY,now=float('nan'))
        with self.assertRaisesRegex(CombatRejected,'stale_player_maximum_hp'):quote_npc_attack(monster(),profile(),(0,0,0,0),(1,2),10,policy=LOCAL_POLICY)

if __name__=='__main__':unittest.main()
