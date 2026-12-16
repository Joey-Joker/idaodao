"""五毒/神刀原目标参数与临时Store定点回归；不执行完整剧情或战斗。"""
import copy
import json
from math import prod
from types import SimpleNamespace as N
import unittest

import quest_protocol as quest
import story_opening as main
from identity_fishing_regions import contains_row
from static import audit_story_wudu_shendao_objective_source as probe


def apply_draft(before, draft):
    # 固定局部快照按唯一原文上下文应用历史hunk，不依赖共享文件行号。
    lines = before.splitlines(keepends=True)
    result, cursor, hunks = [], 0, []
    for line in draft.splitlines(keepends=True)[2:]:
        if line.startswith('@@'):
            hunks.append([])
        else:
            assert line[0] in (' ', '-', '+'), line
            hunks[-1].append(line)
    for hunk in hunks:
        old = [line[1:] for line in hunk if line[0] in (' ', '-')]
        new = [line[1:] for line in hunk if line[0] in (' ', '+')]
        matches = [i for i in range(cursor, len(lines) - len(old) + 1)
                   if lines[i:i + len(old)] == old]
        assert len(matches) == 1, '历史补丁上下文必须在修前快照中唯一匹配'
        start = matches[0]
        result.extend(lines[cursor:start] + new)
        cursor = start + len(old)
    return ''.join(result + lines[cursor:])


class WuduShendaoObjectiveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = probe.build_audit()

    def test_exact_six_chapters_fifty_parents_and_ninety_three_requests(self):
        audit = self.audit
        self.assertEqual(audit['source']['table_bytes_read'], 674817)
        self.assertEqual(set(map(int, audit['source']['groups'])), set(probe.CHAPTERS))
        self.assertEqual(audit['coverage']['goals'], dict(QRT_COMPLETE_EVENT=18, QRT_ENTER_AREA=13,
                         QRT_NPC_TALK=43, QRT_WAIT=2, QRT_KILL_MONSTER=17))
        self.assertEqual(audit['coverage']['parents'], 50)
        self.assertEqual(audit['scalar_or_npc_or_parent_differences'], 0)
        for entry in audit['requests']:
            source, target = entry['source'], entry['runtime']
            with self.subTest(parent=entry['parent'], index=entry['index']):
                self.assertEqual((source['enumGoal'], int(source['dwGoalParam1']), int(source['nGoalParam2'])),
                                 (target['kind'], target['target'], target['second']))
                self.assertEqual((source['nGoalParam3'], source['nGoalParam4'], source['nGoalParam5']), ('0', '0', ''))

    def test_all_original_parent_prerequisites_and_npc_instances(self):
        for parent in self.audit['parents']:
            with self.subTest(parent=parent['quest']):
                self.assertEqual(parent['original_prerequisites'], [dict(field='dwForwardQuestsIdArray',
                                 quest=parent['runtime_previous_parent'])])
                conditions = parent['original_conditions']
                self.assertEqual(conditions['enCareer'], 'ANY_MARTIALART' if parent['career'] == 5 else 'SHENDAO')
                self.assertEqual(conditions['otherCondition'], '')
                self.assertTrue(all(v == '0' for k, v in conditions.items() if k not in ('enCareer', 'otherCondition')))
        checked = 0
        for entry in self.audit['requests']:
            if 'npc_trace' not in entry:
                continue
            checked += 1
            trace, target = entry['npc_trace'], entry['runtime']
            self.assertEqual(target['instance'], trace['instance'])
            self.assertEqual(main.SCHOOL_MAPS[entry['stage']], trace['map'])
            if trace['layer'] is not None:
                self.assertEqual(target['layer'], trace['layer'])
        self.assertEqual(checked, 43)

    def test_thirteen_area_sources_and_native_integer_normalization(self):
        checked = 0
        for entry in self.audit['requests']:
            if 'area_source' not in entry:
                continue
            checked += 1
            target = entry['runtime']
            for source in entry['area_source']:
                self.assertEqual(source['layer'], target['layer'])
                self.assertTrue(all(type(v) is int for k, v in source['normalized'].items() if k != 'shape'))
                self.assertEqual(probe.normalized_area(source['raw']), source['normalized'])
            if 'region' in target and entry['parent'] not in (36019, 36020):
                self.assertEqual(target['region'], entry['area_source'][0]['normalized'])
        self.assertEqual(checked, 13)
        from story_places import BY_QUEST
        events = [r for r in self.audit['requests'] if r['source']['enumGoal'] == 'QRT_COMPLETE_EVENT']
        self.assertEqual(len(events), 18)
        for entry in events:
            self.assertEqual(BY_QUEST[entry['parent']][1].event, int(entry['source']['dwGoalParam1']))

    def test_seventeen_kill_targets_use_original_template_count_and_cap(self):
        checked = 0
        for entry in self.audit['requests']:
            if entry['source']['enumGoal'] != 'QRT_KILL_MONSTER':
                continue
            checked += 1
            stage, target = entry['stage'], entry['runtime']
            slot = next(i for i, t in enumerate(main.SCHOOL_TARGETS[stage]) if t['index'] == entry['index'])
            radices = main.SCHOOL_RADICES[stage]
            stride = prod(radices[:slot]); required = int(entry['source']['nGoalParam2'])
            row = dict(quest=stage, bits=prod(radices) - 1 - required * stride)
            map_id = main.SCHOOL_MAPS[stage]; template = int(entry['source']['dwGoalParam1'])
            point = next(p for p, r in main.STORY_MOBS[map_id].items() if r[0] == template)
            with self.subTest(parent=entry['parent'], index=entry['index'], required=required):
                before = row['bits']
                main.credit_school_kill(row, map_id + 1, point, template)
                main.credit_school_kill(row, map_id, point, template + 1)
                self.assertEqual(row['bits'], before)
                for count in range(1, required + 1):
                    main.credit_school_kill(row, map_id, point, template)
                    self.assertEqual(main.school_counts(stage, row['bits'])[slot], count)
                main.credit_school_kill(row, map_id, point, template)
                self.assertEqual(main.school_counts(stage, row['bits'])[slot], required)
                self.assertEqual(row['bits'], prod(radices) - 1)
        self.assertEqual(checked, 17)

    def test_both_original_sixty_second_waits_require_live_meditation(self):
        waits = [r for r in self.audit['requests'] if r['source']['enumGoal'] == 'QRT_WAIT']
        self.assertEqual([r['stage'] for r in waits], [36508, 39710])
        for source in waits:
            stage, target = source['stage'], source['runtime']
            child = next(c for c in json.loads((probe.ROOT / 'static/story_wudu_shendao_route_source_audit.json')
                         .read_text('utf8'))['source']['quests'][str(source['parent'])]['children'] if c['quest'] == stage)
            self.assertIn('打坐一分钟', child['attributes']['szDesc'])
            self.assertEqual(target['target'], 60); self.assertIn(stage, main.MEDITATION_STAGES)
            now = [1000.0]; actor = 900000000000005 + source['career']; mid = main.SCHOOL_MAPS[stage]
            entry = N(actor=actor, scope=(actor, mid, 1, 0), clock=lambda: now[0], state=dict(buffs={}))
            store = N(state=N(powers={0: (280, 280)}))
            c = N(npcs=N(map_id=mid, scene=1), movement=N(moving=False), active=[N(entry_skills=entry)])
            story = main.StoryOpening(N(c=c, mall=N(store=store, actor=actor)))
            row = dict(quest=stage, since=1, bits=0)
            with self.subTest(stage=stage):
                self.assertFalse(story.meditated(row, target))  # 普通时钟已过60秒也不能替代打坐。
                entry.state['buffs'] = {str(actor): {'1102': dict(until=10000, serial=1)}}
                self.assertFalse(story.meditated(row, target))
                now[0] = 1059.999; self.assertFalse(story.meditated(row, target))
                now[0] = 1060; self.assertTrue(story.meditated(row, target))
                c.movement.moving = True; self.assertFalse(story.meditated(row, target))
                c.movement.moving = False; now[0] = 1100
                self.assertFalse(story.meditated(row, target))
                now[0] = 1160; self.assertTrue(story.meditated(row, target))
                store.state.powers[0] = (0, 280); self.assertFalse(story.meditated(row, target))
                store.state.powers[0] = (280, 280); self.assertFalse(story.meditated(row, target))


class WuduShendaoObjectiveDraftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 初始审计的runtime字段即固定修前目标快照；不重新审计当前生产。
        cls.audit = json.loads(probe.OUTPUT.read_text('utf8'))

    def test_minimal_three_scalar_draft_and_real_poll_with_candidate(self):
        import hashlib

        stages = {str(entry['stage']): dict(targets=[copy.deepcopy(entry['runtime'])])
                  for entry in self.audit['requests']
                  if (entry['parent'], entry['index']) in ((36019, 1), (36020, 3))}
        self.assertEqual(set(stages), {'36019', '36020'})
        self.assertEqual(stages['36019']['targets'][0]['region'], dict(
            shape='AREA_SHAPE_RECTANGLE', x=279313, y=51538, half_x=4605.490234, half_y=1138.959961))
        self.assertEqual(stages['36020']['targets'][0]['region'], dict(
            shape='AREA_SHAPE_CIRCLE', x=278574, y=24193, radius=1000.609985))
        snapshot = {'5': dict(stages=stages)}
        before = json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n'
        draft = probe.PATCH.read_text('utf8')
        self.assertEqual(hashlib.sha256(probe.PATCH.read_bytes()).hexdigest(),
                         self.audit['verification']['draft']['sha256'])
        patched = json.loads(apply_draft(before, draft)); expected = copy.deepcopy(snapshot)
        findings = self.audit['findings']
        self.assertEqual([(f['stage'], f['index']) for f in findings], [(36019, 1), (36020, 3)])
        self.assertEqual(sum(len(f['fields']) for f in findings), 3)
        for finding in findings:
            target = next(t for t in expected['5']['stages'][str(finding['stage'])]['targets']
                          if t['index'] == finding['index'])
            for key, values in finding['fields'].items():
                target['region'][key] = values['source']
        self.assertEqual(patched, expected)  # 固定快照中的after、目标位置、bits/ID元数据保持原值。
        for stage, index, outside, inside in ((36019, 1, (283918.25, 51538, 15769), (283918, 51538, 15769)),
                                             (36020, 3, (279574, 24193, 17412), (279573, 24193, 17412))):
            region = next(t['region'] for t in patched['5']['stages'][str(stage)]['targets'] if t['index'] == index)
            rejected = probe.area_poll_probe(stage, index, outside, region=region)
            self.assertEqual(rejected['advanced'], 0); self.assertTrue(rejected['save_unchanged'])
            accepted = probe.area_poll_probe(stage, index, inside, region=region)
            self.assertEqual(accepted['advanced'], 1); self.assertIn(quest.EVENT_NOTIFY, accepted['opcodes'])
            self.assertTrue(accepted['persisted']); self.assertTrue(accepted['rewards_unchanged'])
            self.assertNotIn(quest.EVENT_NOTIFY, accepted['duplicate_opcodes'])
            self.assertEqual(probe.area_poll_probe(stage, index, inside, region=region, layer=1)['advanced'], 0)
            self.assertEqual(probe.area_poll_probe(stage, index, inside, region=region, map_id=10013)['advanced'], 0)


class WuduShendaoObjectiveRegionSourceTests(unittest.TestCase):
    def test_wudu_36019_rejects_native_rectangle_exterior(self):
        region = dict(shape='AREA_SHAPE_RECTANGLE', x=279313, y=51538, half_x=4605, half_y=1138)
        for position in ((283918.25, 51538, 15769), (279313, 52676.5, 15769)):
            with self.subTest(position=position):
                self.assertFalse(contains_row(region, position))
                result = probe.area_poll_probe(36019, 1, position)
                self.assertTrue(result['persisted']); self.assertTrue(result['rewards_unchanged'])
                self.assertEqual(result['advanced'], 0, json.dumps(result, ensure_ascii=False))
                self.assertTrue(result['save_unchanged'])

    def test_wudu_36020_rejects_native_circle_circumference(self):
        position = (279574, 24193, 17412)
        self.assertFalse(contains_row(dict(shape='AREA_SHAPE_CIRCLE', x=278574, y=24193, radius=1000), position))
        result = probe.area_poll_probe(36020, 3, position)
        self.assertTrue(result['persisted']); self.assertTrue(result['rewards_unchanged'])
        self.assertEqual(result['advanced'], 0, json.dumps(result, ensure_ascii=False))
        self.assertTrue(result['save_unchanged'])


if __name__ == '__main__':
    unittest.main()
