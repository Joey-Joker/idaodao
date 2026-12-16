import copy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE), str(ROOT / 'static/mall/fashion_resources')]

import extract_partner_ai_skills as extractor
import partner_effect_source_recovery_20261126 as codec
from parse_skill_logical_source import Reader, schema, CLONES

RESOURCE = HERE / 'partner_ai_skill_resources_20261124.json'
BACKUP = ROOT / 'backups/sister_partner_self_reference_20261126' / RESOURCE.name
ORIGINAL = HERE / 'partner_selected_decorator_categories_20261126'
PAIRS = ((20211309, 20211310), (20212609, 20212610))


class PartnerSkillSelfReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resource = json.loads(RESOURCE.read_text(encoding='utf8'))
        cls.lookup = json.loads((HERE / 'companion_skill_lookup_20261123.json').read_text(encoding='utf8'))
        cls.evidence = json.loads((ORIGINAL / 'evidence.json').read_text(encoding='utf8'))
        cls.packed = (ORIGINAL / 'selected_skill_rows.bin').read_bytes()
        cls.field_schema = schema()
        cls.encoder_schema = [dict(field, underlying_constructor='enum_clone_4bytes')
            if field['field'] in CLONES or field.get('underlying_constructor', field['constructor']) == '0x70c610'
            else field for field in cls.field_schema]

    def test_original_unconditional_self_targets_are_dependencies(self):
        for source, target in PAIRS:
            with self.subTest(source=source, target=target):
                fields = self.resource['skills'][str(source)]['fields']
                original = self.lookup['skills'][str(source)]['fields']
                self.assertEqual(fields, original)
                operation = fields['LogicFunc']['frames'][0]['operations'][0]
                self.assertEqual(fields['LogicFunc']['frames'][0]['conditions'], [])
                self.assertEqual(operation['arguments'], [
                    dict(flag=1, value='EventSource'), dict(flag=1, value='EventSource'),
                    dict(flag=0, value=str(target)), dict(flag=0, value='2000'), dict(flag=0, value='0')])
                self.assertEqual(extractor.literal_cast_skills(fields['LogicFunc']), [target])
                self.assertIn(target, extractor.references(fields))

    def test_original_self_target_rows_are_available_without_invented_fields(self):
        for _, target in PAIRS:
            with self.subTest(target=target):
                key = str(target)
                self.assertTrue(key in self.resource['skills'], f'missing original self-target dependency {target}')
                row = self.resource['skills'][key]
                original = self.evidence['skills'][key]
                at = original['selected_rows_artifact_offset']
                body = self.packed[at:at + original['bytes']]
                reader = Reader(body)
                decoded = reader.record(self.field_schema)
                self.assertEqual(reader.offset, len(body))
                self.assertEqual(row['fields'], self.lookup['skills'][key]['fields'])
                self.assertEqual(row['fields'], decoded['fields'])
                self.assertEqual(len(row['fields']), 114)
                self.assertEqual(row['source_table'], original['source_table'])
                self.assertEqual(row['record_ordinal_zero_based'], original['record_ordinal_zero_based'])
                self.assertEqual(row['offset'], original['original_member_offset'])
                self.assertEqual(row['length'], original['bytes'])
                self.assertEqual(row['sha256'], sha256(body).hexdigest())
                self.assertEqual(row['field_byte_spans'], {name: [a + row['offset'], b + row['offset']]
                    for name, (a, b) in decoded['spans'].items()})
                self.assertEqual(codec.encode_row(self.encoder_schema, row['fields']), body)

    def test_original_enemy_target_dependencies_remain_available(self):
        for source, target in ((22211308, 20211309), (22212608, 20212609)):
            with self.subTest(source=source):
                fields = self.resource['skills'][str(source)]['fields']
                self.assertEqual(extractor.literal_cast_skills(fields['LogicFunc']), [target])
                self.assertIn(target, extractor.references(fields))

    def test_conditional_nonliteral_and_other_target_boundaries_are_retained(self):
        original = self.resource['skills']['20211309']['fields']['LogicFunc']
        cases = []
        for target in ('EventSource', 'EventTarget'):
            conditional = copy.deepcopy(original)
            conditional['frames'][0]['conditions'] = [dict(operation_name='OriginalCondition')]
            conditional['frames'][0]['operations'][0]['arguments'][1]['value'] = target
            cases.append((f'conditional_{target}', conditional))
            for flag, value in ((1, '20211310'), (1, 'EventSkill'), (0, 'EventSkill'), (0, '20211310 + 1')):
                dynamic = copy.deepcopy(original)
                args = dynamic['frames'][0]['operations'][0]['arguments']
                args[1]['value'] = target
                args[2] = dict(flag=flag, value=value)
                cases.append((f'nonliteral_{target}_{flag}_{value}', dynamic))
        for index, argument in ((0, dict(flag=1, value='EventTarget')),
                                (0, dict(flag=0, value='EventSource')),
                                (1, dict(flag=1, value='EventCaster')),
                                (1, dict(flag=0, value='EventSource'))):
            other = copy.deepcopy(original)
            other['frames'][0]['operations'][0]['arguments'][index] = argument
            cases.append((f'other_argument_{index}_{argument}', other))
        short = copy.deepcopy(original)
        short['frames'][0]['operations'][0]['arguments'] = short['frames'][0]['operations'][0]['arguments'][:2]
        cases.append(('short_arguments', short))
        other_operation = copy.deepcopy(original)
        other_operation['frames'][0]['operations'][0]['operation_name'] = 'AddBuff'
        cases.extend([('other_operation', other_operation), ('no_function', None)])
        for name, function in cases:
            with self.subTest(boundary=name):
                self.assertEqual(extractor.literal_cast_skills(function), [])

    def test_original_340_rows_root_lists_and_metadata_are_preserved(self):
        raw = BACKUP.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), '2683fa0c3d258daf51b750f21ab33438de565e5bdf6ff16a98e11b97375c6a26')
        before = json.loads(raw)
        self.assertEqual(len(before['skills']), 340)
        self.assertEqual({k: v for k, v in self.resource.items() if k != 'skills'},
                         {k: v for k, v in before.items() if k != 'skills'})
        for key, original in before['skills'].items():
            with self.subTest(original_skill=key):
                self.assertEqual(self.resource['skills'][key], original)
        self.assertEqual(set(self.resource['skills']) - set(before['skills']),
                         set(self.resource['skills']) & {'20211310', '20212610'})

    def test_every_retained_row_matches_saved_original_bytes_and_has_closed_references(self):
        self.assertEqual(sha256(self.packed).hexdigest(),
                         '3dc4ba9e05b7d285c7ba0cfa76b46edba690c5851fcee2e4346c54b734ee87b9')
        for key, row in self.resource['skills'].items():
            with self.subTest(skill=key):
                original = self.evidence['skills'][key]
                at = original['selected_rows_artifact_offset']
                body = self.packed[at:at + original['bytes']]
                self.assertEqual(sha256(body).hexdigest(), original['sha256'])
                self.assertEqual(row['sha256'], original['sha256'])
                reader = Reader(body)
                decoded = reader.record(self.field_schema)
                self.assertEqual(reader.offset, len(body))
                self.assertEqual(row['fields'], decoded['fields'])
                self.assertEqual(codec.encode_row(self.encoder_schema, row['fields']), body)
                absolute_spans = {name: [a + row['offset'], b + row['offset']]
                    for name, (a, b) in decoded['spans'].items()}
                self.assertEqual(row['offset'], original['original_member_offset'])
                self.assertEqual(row['length'], original['bytes'])
                for name, span in row['field_byte_spans'].items():
                    self.assertEqual(span, absolute_spans[name])
                for dependency in extractor.references(row['fields']):
                    self.assertIn(str(dependency), self.resource['skills'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
