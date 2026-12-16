import importlib.util,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('shenbing_effect_builder',ROOT/'shenbing/build_effects.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class EffectNormalizationTests(unittest.TestCase):
    def snapshot_rows(self):
        path=ROOT/'npc/runtime_20261030_211738/events.jsonl'
        for line in path.read_text(encoding='utf-8').splitlines():
            event=json.loads(line);event=event.get('payload',event)
            if event.get('kind')=='shenbing_effect_resources':return event['snapshot']['rows']
        self.fail('retained original source fixture missing')

    def test_actual_original_operands(self):
        rows={r['id']:module.normalize_row(r) for r in self.snapshot_rows()}
        self.assertEqual(rows[122501709]['unsupported'],[])
        op=rows[122501709]['ops'][0]
        self.assertEqual((op['function'],op['property'],op['operator'],op['exact_value']),
          ('ModifyPrimePropertyNotAffectZhanli','LiDao','MulRange','0.003'))
        self.assertEqual(op['primary_index'],0)
        self.assertFalse(op['affects_zhanli'])
        self.assertEqual([(o['property'],o['operator'],o['value'],o['primary_index']) for o in rows[77010101]['ops']],
          [('LiDao','Add',3.0,0),('DongCha','Add',2.0,4)])

    def test_conditions_never_treated_as_unconditional(self):
        row=self.snapshot_rows()[0]
        row['functions']['Add']['frames'][0]['conditions_count']=1
        row['functions']['Add']['frames'][0]['conditions']=[{'raw':'unknown condition'}]
        result=module.normalize_row(row)
        self.assertTrue(result['unsupported'])
        self.assertTrue(result['ops'][0]['conditions'])

    def test_unknown_function_and_expression_value_not_silently_applied(self):
        row=self.snapshot_rows()[0];node=row['functions']['Add']['frames'][0]['operations'][0]
        node['operation_name']='ExecuteUnknownEffect'
        node['operand_strings'][2]['value']='GetPlayerLevel()*3'
        result=module.normalize_row(row)
        self.assertTrue(result['unsupported'])
        self.assertIsNone(result['ops'][0]['value'])
        self.assertIn('unknown operation function',result['ops'][0]['unsupported'])

    def test_source_read_error_stays_explicit(self):
        result=module.normalize_row({'id':42,'error':'budget exhausted'})
        self.assertTrue(result['unsupported'])
        self.assertEqual(result['ops'],[])

    def test_fight_indices_keep_native_enum_and_wire_domains_distinct(self):
        for name,native,wire,row_id in [('CritRate',41,39,40),('CritMultiple',43,41,42),('ExtraDef',111,159,160)]:
            row=self.snapshot_rows()[0];node=row['functions']['Add']['frames'][0]['operations'][0]
            node['operation_name']='ModifyProperty'
            node['operand_strings'][0]['value']=name
            node['operand_strings'][1]['value']='Add'
            node['operand_strings'][2]['value']='0.01'
            result=module.normalize_row(row)
            self.assertEqual(result['unsupported'],[]);op=result['ops'][0]
            self.assertEqual(op['fight_index'],native)
            self.assertEqual(op['fight_index_domain'],'native_enum')
            self.assertEqual((op['native_enum_index'],op['wire_index'],op['definition_row_id']),(native,wire,row_id))

    def test_missing_wire_domain_cannot_fallback_to_native_enum(self):
        row=self.snapshot_rows()[0];node=row['functions']['Add']['frames'][0]['operations'][0]
        node['operation_name']='ModifyProperty';node['operand_strings'][0]['value']='CritRate'
        legacy={'CritRate':dict(index=41,enum_name='E_RES_ATTR_CRIT_RATE',precision='0.0001',format='E_RES_ATTR_FORMAT_PERCENT')}
        result=module.normalize_row(row,legacy)
        self.assertTrue(result['unsupported']);self.assertNotIn('wire_index',result['ops'][0])


if __name__=='__main__':unittest.main()
