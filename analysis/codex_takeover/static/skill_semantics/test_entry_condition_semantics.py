"""Real retained Buff condition cells and pure layer/source ledger fixtures."""
from pathlib import Path
import copy
import hashlib
import json
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
import native_entry_conditions as adapter

SOURCE = 101
TARGET = 202
NOW = 10.


def arguments(*, actor='EventSource', kind='ID', value=20003032, stack=3, source='All', suffix=('>=','0','True')):
    return [actor, kind, str(value), 'Stack', str(stack), 'Source', source, *suffix]


def record(bid=20003032, *, layers=3, source=SOURCE, until=20., **metadata):
    return dict(id=bid, layers=layers, source=source, until=until, **metadata)


def state(row, *, actor=SOURCE):
    return dict(buffs={str(actor): {str(row['id']): row}})


def evaluate(values, ledger, **kwargs):
    return adapter.evaluate(values, ledger, dict(target=TARGET), event_source=SOURCE, now=NOW, **kwargs)


def real_cells():
    output = []
    for i in range(1,7):
        path = CORE/'static/combat'/f'65b19ffb1e734b85860f414ad20e25c2_entry_conditions_batch{i}.json'
        rows = json.loads(path.read_text('utf8'))['conditions']['rows']
        for row in rows:
            for name,function in row['functions'].items():
                for frame in function['frames']:
                    output.extend((str(path.relative_to(CORE)), row['id'], name, copy.deepcopy(c))
                                  for c in frame['conditions'] if c['operation_name']=='IsHaveBuff')
    from native_knack_semantics import resources
    data = resources()
    for did,tail in data['tails'].items():
        for name,function in tail['functions'].items():
            for frame in function['frames']:
                output.extend(('original_knack_tail', int(did), name, copy.deepcopy(c))
                              for c in frame['conditions'] if c['operation_name']=='IsHaveBuff')
    return output


