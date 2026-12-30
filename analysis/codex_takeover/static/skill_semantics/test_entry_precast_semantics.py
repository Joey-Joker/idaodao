"""Ordinary PreCast proposal tests using retained rows and isolated fixtures."""
from pathlib import Path
import copy
import hashlib
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from native_knack_semantics import overlay
import native_entry_precast as adapter

ACTOR = 0x10001
SCOPE = ('ordinary-precast-tests',)


def cell(name, *values):
    return dict(operation_name=name, arguments=[dict(value=str(v), flag=0) for v in values])


def frame(conditions=(), operations=(), index=0):
    return dict(index=index, conditions=list(conditions), operations=list(operations))


def has_buff(bid):
    return cell('IsHaveBuff', 'EventSource', 'ID', bid, 'Stack', 1, 'Source', 'All', '>=', 0, 'True')


class OrdinaryPreCastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = load_profiles(200)
        cls.basic_path = CORE / 'native_basic_attack_precast.py'
        cls.basic_sha = hashlib.sha256(cls.basic_path.read_bytes()).hexdigest()

    def controller(self, career):
        e = EntrySkills(ACTOR, copy.deepcopy(self.profiles[career]), clock=lambda: 10.)
        e.scope = SCOPE; e.state = e.fresh_state(SCOPE)
        return e

    def context(self):
        return dict(scope=SCOPE, powers={i: (100, 100) for i in range(11)},
                    target=None, battle=True, distance=0)

    def buff(self, e, bid, *, category=0, group=None):
        e.state['buffs'].setdefault(str(ACTOR), {})[str(bid)] = dict(
            id=bid, group=bid if group is None else group, category=category,
            categories=[category], until=50., native=False, definition_captured=True,
            source=ACTOR,layers=1,categories_complete=True)

    def test_missing_layer_metadata_does_not_grant_precast_branch(self):
        e,root,row,provider=self.synthetic_root([frame([has_buff(70001)],
            [cell('ChangeSkillBehavior',131031,'ST_TYPE_2')])])
        self.buff(e,70001);del e.state['buffs'][str(ACTOR)]['70001']['layers']
        with provider:proposed=adapter.prepare(e,root,row,e.state,self.context())
        self.assertEqual(proposed['stage'],{})
        self.assertFalse(proposed['complete'])
        self.assertTrue(proposed['diagnostics'])

    def synthetic_root(self, frames):
        # Semantics fixture is explicitly a copied trusted resource provider;
        # it never changes files or grants an actual client cast permission.
        e = self.controller(3); root = 13103001
        row = e.row(root)
        row['functions']['PreCastFunc'] = dict(null=False, frames=frames)
        return e, root, row, patch.object(e, 'row', return_value=copy.deepcopy(row))

    def test_real_tianxiang_escape_child_clears_original_categories_in_proposal(self):
        e = self.controller(7); root = 12111001
        self.buff(e, 70001, category=1); self.buff(e, 70002, category=4); self.buff(e, 70003, category=23)
        row = overlay(e.profile, e.stage_row(root, 12111101))
        before = copy.deepcopy(e.state); context = self.context(); old_context = copy.deepcopy(context); serial = e.serial
        proposed = adapter.prepare(e, root, row, e.state, context)
        buffs = proposed['state']['buffs'][str(ACTOR)]
        self.assertNotIn('70001', buffs); self.assertNotIn('70002', buffs); self.assertIn('70003', buffs)
        self.assertEqual(e.state, before); self.assertEqual(context, old_context); self.assertEqual(e.serial, serial)
        self.assertEqual(proposed['costs'], {}); self.assertEqual(proposed['stage'], {})

    def test_real_changsheng_channel_child_uses_current_buff_for_behavior(self):
        e = self.controller(12); root = 11150401
        row = overlay(e.profile, e.stage_row(root, 11150402))
        before = copy.deepcopy(e.state)
        normal = adapter.prepare(e, root, row, e.state, self.context())
        self.assertEqual(normal['stage'], {})
        self.buff(e, 260002); before = copy.deepcopy(e.state)
        proposed = adapter.prepare(e, root, row, e.state, self.context())
        self.assertEqual(proposed['stage'], dict(override=11150501, strike_type=0))
        self.assertEqual(proposed['costs'], {}); self.assertEqual(e.state, before)

    def test_real_child_modify_event_fields_are_diagnostics_not_silently_executed(self):
        e = self.controller(12); root = 11150401; self.buff(e, 260002)
        row = overlay(e.profile, e.stage_row(root, 11150403))
        proposed = adapter.prepare(e, root, row, e.state, self.context())
        self.assertEqual(proposed['stage'], dict(override=11150502, strike_type=0))
        self.assertFalse(proposed['complete'])
        self.assertEqual([r['operation'] for r in proposed['diagnostics']], ['ModifyEventSkill', 'ModifyEventSkill'])
        self.assertTrue(all(r['executed'] is False for r in proposed['diagnostics']))
        self.assertEqual(proposed['costs'], {})

    def test_real_selected_knack_overlay_adds_buff_without_controller_serial_or_state_pollution(self):
        e = self.controller(3); root = 13103001
        e.profile['_knack_deco_groups'] = [13103030]; e.profile['deco_ids'] = [13103030]
        row = overlay(e.profile, e.row(root))
        self.assertTrue(any(f.get('_knack_source') for f in row['functions']['PreCastFunc']['frames']))
        context = self.context(); context['powers'][9] = (50, 100)
        before = copy.deepcopy(e.state); old_row = copy.deepcopy(row); serial = e.serial
        proposed = adapter.prepare(e, root, row, e.state, context)
        self.assertEqual(proposed['state']['buffs'][str(ACTOR)]['130009']['until'], 12.)
        self.assertEqual(proposed['serial_after'], serial + 1)
        self.assertEqual(e.serial, serial); self.assertEqual(e.state, before); self.assertEqual(row, old_row)
        self.assertTrue(any(op['arguments'][2] == '130009' for op in proposed['active_operations'] if op['operation'] == 'AddBuff'))

    def test_same_prestate_selects_only_original_complementary_behavior(self):
        frames = [
            frame([has_buff(70001)], [cell('ClearBuff', 1, 'All', 'EventSource', 'ID', 70001),
                                     cell('ChangeSkillBehavior', 131031, 'ST_TYPE_2')]),
            frame([has_buff(70001), cell('Not')], [cell('ChangeSkillBehavior', 131032, 'ST_TYPE_3')], index=1),
        ]
        e, root, row, source = self.synthetic_root(frames); self.buff(e, 70001)
        before = copy.deepcopy(e.state)
        with source: proposed = adapter.prepare(e, root, row, e.state, self.context())
        self.assertEqual(proposed['stage'], dict(override=131031, strike_type=2))
        self.assertNotIn('70001', proposed['state']['buffs'][str(ACTOR)])
        self.assertEqual(e.state, before)

    def test_same_behavior_different_strikes_is_rejected_before_any_effect(self):
        e, root, row, source = self.synthetic_root([frame(operations=[
            cell('cost', 'EventSource', 'Add', 'Mana', 10),
            cell('ChangeSkillBehavior', 131031, 'ST_TYPE_1'), cell('ChangeSkillBehavior', 131031, 'ST_TYPE_2')])])
        context = self.context(); before = copy.deepcopy(e.state)
        with source, self.assertRaisesRegex(ValueError, 'mutually active'):
            adapter.prepare(e, root, row, e.state, context)
        self.assertEqual(context['powers'][1], (100, 100)); self.assertEqual(e.state, before)

    def test_full_original_strike_enum_pair_is_preserved(self):
        for name, strike in adapter.STRIKE.items():
            with self.subTest(name=name):
                e, root, row, source = self.synthetic_root([frame(operations=[cell('ChangeSkillBehavior', 131031, name)])])
                with source: proposed = adapter.prepare(e, root, row, e.state, self.context())
                self.assertEqual(proposed['stage'], dict(override=131031, strike_type=strike))

    def test_cost_is_returned_once_and_duplicate_root_stage_preparation_rejected(self):
        e, root, row, source = self.synthetic_root([frame(operations=[cell('cost', 'EventSource', 'Add', 'Mana', 10)])])
        context = self.context(); before = copy.deepcopy(e.state)
        with source:
            proposed = adapter.prepare(e, root, row, e.state, context)
            self.assertEqual(proposed['costs'], {1: (90, 100)})
            self.assertEqual(proposed['context']['powers'][1], (90, 100))
            with self.assertRaisesRegex(ValueError, 'already prepared'):
                adapter.prepare(e, root, row, proposed['state'], proposed['context'], prepared_keys=proposed['prepared_keys'])
        self.assertEqual(context['powers'][1], (100, 100)); self.assertEqual(e.state, before)

    def test_later_invalid_or_insufficient_cost_never_leaks_earlier_buff_proposal(self):
        e, root, row, source = self.synthetic_root([frame(operations=[
            cell('AddBuff', 'EventSource', 'EventSource', 130009, 2000, 1, 0, 1, 'None'),
            cell('cost', 'EventSource', 'Add', 'Mana', 101)])])
        context = self.context(); before = copy.deepcopy(e.state); serial = e.serial
        with source, self.assertRaisesRegex(ValueError, 'insufficient_Mana'):
            adapter.prepare(e, root, row, e.state, context)
        self.assertEqual(context['powers'][1], (100, 100)); self.assertEqual(e.state, before); self.assertEqual(e.serial, serial)

    def test_unrecognized_condition_or_operation_is_explicitly_unexecuted(self):
        e, root, row, source = self.synthetic_root([
            frame([cell('UncapturedCondition')], [cell('cost', 'EventSource', 'Add', 'Mana', 10)]),
            frame(operations=[cell('ModifyEventSkill', 'TotalDamage', 'Mul', 5, 'None', 0)], index=1)])
        with source: proposed = adapter.prepare(e, root, row, e.state, self.context())
        self.assertFalse(proposed['complete']); self.assertEqual(proposed['costs'], {})
        self.assertEqual([d['kind'] for d in proposed['diagnostics']], ['unimplemented_original_condition', 'unsupported_original_operation'])

    def test_unselected_changed_callback_and_foreign_root_are_rejected(self):
        e = self.controller(12); row = e.stage_row(11150401, 11150402)
        row['functions']['PreCastFunc']['frames'][0]['operations'][0]['arguments'][0]['value'] = '123456'
        with self.assertRaisesRegex(ValueError, 'differs'):
            adapter.prepare(e, 11150401, row, e.state, self.context())
        with self.assertRaisesRegex(ValueError, 'authorized current root'):
            adapter.prepare(e, 17103001, row, e.state, self.context())

    def test_same_career_foreign_child_not_granted_by_stage_row_fast_path(self):
        e = self.controller(12)
        row = e.row(11151803)
        with self.assertRaisesRegex(ValueError, 'outside the captured root closure'):
            adapter.prepare(e, 11150401, row, e.state, self.context())

    def test_buff_serial_wrap_is_rejected_without_advancing_controller(self):
        e, root, row, source = self.synthetic_root([frame(operations=[
            cell('AddBuff', 'EventSource', 'EventSource', 130009, 2000, 1, 0, 1, 'None')])])
        before = copy.deepcopy(e.state); serial = e.serial
        with source, self.assertRaisesRegex(ValueError, 'serial exhausted'):
            adapter.prepare(e, root, row, e.state, self.context(), serial=0xffffffff)
        self.assertEqual(e.state, before); self.assertEqual(e.serial, serial)

    def test_basic_and_common_dedicated_paths_are_excluded_and_basic_source_unchanged(self):
        e = self.controller(0)
        with self.assertRaisesRegex(ValueError, 'Basic PreCast'):
            adapter.prepare(e, 18101001, e.stage_row(18101001, 18101101), e.state, self.context())
        e = self.controller(3); root = 13103001; e.common_entries = frozenset((root,))
        with self.assertRaisesRegex(ValueError, 'Common PreCast'):
            adapter.prepare(e, root, e.row(root), e.state, self.context())
        self.assertEqual(self.basic_sha, hashlib.sha256(self.basic_path.read_bytes()).hexdigest())


if __name__ == '__main__': unittest.main()
