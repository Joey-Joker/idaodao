import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_effects import compose_sources,core_effects,IdentityEffectError
from identity_catalog import IdentityCatalog


def modifier(value='8',*,family='primary',affects=True):
    op={'family':family,'operator':'Add','exact_value':value,'affects_zhanli':affects,
        'conditions':False,'unsupported':[]}
    if family=='primary':op['primary_index']=1
    else:op.update(wire_index=0,definition_row_id=1,precision='1')
    return op
def skill(sid=927101,rank=1,ops=None):
    # Synthetic normalized source exercises mechanics; actual source evidence
    # must come from the separately reviewed RPM reader/catalog builder.
    return {'skill_id':sid,'group_id':9271,'rank':rank,'ops':[modifier()] if ops is None else ops,'conditions':[],'unsupported':[]}
def state():
    return {'identities':[{'identity_id':8,'identity_index':1,'identity_state':2,'level':1,
        'consume_exp':0,'talents':[{'talent_id':58,'talent_level':1}]}]}
def source(row):return {'skills':{str(row['skill_id']):row},'literal_to_rows':{}}


class IdentityEffectsTests(unittest.TestCase):
    def test_real_rpm_927101_and_927102_primary_and_combat_effects(self):
        from native_growth_profile import apply_sources
        for rank,sid,primary_delta,hp_delta,attack_delta in ((1,927101,8,40,1),(2,927102,16,80,3)):
            core=state();core['identities'][0]['talents'][0]['talent_level']=rank
            result=compose_sources(core) # Real303-row original RPM catalog.
            self.assertEqual(result['skill_entries'],[{'group_id':927101,'level':rank,'skill_id':sid,'type':0}])
            self.assertEqual(result['sources'][0]['primary'][1],str(primary_delta))
            base={'id':5,'primary':[10]*6,'primary_cache':[10]*6+[0,0],'fight':[1000,1000]+[0]*167,'powers':[1000,1000]+[0]*13}
            after=apply_sources(base,result['sources'])
            # Original AC_WUDU GenGu coefficients: HP5 and outer attack0.2.
            self.assertEqual(after['fight'][0]-base['fight'][0],hp_delta)
            self.assertEqual(after['fight'][7]-base['fight'][7],attack_delta)
            self.assertEqual(after['fight'][8]-base['fight'][8],attack_delta)
            self.assertEqual(after['primary'][1]-base['primary'][1],primary_delta)
    def test_real_catalog_all160_passives_are_unconditional_flat_sources(self):
        from identity_effects import resources,_source
        data=resources();supported=[r for r in data['skills'].values() if not r['unsupported']]
        self.assertEqual(len(data['skills']),303);self.assertEqual(len(supported),160)
        for row in supported:
            self.assertTrue(row['ops'])
            self.assertTrue(all(op['operator']=='Add' and not op['conditions'] for op in row['ops']))
            _source(row['skill_id'],row)
        self.assertIn('No Add expression',data['skills']['900009']['unsupported'][0])
    def test_real_active_is_learned_but_has_no_passive_stat_source(self):
        core=state();core['identities'][0]['talents']=[{'talent_id':3,'talent_level':1}]
        result=compose_sources(core)
        self.assertEqual(result['sources'],[]);self.assertEqual(result['unresolved'],[])
        self.assertEqual(result['active_skill_entries'],[{'group_id':900009,'level':1,'skill_id':900009,'type':0}])
        self.assertEqual(result['active_pending'][0]['status'],'learned_original_active_requires_activity_handler')
        operations=result['active_pending'][0]['functions']['Logic']['frames'][0]['operations']
        self.assertEqual([o['operation_name'] for o in operations],['DoHeal','AddBuff'])
        core['identities'][0]['talents']=[{'talent_id':15,'talent_level':1}]
        with self.assertRaises(IdentityEffectError):compose_sources(core) # 2411701 has no audited effect body.
    def test_real_raw_metadata_sha_and_pointer_vectors_remain_explicit(self):
        from identity_effects import metadata_rows,resources
        rows=metadata_rows([927101,900009])
        self.assertEqual((rows[0]['id'],rows[0]['group_at8'],rows[0]['byte_at28']),(927101,927101,1))
        self.assertEqual(len(rows[0]['words']),105)
        self.assertEqual((rows[1]['behaviorID'],rows[1]['cdLength'],rows[1]['costMP']),(900008,180000,0))
        self.assertEqual(rows[0]['source_sha256'],resources()['source']['sha256'])
        self.assertEqual(rows[1]['gcdGroups']['count'],1)
        self.assertNotIn('values',rows[1]['gcdGroups']) # Unknown payload is never an invented empty GCD.
        rows[0]['words'][0]=0
        self.assertEqual(metadata_rows([927101])[0]['words'][0],927101)
    def test_all109_original_decorator_prefixes_exist(self):
        import json
        from identity_effects import deco_ids
        path=Path(__file__).resolve().parent/'deco_resources.json';data=json.loads(path.read_text(encoding='utf8'))
        self.assertEqual(len(data['definitions']),109);self.assertEqual(data['missing'],[])
        catalog=IdentityCatalog()
        key=next(key for key,row in catalog.talents.items() if row.get('m_bIsValid')=='1' and any(e['type']=='ITE_ADD_SPELL_DECO' for e in catalog.effects(row)))
        core=state();core['identities'][0].update(identity_id=key[0],talents=[{'talent_id':key[1],'talent_level':key[2]}])
        ids=deco_ids(core)
        self.assertTrue(ids)
        self.assertTrue(all(data['definitions'][str(d)]['id']==d for d in ids))
    def test_original_identity_literal_is_retained_not_derived(self):
        refs=core_effects(state(),IdentityCatalog())
        self.assertEqual(refs['skill_literals'],[927101])
        self.assertEqual(refs['effects'][0]['origin'],{'identity_id':8,'talent_id':58,'talent_level':1})
    def test_passive_primary_source_changes_real_primary_and_derived_hp_once(self):
        result=compose_sources(state(),effect_catalog=source(skill()))
        self.assertEqual(result['sources'][0]['primary'],['0','8','0','0','0','0'])
        self.assertEqual(result['skill_entries'][0],{'group_id':9271,'level':1,'skill_id':927101,'type':0})
        from native_growth_profile import apply_sources
        base={'id':1,'primary':[10]*6,'primary_cache':[10]*6+[0,0],'fight':[1000,1000]+[0]*167,'powers':[1000,1000]+[0]*13}
        after=apply_sources(base,result['sources'])
        self.assertEqual(after['primary'][1],18)
        self.assertGreater(after['fight'][0],base['fight'][0])
        self.assertEqual(base['primary'][1],10)
        self.assertEqual(after['powers'][0],after['fight'][0])
    def test_actual_modifier_and_score_eligibility_are_separate(self):
        result=compose_sources(state(),effect_catalog=source(skill(ops=[modifier(affects=False)])))
        self.assertEqual(result['sources'][0]['primary'][1],'8')
        self.assertEqual(result['rating_sources'][0]['primary'][1],'0')
    def test_conditions_trigger_relative_and_group_only_fail_closed(self):
        for field,value in [('conditions',[{'condition':'trigger'}]),('unsupported',['AddBuff chain not audited'])]:
            row=skill();row[field]=value
            with self.assertRaises(IdentityEffectError):compose_sources(state(),effect_catalog=source(row))
        row=skill();row['ops'][0]['operator']='Mul'
        with self.assertRaises(IdentityEffectError):compose_sources(state(),effect_catalog=source(row))
        with self.assertRaises(IdentityEffectError):compose_sources(state(),effect_catalog={'skills':{},'literal_to_rows':{'927101':[92710101]}})
    def test_inspection_returns_gap_and_no_fake_skill_entry(self):
        row=skill();row['unsupported']=['No Add expression']
        result=compose_sources(state(),effect_catalog=source(row),strict=False)
        self.assertTrue(result['unresolved']);self.assertEqual(result['sources'],[]);self.assertEqual(result['skill_entries'],[])
    def test_highest_group_rank_is_composed_once(self):
        class FakeCatalog:
            def talent(self,i,t,l):return {'literal':927100+t}
            def effects(self,row):return [{'type':'ITE_LEARN_SKILL','param1':row['literal'],'param2':0}]
        core=state();core['identities'][0]['talents']=[{'talent_id':1,'talent_level':1},{'talent_id':2,'talent_level':1}]
        data={'skills':{'927101':skill(),'927102':skill(927102,2,[modifier('16')])}}
        result=compose_sources(core,catalog=FakeCatalog(),effect_catalog=data)
        self.assertEqual(result['skills'],[927102]);self.assertEqual(len(result['sources']),1)
        self.assertEqual(result['sources'][0]['primary'][1],'16')

if __name__=='__main__':unittest.main()
