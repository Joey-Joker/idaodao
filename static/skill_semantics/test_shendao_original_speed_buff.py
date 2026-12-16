import ast
from pathlib import Path
import unittest
from static.skill_semantics import audit_shendao_original_speed_buff as audit


class OriginalShendaoSpeedBuffTests(unittest.TestCase):
    def test_original_fixed_callbacks_condition_identity_and_level_metadata(self):
        self.assertTrue(audit.verify())

    def test_exact_four_frames_keep_original_values_and_do_not_invent_multiplier(self):
        frames = audit.compact_buff()['functions']['SkillOutFunc']
        ids = [[int(c['args'][1]) for c in f['conditions'] if c['operation'] == 'IsEventSkillAttrib'] for f in frames]
        self.assertEqual(ids, [[19107107,19107108],[19107207,19107208],
                              [19170203,19170204],[19170303,19170304]])
        self.assertEqual([[o['args'][2] for o in f['operations']] for f in frames],
                         [['300','300','300'],['200','200','200'],['450','400','400'],['550','200','200']])
        for f in frames:
            self.assertEqual([o['args'][4] for o in f['operations']], ['21','22','23'])
            self.assertTrue(all(o['operation']=='ModifyEventSkill' and o['args'][:2]==['GCDLength','Replace'] for o in f['operations']))
        self.assertNotIn(19107301,{sid for pair in ids for sid in pair})

    def test_trigger_ID_suffixes_are_proved_rank_rows_not_animation_segments(self):
        r = audit.evidence()
        expected = {19107107:7,19107108:8,19107207:7,19107208:8,
                    19170203:3,19170204:4,19170303:3,19170304:4}
        for row in r['original_condition_rank_rows']:
            self.assertEqual(row['level_word10'], expected[row['id']])
            self.assertEqual(row['level_byte'], expected[row['id']])
            self.assertEqual(row['group_at8'], row['level_group_word2'])
        self.assertEqual(len(r['original_condition_rank_rows']),8)

    def test_character130_has_rank1_profile_entry_and_original187_codec(self):
        p = audit.ordinary_profile()
        self.assertEqual(p['character_level'],130)
        self.assertFalse(p['explicit_skill_entries'])
        self.assertTrue(all(x['level']==1 for x in p['learned']))
        self.assertIn(dict(group_id=19170201,level=1,skill_id=19170201,type=0),p['learned'])
        for row in p['rows']:
            self.assertEqual(row['profile']['level_word10'],1)
            if row['entry'] is not None:self.assertEqual(row['entry']['level_word10'],1)
        self.assertEqual(audit.evidence()['current_ID_condition_intersection'],[])

    def test_production_187_rank_formula_is_still_exact_level_one(self):
        # Inspect actual constructor/update_profile AST; no Skills/SkillbarStore instance.
        tree=ast.parse((audit.CORE/'native_gameplay.py').read_text(encoding='utf8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef)and n.name=='Skills')
        for method in ('__init__','update_profile'):
            fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef)and n.name==method)
            calls=[n for n in ast.walk(fn)if isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id=='SkillEntry'and len(n.args)==3]
            self.assertTrue(any(isinstance(c.args[1],ast.Constant)and c.args[1].value==1 for c in calls))

    def test_native_GCD_to_animation_consumer_is_unproved_and_no_source_changes(self):
        r = audit.evidence()
        self.assertFalse(r['original_consumer']['GCDLength_in_this_callback'])
        self.assertEqual(set(r['original_consumer']['supported_field_keys']),{'RangeMax','RangeMin','ReadingTime'})
        self.assertFalse(r['implementation']['shared_changed'])
        self.assertFalse(r['implementation']['native_writer'])
        self.assertFalse(r['implementation']['character_or_skill_rank_changed'])
        self.assertFalse(r['implementation']['server_LOCAL_point7_changed'])
        self.assertFalse(r['implementation']['real_Store_access'])


if __name__=='__main__':
    unittest.main(verbosity=2)
