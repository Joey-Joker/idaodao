"""保存的消费方指令专项；无客户端、服务或真实存档。"""
import unittest
import base64
import hashlib
import json
from pathlib import Path
import emulate_child_combined_schedule_20261126 as e


class OriginalScheduleTests(unittest.TestCase):
    def test_original_duration_uses_role_priority_instead_of_maximum(self):
        element = dict(mAttackerInfos=[dict(m_eStrikeType=0, m_fTime=2.5, mBehaviorCases=[])],
                       mPuppetInfos=[dict(m_eStrikeType=0, m_fTime=9, mBehaviorCases=[])],
                       mDefenderInfos=[], mAffectedInfos=[])
        self.assertEqual(e.select_element(element)['duration'], 2.5)
        element['mAttackerInfos'] = []
        self.assertEqual(e.select_element(element)['duration'], 9)

    def test_original_strike_fallback_and_strict_mode(self):
        element = dict(mAttackerInfos=[dict(m_eStrikeType=0, m_fTime=2.5, mBehaviorCases=[])],
                       mPuppetInfos=[], mDefenderInfos=[], mAffectedInfos=[])
        self.assertEqual(e.select_element(element, strike_type=6)['roles'][0]['strike_index'], 0)
        self.assertIsNone(e.select_element(element, strike_type=6, strict=True)['roles'][0]['strike_index'])

    def test_original_case_sex_fallback_still_checks_size(self):
        case = dict(enSex=0, bSizeSmall=0, bSizeMedian=1, bSizeLarge=0)
        element = dict(mAttackerInfos=[dict(m_eStrikeType=0, m_fTime=2.5, mBehaviorCases=[case])],
                       mPuppetInfos=[], mDefenderInfos=[], mAffectedInfos=[])
        self.assertEqual(e.select_element(element, sex=2, size=1)['roles'][0]['case_index'], 0)
        self.assertIsNone(e.select_element(element, sex=2, size=0)['roles'][0]['case_index'])

    def test_role_selector_all_four_and_original_default(self):
        self.assertEqual([e.role_pointer(i)['result_offset'] for i in (0, 1, 2, 3, 4, -1)],
                         ['0x8', '0x20', '0x38', '0x50', '0x8', '0x8'])

    def test_exact_start_has_callback_but_no_active_update(self):
        cpu = e.base_behavior(.5, 1)
        self.assertEqual(e.tick(cpu, .25)['callbacks'], [])
        result = e.tick(cpu, .25)
        self.assertEqual(result['state'], 2)
        self.assertEqual([(v['target'], v['xmm1']) for v in result['callbacks']],
                         [('0x20000010c8', .25)])

    def test_overshoot_preserves_active_remainder(self):
        cpu = e.base_behavior(.5, 1)
        result = e.tick(cpu, .75)
        self.assertEqual(result['state'], 2)
        self.assertEqual([v['xmm1'] for v in result['callbacks']], [.5, .25])

    def test_frame_crosses_both_boundaries_and_clips_update(self):
        cpu = e.base_behavior(.5, 1)
        result = e.tick(cpu, 2)
        self.assertEqual(result['state'], 4)
        self.assertEqual([v['state'] for v in result['callbacks']], [1, 2, 2, 3])
        self.assertEqual(result['callbacks'][1]['xmm1'], 1)

    def test_pause_zeroes_both_time_accumulators(self):
        cpu = e.base_behavior(.5, 1, paused=True)
        result = e.tick(cpu, 3)
        self.assertEqual((result['state'], result['scaled_elapsed'], result['unscaled_elapsed']),
                         (0, 0, 0))
        self.assertEqual(result['start_remaining'], .5)

    def test_rate_changes_threshold_clock_only(self):
        cpu = e.base_behavior(.5, 1, rate=2)
        result = e.tick(cpu, .375)
        self.assertEqual((result['unscaled_elapsed'], result['scaled_elapsed']), (.375, .75))
        self.assertEqual(result['callbacks'][1]['xmm1'], .25)

    def test_animation_tail_jump_matches_sound_base(self):
        a = e.base_behavior(.5, 1, animation=True)
        b = e.base_behavior(.5, 1)
        for delta in (.25, .5, 1):
            self.assertEqual(e.tick(a, delta), e.tick(b, delta))
        self.assertIn(0x29fcf60, a.executed)

    def test_original_rate_slots_multiply(self):
        cpu = e.base_behavior(.5, 1)
        cpu.invoke(0x29f8840, rcx=e.OUTPUT, edx=0, xmm2=e.bits(2))
        cpu.invoke(0x29f8840, rcx=e.OUTPUT, edx=1, xmm2=e.bits(.75))
        self.assertEqual(e.f32(cpu.read(e.OUTPUT + 0x38, 4)), 1.5)

    def test_wire_second_rid_alone_does_not_bind_type_zero(self):
        result = e.select_cooperator(0, 0x1234567890abcdef)
        self.assertEqual(result['selected_rid'], '0x0')
        self.assertEqual(result['getter_calls'], [])

    def test_type28_uses_wire_second_rid(self):
        result = e.select_cooperator(28, 0x1234567890abcdef)
        self.assertEqual(result['selected_rid'], '0x1234567890abcdef')
        self.assertEqual(result['getter_calls'], [])

    def test_native_event57_can_select_packet_rid_or_getter(self):
        result = e.select_cooperator(0, 0x1234567890abcdef, (1, 27))
        self.assertEqual(result['selected_rid'], '0x1234567890abcdef')
        result = e.select_cooperator(0, 0x1234567890abcdef, (2, 0))
        self.assertEqual(result['selected_rid'], '0x3333333333333333')
        self.assertEqual(len(result['getter_calls']), 1)

    def test_unknown_instruction_and_unapproved_address_stop(self):
        cpu = e.CPU([(0x29f82df, 0x29f82e2)])
        with self.assertRaisesRegex(ValueError, 'unsupported instruction'):
            cpu.run(0x29f82df)
        with self.assertRaisesRegex(ValueError, 'unapproved code range'):
            cpu.run(0x1234)


class ScheduleEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads(Path(__file__).with_name('child_combined_schedule_20261126.json').read_bytes())

    def test_complete_declared_runtime_scope(self):
        data = self.evidence
        self.assertEqual(len(data['behaviors']), 74)
        self.assertEqual(len(data['nonempty_puppet']), 5)
        coverage = data['logical_coverage']
        self.assertEqual(coverage['entrance_cooperator_types'], {'0': 560})
        self.assertEqual(coverage['declared_stage_cooperator_types'], {'0': 2880, '28': 120})
        self.assertEqual(len(coverage['behavior_references']), 74)
        self.assertTrue(all(coverage['behavior_references'].values()))

    def test_retained_native_bytes_and_instruction_boundaries(self):
        for label, span in self.evidence['native']['code'].items():
            with self.subTest(label=label):
                raw = base64.b64decode(span['read_bytes_base64'], validate=True)
                self.assertEqual(len(raw), span['bytes'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), span['sha256'])
                with Path(span['source']['path']).open('rb') as source:
                    source.seek(span['source']['file_offset'])
                    self.assertEqual(source.read(len(raw)), raw)
                self.assertEqual(e.native.rd(int(span['start_va'],16), len(raw)),raw)
                self.assertEqual(span['decoded_bytes'], len(raw))

    def test_original_keyevent_offset_is_float_addition(self):
        self.assertEqual(e.key_event_offset(.25,.5)['result'], .75)
        self.assertEqual(e.key_event_offset(.125,0)['result'], .125)
        # Negative times are clamped by the separately retained original factory,
        # not silently changed by this narrow downstream consumer.
        self.assertEqual(e.key_event_offset(.25,-.5)['result'], -.25)

    def test_two_original_groups_include_puppet_and_both_event_consumers(self):
        groups = {g['group']:g for g in self.evidence['comparisons']}
        self.assertEqual(set(groups), {'10101','10601'})
        fields = {event['field'] for g in groups.values() for stage in g['stages']
                  for element in stage['elements'] for event in element['events']}
        self.assertEqual(fields, {'m_vecAnimationBehaviorSet','m_vecSoundBehaviorSet'})
        stage = next(s for s in groups['10601']['stages'] if s['skill']['m_nSkillID']==12401201)
        self.assertEqual(stage['cooperator_cpu']['selected_rid'], '0x1010000000000ab')
        puppet = next(r for r in stage['elements'][0]['selection']['roles'] if r['role']==2)
        self.assertEqual((puppet['strike_index'],puppet['case_index']), (0,0))
        # This real Puppet case contains Dash only, not Animation/Sound.
        case = self.evidence['behaviors']['12401201']['elements'][0]['roles']['mPuppetInfos'][0]['cases'][0]
        self.assertEqual(set(case['events']), {'m_vecDashBehaviorSet'})


if __name__ == '__main__':
    unittest.main(verbosity=2)
