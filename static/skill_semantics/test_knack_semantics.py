import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import native_knack_semantics as n


def source_row(did, copy_index=0):
    source = n.resources()['catalog']['definitions'][str(did)]['sources'][copy_index]
    raw = (ROOT / 'static/shenbing' / source['slice']).read_bytes()
    begin = source['slice_offset']
    return raw[begin:begin + source['row_length']], source


def selection(gid):
    data = n.resources()['catalog']
    gid = data['definitions'][str(gid)]['group_id']
    return dict(id=data['server_meta'][str(gid)]['career'],
                _knack_deco_groups=[gid], deco_ids=data['groups'][str(gid)])


def base_row(gid, *, cd=6000):
    data = n.resources()['catalog']
    target = data['definitions'][str(gid)]['level_group_ids'][0]
    return dict(id=int(target), group_at8=int(target), cdLength=cd,
                selection=dict(distanceMax=700),
                functions={name: dict(null=True, frames=[]) for name in n.FUNCTION_FIELDS.values()})


class KnackSemanticsTests(unittest.TestCase):
    def test_all_369_rows_two_exact_split_copies_decode(self):
        data = n.resources()
        self.assertEqual(len(data['tails']), 369)
        self.assertEqual(len(data['catalog']['groups']), 252)
        self.assertEqual(sum(len(d['sources']) for d in data['catalog']['definitions'].values()), 738)

    def test_original_wudu_precast_args_match_preexisting_binary_audit(self):
        for did, behavior, strike in ((19001200, '171120', 'ST_DEFAULT'),
                                     (19001301, '171051', 'ST_TYPE_1')):
            frame = n.resources()['tails'][str(did)]['functions']['PreCastFunc']['frames'][0]
            cell = frame['operations'][0]
            self.assertEqual(cell['operation_name'], 'ChangeSkillBehavior')
            self.assertEqual([a['value'] for a in cell['arguments']], [behavior, strike])

    def test_real_taibai_replace_cd_5000_not_prose_inference(self):
        row = base_row(16108100)
        out = n.overlay(selection(16108100), row)
        self.assertEqual(out['cdLength'], 5000)
        self.assertEqual(row['cdLength'], 6000)

    def test_real_shaolin_add_cd_negative_5000(self):
        row = base_row(11013013, cd=12000)
        out = n.overlay(selection(11013013), row)
        self.assertEqual(out['cdLength'], 7000)

    def test_zero_cd_clamps_negative_and_no_resource_writes(self):
        row = base_row(11013013, cd=2000)
        out = n.overlay(selection(11013013), row)
        self.assertEqual(out['cdLength'], 0)
        self.assertNotIn('powers', out)

    def test_overlay_idempotent(self):
        p = selection(11013013)
        first = n.overlay(p, base_row(11013013, cd=12000))
        self.assertEqual(n.overlay(p, first), first)

    def test_changing_selection_restores_base(self):
        p = selection(11013013)
        row = base_row(11013013, cd=12000)
        decorated = n.overlay(p, row)
        self.assertEqual(n.overlay(dict(p, _knack_deco_groups=[], deco_ids=[]), decorated), row)

    def test_append_callback_and_provenance(self):
        p = selection(19001200)
        row = base_row(19001200)
        old = dict(index=0, conditions=[], operations=[dict(operation_name='None', arguments=[])])
        row['functions']['PreCastFunc'] = dict(null=False, frames=[copy.deepcopy(old)])
        out = n.overlay(p, row)
        frames = out['functions']['PreCastFunc']['frames']
        self.assertEqual(frames[0], old)
        self.assertEqual(len(frames), 2)
        self.assertEqual(frames[1]['_knack_source']['row_id'], 19001200)
        self.assertEqual(len(row['functions']['PreCastFunc']['frames']), 1)

    def test_replace_null_callback_really_clears_original_gate(self):
        row = base_row(12102102)
        row['functions']['NeedsCostExtraFunc'] = dict(null=False, frames=[dict(index=0, conditions=[], operations=[])])
        out = n.overlay(selection(12102102), row)
        self.assertEqual(out['functions']['NeedsCostExtraFunc'], dict(null=True, frames=[]))
        self.assertEqual(out['cdLength'], 15000)

    def test_gcd_operands_preserved_but_not_falsely_claimed_applied(self):
        out = n.overlay(selection(11013014), base_row(11013014))
        self.assertEqual(out['effective_knack_gcd']['gcd_groups']['operands'], [5])
        pending = out['_knack_semantics']['unsupported']
        self.assertEqual({r['field'] for r in pending}, {65, 66, 67})

    def test_unknown_field_payload_explicit(self):
        out = n.overlay(selection(11001008), base_row(11001008))
        self.assertEqual(out['_knack_semantics']['unsupported'][0]['field'], 72)

    def test_callback_unknown_operator_diagnostic(self):
        out = n.overlay(selection(19001200), base_row(19001200))
        missing = n.unsupported_callbacks(out, conditions={'None'}, operations={'AddBuff'})
        self.assertEqual(missing[0]['cell']['operation_name'], 'ChangeSkillBehavior')
        self.assertFalse(n.unsupported_callbacks(out, conditions={'None'}, operations={'ChangeSkillBehavior'}))

    def test_wrong_career_and_incomplete_commit_rejected(self):
        p = selection(19001200)
        with self.assertRaises(ValueError):
            n.overlay(dict(p, id=1), base_row(19001200))
        with self.assertRaises(ValueError):
            n.overlay(dict(p, deco_ids=[]), base_row(19001200))

    def test_duplicate_and_unknown_group_rejected(self):
        p = selection(19001200)
        for groups in ([19001200, 19001200], [999999999]):
            with self.assertRaises(ValueError):
                n.overlay(dict(p, _knack_deco_groups=groups), base_row(19001200))

    def test_unrelated_target_unchanged(self):
        row = base_row(19001200)
        row['group_at8'] = 1
        self.assertEqual(n.overlay(selection(19001200), row), row)

    def test_truncated_malformed_and_trailing_data_rejected(self):
        raw, source = source_row(19001200)
        for bad in (raw[:-1], raw + b'\0', raw[:source['prefix_length']] + b'\0' + raw[source['prefix_length'] + 1:]):
            with self.assertRaises((ValueError, UnicodeError)):
                n.decode_tail(bad, source['prefix_length'])

    def test_split_footer_exact_name_and_bytes(self):
        raw, source = source_row(11316300, 1)
        n.decode_tail(raw, source['prefix_length'], split_resource=source['source_resource'])
        with self.assertRaises(ValueError):
            n.decode_tail(raw, source['prefix_length'], split_resource='another-table')

    def test_runtime_copy_of_composed_cd_applies_add_exactly_once(self):
        p = selection(11013013)
        original = base_row(11013013, cd=12000)
        original['words'] = [1, 2, 3]
        composed = n.overlay(p, original)
        runtime = copy.deepcopy(original)
        runtime['words'] = [101, 202, 303]
        runtime['cdLength'] = composed['cdLength']
        effective = n.runtime_row_overlay(p, runtime, composed)
        self.assertEqual(effective['cdLength'], 7000)
        self.assertEqual(effective['words'], [101, 202, 303])
        self.assertEqual(n.runtime_row_overlay(p, effective, composed), effective)
        self.assertEqual(original['cdLength'], 12000)

    def test_runtime_retains_full_original_callback_with_prefix_profile(self):
        p = selection(19001200)
        prefix = base_row(19001200)
        prefix.pop('functions')
        composed = n.overlay(p, prefix)
        raw = base_row(19001200)
        raw['functions']['LogicFunc'] = dict(null=False, frames=[dict(index=0,
            conditions=[], operations=[dict(operation_name='CastSkill', arguments=[dict(flag=0,value='17101101')])])])
        effective = n.runtime_row_overlay(p, raw, composed)
        self.assertEqual(effective['functions']['LogicFunc'], raw['functions']['LogicFunc'])
        self.assertEqual(effective['functions']['PreCastFunc']['frames'][0]['operations'][0]['operation_name'], 'ChangeSkillBehavior')

    def test_runtime_switch_away_restores_current_scalar_base(self):
        p = selection(11013013)
        original = base_row(11013013, cd=12000)
        current = n.overlay(p, original)
        runtime = copy.deepcopy(original)
        runtime['cdLength'] = current['cdLength']
        effective = n.runtime_row_overlay(p, runtime, current)
        away = dict(p, _knack_deco_groups=[], deco_ids=[])
        self.assertEqual(n.runtime_row_overlay(away, effective, current), original)

    def test_runtime_mismatched_profile_row_rejected(self):
        p = selection(11013013)
        current = n.overlay(p, base_row(11013013))
        raw = base_row(11013013)
        raw['id'] += 1
        with self.assertRaises(ValueError):
            n.runtime_row_overlay(p, raw, current)


if __name__ == '__main__':
    unittest.main()
