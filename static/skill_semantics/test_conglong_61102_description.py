"""裂蒲牢武曲按物理长提示只减调息，不沿用旧短文案增伤。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import native_conglong_mechanics as mechanics
import native_knack_semantics as knack

GROUP = 11111024
PULAO = 11121001


class Conglong61102DescriptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((ROOT / 'static/knack/deco_groups.json').read_bytes())
        cls.definition = cls.catalog['definitions'][str(GROUP)]
        careers = json.loads((ROOT / 'static/careers/career_skill_profiles.json').read_bytes())
        career = next(row for row in careers['careers'] if row['career_id'] == 10)
        cls.original_row = next(
            row['definition']
            for field in ('principal_skills', 'supplementary_skills')
            for row in career[field] if row['skill_id'] == PULAO)

    def setUp(self):
        self.profile = dict(id=10, skills=[PULAO], _knack_deco_groups=[GROUP],
                            deco_ids=self.catalog['groups'][str(GROUP)])
        self.state = {}
        self.context = dict(
            scope=(281475032260659, 10001, 'conglong-61102', 0),
            powers={0: (500, 1000), 9: (100, 100)}, now=100.,
            root=PULAO, phase=PULAO, flow=1, generation=1, ordinal=1,
            event_id='61102', target=(2 << 48) + 991, target_generation=1,
            target_alive=True, target_is_enemy=True, target_is_player=False,
            target_count=1, player_target_count=0)

    def test_physical_61102_binding_and_both_long_tips_are_cd_minus3000(self):
        catalog = json.loads((ROOT / 'static/knack/catalog.json').read_bytes())
        binding = next(row for row in catalog['tables']['KnackCfgTable']
                       if row.get('iSkillDecoID') == GROUP)
        self.assertEqual((binding['iKnackID'], binding['eCareer']), (61102, 10))
        self.assertEqual(self.definition['level_group_ids'], [str(PULAO)])
        self.assertEqual(self.definition['level_group_tip_ids'], [str(PULAO)])
        self.assertEqual((self.definition['fields'], self.definition['type']), ([64], 0))
        self.assertEqual(knack.SCALAR_FIELDS[64], ('cd_length', 'cdLength'))
        copies = []
        for source in self.definition['sources']:
            with self.subTest(resource=source['source_resource']):
                blob = (ROOT / 'static/shenbing' / source['slice']).read_bytes()
                begin = source['slice_offset']
                raw = blob[begin:begin + source['row_length']]
                self.assertEqual(hashlib.sha256(raw).hexdigest(), source['row_sha256'])
                self.assertEqual(struct.unpack_from('<ii', raw), (GROUP, GROUP))
                tail = knack.decode_tail(raw, source['prefix_length'],
                                         split_resource=source['source_resource'])
                self.assertEqual(tail['tips'], '武曲：裂蒲牢调息时间减少3秒。')
                self.assertEqual(tail['cd_length'], -3000.)
                copies.append(raw)
        self.assertEqual(len(copies), 2)
        self.assertEqual(copies[0], copies[1])

    def test_wuqu_does_not_add_single_or_multiple_target_damage(self):
        unselected = dict(self.profile, _knack_deco_groups=[], deco_ids=[])
        for count in (1, 3):
            for player in (False, True):
                with self.subTest(target_count=count, target_is_player=player):
                    context = dict(self.context, target_count=count, target_is_player=player)
                    before = copy.deepcopy((self.profile, self.state, context))
                    selected = mechanics.evaluate('before_damage', self.profile, self.state, context)
                    baseline = mechanics.evaluate('before_damage', unselected, self.state, context)
                    self.assertEqual(selected.modifiers, baseline.modifiers)
                    self.assertNotIn('damage_multiplier', selected.modifiers)
                    self.assertEqual(selected.actions, baseline.actions)
                    self.assertEqual((self.profile, self.state, context), before)

    def test_wuqu_preserves_paid_instant_without_extra_damage_or_cd_action(self):
        context = dict(self.context, accepted=True, request_instant=True)
        cast = mechanics.evaluate('cast', self.profile, self.state, context)
        cast.validate(self.profile, self.state, context)
        self.assertEqual(cast.power_changes()[9], (70, 100))
        state = cast.install(self.state)
        powers = dict(context['powers'])
        powers.update(cast.power_changes())
        hit_context = dict(context, powers=powers)
        hit = mechanics.evaluate('before_damage', self.profile, state, hit_context)
        self.assertEqual(hit.modifiers['damage_multiplier'], 1.5)
        self.assertFalse(any(action['kind'] == 'cooldown' for action in cast.actions + hit.actions))
        self.assertEqual(hit.power_changes(), {})

    def test_original_cd_and_runtime_overlay_apply_minus3000_once(self):
        before = copy.deepcopy(self.original_row)
        self.assertEqual(self.original_row['cdLength'], 68000)
        composed = knack.overlay(self.profile, self.original_row)
        self.assertEqual(composed['cdLength'], 65000)
        self.assertEqual(composed['words'], self.original_row['words'])
        self.assertEqual(composed['_knack_semantics']['applied'],
                         [dict(row_id=GROUP, field=64, operation=0, operand=-3000.)])
        self.assertEqual(knack.overlay(self.profile, composed), composed)
        runtime = copy.deepcopy(self.original_row)
        runtime['cdLength'] = composed['cdLength']
        effective = knack.runtime_row_overlay(self.profile, runtime, composed)
        self.assertEqual(effective['cdLength'], 65000)
        self.assertEqual(knack.runtime_row_overlay(self.profile, effective, composed), effective)
        unselected = dict(self.profile, _knack_deco_groups=[], deco_ids=[])
        self.assertEqual(knack.overlay(unselected, composed), self.original_row)
        self.assertEqual(self.original_row, before)


if __name__ == '__main__':
    unittest.main()
