"""Original payload arithmetic evidence is separate from trigger authorization."""
from pathlib import Path
import json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_advanced import decorate_node
from native_dungeon_damage import Combatant,CombatStats,quote_attack,POLICY
HERE=Path(__file__).resolve().parent
class GongxinSourceTests(unittest.TestCase):
    def test_exact_group_members_are_not_synthetic_group_times100_ids(self):
        audit=json.loads((HERE/'advanced_effect_gongxin_audit.json').read_bytes())
        groups={g:[r['id']for r in audit['group_members']if r['group']==g]for g in(2500600,2500700,2500800)}
        self.assertEqual(groups,{2500600:[2500600,2500601],2500700:[2500700,2500701],2500800:[2500800,2500801,2500810,2500811]})
        self.assertEqual([r['id']for r in audit['group_members']if r['typed_full_callbacks_captured']],[2500600,2500700,2500800])
    def test_current_grant_chain_only_proves_gongli_add_not_free_payload_learning(self):
        audit=json.loads((HERE/'advanced_effect_gongxin_audit.json').read_bytes())
        for level in audit['current_god16_grants']:
            if level['level']==0:
                self.assertEqual(level['skill_ids'],[]);continue
            self.assertEqual(level['skill_ids'],[77140332+level['level']])
            effect=audit['current_grant_effects'][str(level['skill_ids'][0])]
            self.assertEqual(len(effect['ops']),1)
            op=effect['ops'][0]
            self.assertEqual((op['function'],op['property'],op['value']),('ModifyPrimeProperty','gongli',20.*level['level']))
        self.assertIn('移除了窍穴系统',audit['qiaoxue_removal_notice'])
        self.assertEqual(len(audit['old_qiaoxue_abilities']),16)
    def test_real_original2500600_scalar_overlay_reaches_calculator_without_claiming_authorization(self):
        d=json.loads((HERE/'a54e965d470840f1848b279d865fed46_combat_resources_elevated.json').read_bytes())
        row=next(r for r in d['active']['rows']if r['id']==2500600);w=row['words']
        self.assertTrue(all(f['null']for f in row['functions'].values()))
        f=lambda i:struct.unpack('<f',struct.pack('<I',w[i]))[0]
        node=dict(id=row['id'],fields=dict(m_eLifeDamageType=w[24],m_nLifeDamageValue=w[25],
            m_fLifeDamageFactor=f(26),m_fLifeDamageParam=f(27),m_fGongLiDamageFactor=f(28)),
            selection=row['selection'],functions={},declared_subskills=[])
        caster=Combatant(0x1000000000001,'player',100,100,learned_skills=(2500600,),stats=CombatStats(external_attack=(1000,1000)))
        target=Combatant(0x2000000000001,'npc',10000,10000,position=(100,0,0,0))
        def calculate(n):return quote_attack(2500600,caster,target,policy=POLICY,catalog_data=dict(nodes={'2500600':n}),rng=lambda:.5)['damage']
        # This controlled learned_skills fixture tests arithmetic ONLY. It does
        # not grant the production player a skill absent its ownership source.
        self.assertEqual(calculate(node),400)
        derived=decorate_node(node,[251021137],skill_group=row['group_at8'])
        self.assertEqual(calculate(derived),440)
    def test_future_typed_reader_is_only_a_plan(self):
        plan=json.loads((HERE/'advanced_effect_gongxin_read_plan.json').read_bytes())
        self.assertEqual(plan['execution_status'],'PLAN_ONLY_NOT_RUN')
        self.assertFalse(plan['process_access'])
        self.assertEqual(len(plan['SkillData']['required_current_grant_ids']),16)
        self.assertEqual(len(plan['SkillData']['old_ability_ids']),48)

if __name__=='__main__':unittest.main()