class BuffConditionSemantics(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.cells = real_cells()

    def test_all_retained_cross_career_cells_on_empty_ledger_are_false_without_grants(self):
        self.assertEqual(len(self.cells), 291)
        for path,sid,name,cell in self.cells:
            with self.subTest(source=path, skill=sid, callback=name):
                result = evaluate(cell, dict(buffs={}))
                self.assertIs(result['value'], False)
                self.assertIs(result['membership_value'], False)

    def test_real_yihua_two_to_eleven_stack_cells_do_not_pass_on_one_layer(self):
        found = []
        for path,sid,name,cell in self.cells:
            values = [a['value'] for a in cell['arguments']]
            if len(values)==10 and values[2]=='20003032' and values[4] in tuple(map(str,range(2,12))):
                found.append(int(values[4])); before = copy.deepcopy(cell)
                result = evaluate(cell, state(record(layers=1)))
                self.assertIs(result['value'], False)
                self.assertEqual(cell, before)
                equal = evaluate(cell, state(record(layers=int(values[4]))))
                self.assertIs(equal['membership_value'], True)
                self.assertIsNone(equal['value'])
        self.assertEqual(set(found), set(range(2,12)))

    def test_known_source_selectors_distinguish_examined_actor_and_event_source(self):
        row = record(source=SOURCE)
        for source,expected in [('All',True),('Self',False),('Other',True),('EventSource',True)]:
            with self.subTest(source=source):
                result = evaluate(arguments(actor='EventTarget',source=source), state(row,actor=TARGET),
                                  remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)
                self.assertIs(result['value'], expected)
        row['source'] = TARGET
        self.assertIs(evaluate(arguments(actor='EventTarget',source='Self'),state(row,actor=TARGET),
                               remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'],True)
        self.assertIs(evaluate(arguments(actor='EventTarget',source='EventSource'),state(row,actor=TARGET))['value'],False)

    def test_real_event_source_filter_cells_require_producer_rid(self):
        found = 0
        for path,sid,name,cell in self.cells:
            values=[a['value']for a in cell['arguments']]
            if len(values)!=10 or values[6]!='EventSource': continue
            found+=1; kind=values[1]; literal=int(values[2]); examined=SOURCE if values[0]=='EventSource'else TARGET
            row=record(bid=literal,source=TARGET,layers=max(1,int(values[4])),group=literal,
                       categories=[literal,0,0,0],effective_categories=[literal],definition_captured=True,extra_categories_captured=True)
            if kind not in ('ID','Group',*adapter.CATEGORY_SELECTORS):continue
            self.assertIs(evaluate(cell,state(row,actor=examined))['value'],False)
        self.assertGreater(found,0)

    def test_missing_source_is_neither_implicitly_self_nor_other(self):
        row=record();del row['source']
        for source in ('Self','Other','EventSource'):
            result=evaluate(arguments(source=source),state(row),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)
            self.assertIsNone(result['value']);self.assertIsNone(result['membership_value'])
            self.assertIn('buff_source_rid_missing',[d['kind']for d in result['diagnostics']])
        self.assertIs(evaluate(arguments(source='All'),state(row),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'],True)

    def test_missing_layers_never_passes_a_three_layer_requirement(self):
        row=record();del row['layers']
        result=evaluate(arguments(),state(row),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)
        self.assertIsNone(result['value']);self.assertIsNone(result['membership_value'])
        self.assertIn('buff_layer_count_missing',[d['kind']for d in result['diagnostics']])

    def test_layers_are_per_record_not_summed_across_group_or_sources(self):
        rows=[record(70001,layers=1,source=SOURCE,group=77,definition_captured=True),
              record(70002,layers=1,source=TARGET,group=77,definition_captured=True)]
        result=evaluate(arguments(kind='Group',value=77,stack=2),dict(buffs={str(SOURCE):rows}))
        self.assertIs(result['value'],False)

    def test_category_one_to_four_all_use_original_fixed_and_extra_membership(self):
        row=record(categories=[1,13,15,0],effective_categories=[1,13,15,0,23],definition_captured=True,extra_categories_captured=True)
        for kind in adapter.CATEGORY_SELECTORS:
            for category in (13,23):
                with self.subTest(kind=kind,category=category):
                    result=evaluate(arguments(kind=kind,value=category),state(row),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)
                    self.assertIs(result['value'],True)
                    self.assertFalse(result['native_complete'])

    def test_unproved_group_category_and_extra_values_do_not_match(self):
        row=record(group=77,categories=[23],effective_categories=[23])
        for kind,value in [('Group',77),('Category',23)]:
            self.assertIsNone(evaluate(arguments(kind=kind,value=value),state(row),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'])
        row.update(definition_captured=True,categories=[1,0,0,0],effective_categories=[1,0,0,0,23],extra_categories_captured=False)
        self.assertIsNone(evaluate(arguments(kind='Category',value=23),state(row),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'])
        row['extra_categories_captured']=True
        self.assertIs(evaluate(arguments(kind='Category',value=24),state(row))['value'],False)

    def test_expired_rows_and_distinct_numeric_ids_do_not_fake_membership(self):
        self.assertIs(evaluate(arguments(),state(record(until=NOW)))['value'],False)
        self.assertIs(evaluate(arguments(),state(record(bid=20003033)))['value'],False)
        self.assertIs(evaluate(arguments(kind='Group',value=77),state(record(group=78,definition_captured=True)))['value'],False)

    def test_unknown_tail_is_not_silently_true_and_offline_window_is_explicit(self):
        normal=evaluate(arguments(),state(record()))
        self.assertIs(normal['membership_value'],True);self.assertIsNone(normal['value'])
        self.assertIn('native_record_a0_numeric_comparison_unresolved',[d['kind']for d in normal['diagnostics']])
        offline=evaluate(arguments(),state(record()),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)
        self.assertIs(offline['value'],True);self.assertFalse(offline['native_complete'])
        self.assertIn('offline_owned_remaining_window_substitution',[d['kind']for d in offline['diagnostics']])
        self.assertIsNone(evaluate(arguments(suffix=('>=','1','True')),state(record()),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'])
        self.assertIsNone(evaluate(arguments(suffix=('>=','0','False')),state(record()),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'])

    def test_explicit_saved_numeric_comparison_value_is_never_inferred_from_until(self):
        token=str(SOURCE)+':20003032'
        result=evaluate(arguments(),state(record()),remaining_ms_policy='explicit-saved-comparison-value',comparison_values={token:-1})
        self.assertIs(result['value'],False)
        absent=evaluate(arguments(),state(record()),remaining_ms_policy='explicit-saved-comparison-value',comparison_values={})
        self.assertIsNone(absent['value'])

    def test_known_single_layer_legacy_migration_requires_exact_producer_proof(self):
        old=record();del old['source'];del old['layers'];before=copy.deepcopy(old)
        with self.assertRaisesRegex(ValueError,'producer proof'):
            adapter.qualify_legacy_entry_owned_row(old,SOURCE)
        new=adapter.qualify_legacy_entry_owned_row(old,SOURCE,original_producer_verified=True)
        self.assertEqual(old,before);self.assertEqual((new['source'],new['layers']),(SOURCE,1))
        self.assertIs(evaluate(arguments(stack=3),state(new),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'],False)
        self.assertIs(evaluate(arguments(stack=1,source='Self'),state(new),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'],True)

    def test_rows_and_context_are_never_mutated(self):
        ledger=state(record());context=dict(target=TARGET);before=copy.deepcopy((ledger,context))
        adapter.evaluate(arguments(),ledger,context,event_source=SOURCE,now=NOW,remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)
        self.assertEqual((ledger,context),before)

    def test_typed_invalid_counts_sources_and_targets_do_not_turn_true(self):
        row=record(layers=True,source=True)
        self.assertIsNone(evaluate(arguments(source='Other'),state(row),remaining_ms_policy=adapter.OFFLINE_WINDOW_POLICY)['value'])
        context={};result=adapter.evaluate(arguments(actor='EventTarget'),state(record()),context,event_source=SOURCE,now=NOW)
        self.assertIsNone(result['value'])

    def test_saved_native_proof_guards_and_enum_anchors_are_retained(self):
        proof=json.loads((CORE/'static/skill_semantics/native_buff_predicate_proof.json').read_text('utf8'))
        self.assertTrue(proof['read_only']);self.assertFalse(proof['live_process_operations'])
        for row in proof['guards']:
            self.assertEqual(hashlib.sha256(bytes.fromhex(row['bytes'])).hexdigest(),row['sha256'])
        names={r['token']for r in proof['token_initializers']}
        self.assertTrue({'ID','Group','Category','Category1','Category2','Category3','Category4','Stack','Source','Self','Other','All','EventSource','>='}<=names)
        self.assertEqual(proof['multiplier']['value'],1000.)


if __name__=='__main__':unittest.main()
