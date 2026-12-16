"""唐门子桥段候选的只读源证据与内存目录检查；不创建角色或Store。"""
import copy
import hashlib
import json
from contextlib import ExitStack
from math import prod
from pathlib import Path
import unittest
from unittest.mock import patch

import story_opening as main


ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / 'static/story_tangmen_child_route_candidate.json'
RESULTS = {}


def legacy_counts(data, parent, bits):
    # 原候选保存的是拆分前父数组位置；不得调用已拆分的生产school_counts。
    return [(bits // target['weight']) % target['radix']
            for target in data['parents'][str(parent)]['old_bits']['targets_in_parent_array_order']]


class TangmenChildRouteCandidateProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CANDIDATE.read_text('utf8'))
        cls.school = json.loads((ROOT / 'static/story_school_openings.json').read_text('utf8'))['4']
        cls.audit = json.loads((ROOT / 'static/story_tangmen_shenwei_route_source_audit.json').read_text('utf8'))
        cls.stages = cls.data['candidate_school_stages_patch']
        cls.parents = cls.data['parent_order']
        cls.children = cls.data['children']
        cls.legacy_targets = {
            parent: [copy.deepcopy(target['source_target']) for target in
                     cls.data['parents'][str(parent)]['old_bits']['targets_in_parent_array_order']]
            for parent in cls.parents}
        cls.legacy_route = next(route for route in cls.audit['routes'] if route['career']==4)
        # 审计固定范围从九华10至杭州5402；补既有九华前缀以保持真实奖励回执。
        cls.legacy_path = (*main.JIUHUA[:-1], *cls.legacy_route['runtime_order'])
        cls.route = tuple(
            stage for qid in cls.legacy_path
            for stage in ((*cls.stages[str(qid)]['children'], qid) if qid in cls.parents else (qid,)))

    def test_source_ranges_and_original_metadata(self):
        ranges = self.data['source_evidence']['verified_exact_byte_ranges']
        self.assertEqual(len(ranges), 63)
        with Path(self.data['source_evidence']['table']).open('rb') as stream:
            for entry in ranges:
                stream.seek(entry['offset'])
                actual = hashlib.sha256(stream.read(entry['end_offset'] - entry['offset'])).hexdigest()
                self.assertEqual(actual, entry['sha256'], entry)
        for parent in self.parents:
            source = self.audit['source']['quests'][str(parent)]
            self.assertEqual(self.stages[str(parent)]['children'], [c['quest'] for c in source['children']])
            requests = {int(r['attributes']['requestIndex']): r for r in source['requests']}
            for child in source['children']:
                info = self.children[str(child['quest'])]
                self.assertEqual(info['source_child'], child)
                self.assertEqual(info['source_requests'], [requests[i] for i in child['request_indices']])
        self.assertEqual(self.legacy_route['runtime_order'][0], main.JIUHUA[-1])
        self.assertFalse(self.legacy_route['full_order_matches'])
        self.assertEqual(set(self.legacy_route['missing_source_stages']), set(map(int,self.children)))
        self.assertEqual(len(self.route), len(set(self.route)))
        restored = set(map(int,self.children)) & set(main.SCHOOL_PATHS[4])
        missing = set(map(int,self.children)) - restored
        approved = {27041,27042,27086,27127}
        pending = approved - restored
        remaining_gaps = set(map(int,self.children)) - approved
        self.assertEqual(restored, approved,
                         '四子均已正式落地；不得丢失已恢复子或静默接纳其他子')
        self.assertEqual(len(remaining_gaps), 20)
        self.assertEqual(missing, remaining_gaps | pending)
        RESULTS['production_child_status'] = dict(
            approved_restorations=sorted(approved), restored=sorted(restored),
            restored_count=len(restored), pending_approved=sorted(pending),
            still_missing=sorted(missing), still_missing_count=len(missing),
            remaining_unrestored_gaps=sorted(remaining_gaps),
            approved_batch_complete=not pending,
            expected_batch_end=dict(restored_count=4, remaining_gaps=20),
            full_source_route_restored=False)
        RESULTS['historical_route'] = dict(full_order_matches=False, missing_children=24,
                                          preview_uses_fixed_audit_runtime_order=True)
        RESULTS['source_ranges'] = len(ranges)

    def test_target_partition_and_exact_fields(self):
        self.assertEqual(len(self.children), 24)
        total = 0
        for parent in self.parents:
            old = self.school['stages'][str(parent)]
            candidate = self.stages[str(parent)]
            self.assertEqual(candidate['targets'], [])
            self.assertEqual({k: v for k, v in candidate.items() if k not in ('targets', 'children')},
                             {k: v for k, v in old.items() if k not in ('targets', 'children')})
            assigned = []
            for child in candidate['children']:
                info = self.children[str(child)]
                targets = self.stages[str(child)]['targets']
                self.assertEqual([t['index'] for t in targets], info['source_child']['request_indices'])
                for local, (target, index_map) in enumerate(zip(targets, info['index_to_array_position'], strict=True)):
                    original = self.legacy_targets[parent][index_map['parent_array_position']]
                    self.assertEqual(index_map['child_array_position'], local)
                    self.assertEqual(index_map['original_index'], target['index'])
                    self.assertEqual({k: v for k, v in target.items() if k != 'after'},
                                     {k: v for k, v in original.items() if k != 'after'})
                    assigned.append(index_map['parent_array_position'])
                    total += 1
            self.assertEqual(sorted(assigned), list(range(len(self.legacy_targets[parent]))))
        self.assertEqual(total, 30)
        self.assertEqual(self.stages['27103']['targets'][0]['layer'], 1)
        self.assertEqual(self.stages['27127']['targets'][0]['instance'], 401)
        self.assertEqual(self.stages['27127']['targets'][0]['kind'], 'QRT_KILL_MONSTER_ASSOCIATION')
        RESULTS['targets'] = total

    def test_after_dependencies_use_local_positions_or_route(self):
        seen = []
        cross_count = 0
        same_count = 0
        for parent in self.parents:
            route = self.stages[str(parent)]['children']
            owners = {entry['parent_array_position']: (child, entry['child_array_position'])
                      for child in route for entry in self.children[str(child)]['index_to_array_position']}
            for parent_position, original in enumerate(self.legacy_targets[parent]):
                child, local = owners[parent_position]
                target = self.stages[str(child)]['targets'][local]
                expected_local = []
                expected_cross = []
                for dependency in original.get('after', []):
                    dependency_child, dependency_local = owners[dependency]
                    if dependency_child == child:
                        expected_local.append(dependency_local)
                    else:
                        self.assertLess(route.index(dependency_child), route.index(child))
                        expected_cross.append(dependency_child)
                self.assertEqual(target.get('after', []), expected_local)
                self.assertTrue(all(0 <= i < len(self.stages[str(child)]['targets']) for i in target.get('after', [])))
                if original.get('after'):
                    matching = [r for r in self.data['after_rewrites']
                                if (r['parent'], r['original_index']) == (parent, original['index'])]
                    self.assertEqual(len(matching), 1)
                    record = matching[0]
                    self.assertEqual(record['source_after_parent_positions'], original['after'])
                    self.assertEqual(record['candidate_after_child_positions'], expected_local)
                    self.assertEqual([r['prerequisite_child'] for r in record['cross_child_dependencies']], expected_cross)
                    for dependency in record['cross_child_dependencies']:
                        self.assertEqual(dependency['route_chain'], route[
                            route.index(dependency['prerequisite_child']):route.index(child) + 1])
                    seen.append((parent, original['index']))
                cross_count += len(expected_cross)
                same_count += len(expected_local)
        self.assertEqual(len(seen), len(self.data['after_rewrites']))
        self.assertEqual(cross_count, 44)
        self.assertEqual(same_count, 0)
        self.assertNotIn('after', self.stages['27042']['targets'][0])
        RESULTS['after'] = dict(targets=len(seen), cross_dependencies=cross_count, same_child_dependencies=same_count)

    def test_all_legacy_bits_project_without_losing_future_counts(self):
        states = 0
        statistics = {}
        for parent in self.parents:
            definition = self.data['parents'][str(parent)]
            radices = definition['old_bits']['radices']
            saved_targets = definition['old_bits']['targets_in_parent_array_order']
            self.assertEqual([target['radix'] for target in saved_targets], radices)
            self.assertEqual([target['weight'] for target in saved_targets],
                             [prod(radices[:i]) for i in range(len(radices))])
            projections = definition['child_projection']
            carry_states = 0
            for bits in range(prod(radices)):
                counts = legacy_counts(self.data, parent, bits)
                projected = []
                restored = 0
                for projection in projections:
                    value = sum(counts[t['parent_array_position']] * t['new_weight'] for t in projection['terms'])
                    self.assertLessEqual(value, projection['bits_max'])
                    projected.append(value)
                    for term in projection['terms']:
                        count = (value // term['new_weight']) % term['new_radix']
                        restored += count * term['old_weight']
                self.assertEqual(restored, bits)
                first = next((i for i, (value, projection) in enumerate(zip(projected, projections, strict=True))
                              if value != projection['bits_max']), len(projections))
                carry_states += any(projected[first + 1:])
                states += 1
            statistics[str(parent)] = dict(states=prod(radices), states_requiring_future_carry=carry_states)
        self.assertEqual(states, 18788)
        for case in self.data['migration_contract']['27040_four_legacy_states']:
            counts = legacy_counts(self.data, 27040, case['old_bits'])
            self.assertEqual(counts, case['old_counts_parent_order'])
            self.assertEqual(case['projected'], {'27041': counts[1], '27042': counts[0]})
        RESULTS['legacy_bits'] = dict(states=states, per_parent=statistics)

    def test_native_rows_and_reward_receipts_with_preview_catalog(self):
        fields = {key: copy.deepcopy(getattr(main, key)) for key in (
            'STAGES', 'GROUPS', 'SCHOOL_OF', 'SCHOOL_MAPS', 'SCHOOL_TARGETS', 'SCHOOL_RADICES', 'TALKS', 'SCHOOL_PATHS')}
        fields['SCHOOL_PATHS'][4] = self.route
        for parent in self.parents:
            fields['STAGES'][parent] = tuple(self.stages[str(parent)]['children'])
        for stage_id, definition in self.stages.items():
            stage = int(stage_id)
            fields['SCHOOL_OF'][stage] = 4
            fields['SCHOOL_MAPS'][stage] = definition.get('map_id', self.school['destination']['map_id'])
            fields['SCHOOL_TARGETS'][stage] = definition['targets']
            fields['SCHOOL_RADICES'][stage] = tuple(t['second'] + 1 if t['kind'] in main.KILL_TARGETS else 2
                                                   for t in definition['targets'])
            fields['TALKS'].pop(stage, None)
            talks = {t['index']: (t['target'], t['instance']) for t in definition['targets'] if t['kind'] == 'QRT_NPC_TALK'}
            if talks:
                fields['TALKS'][stage] = talks
            if stage_id in self.children:
                fields['GROUPS'][stage] = 900000 + definition['chapter']
                self.assertNotIn(stage, main.PAID)
                self.assertNotIn(stage, main.REWARDS)
        old_path = self.legacy_path
        for qid in old_path:
            self.assertEqual(set(old_path[:old_path.index(qid)]) & main.PAID,
                             set(self.route[:self.route.index(qid)]) & main.PAID)
        checked = 0
        with ExitStack() as stack:
            for name, value in fields.items():
                stack.enter_context(patch.object(main, name, value))
            for parent in self.parents:
                children = self.stages[str(parent)]['children']
                for qid in (*children, parent):
                    for bits in {0, prod(main.SCHOOL_RADICES[qid]) - 1}:
                        past = self.route[:self.route.index(qid)]
                        receipt = [f"{'a' * 32}.{stage:064x}" for stage in past if stage in main.PAID]
                        row = dict(quest=qid, since=1, bits=bits, receipt=receipt)
                        if qid in main.CHAPTER_REPORT_FIELDS:
                            # 已拆空父的预览也需保留生产report交付锁。
                            row[main.CHAPTER_REPORT_FIELDS[qid]] = True
                        main.validate(row)
                        accepted, finished = main.rows(row, 1, 1)
                        by_id = {r.quest_id: r for r in accepted}
                        self.assertEqual(by_id[parent].counters[:len(children)],
                                         tuple(int(child in past) for child in children))
                        self.assertNotIn(parent, finished)
                        if qid != parent:
                            self.assertEqual(by_id[qid].counters[:len(main.SCHOOL_TARGETS[qid])],
                                             tuple(main.school_counts(qid, bits)))
                            self.assertEqual(by_id[qid].group_id, main.GROUPS[qid])
                        else:
                            self.assertEqual(bits, 0)
                            self.assertEqual(main.restore_saved_story(row), row)
                        self.assertEqual(row['receipt'], receipt)
                        checked += 1
        RESULTS['native_rows'] = dict(preview_rows=checked, paid_history_unchanged_for_original_route=True,
                                      note='仅内存替换派生目录，调用生产validate/rows；不执行迁移、Store或奖励发放。')

    def test_npc_visibility_and_explicit_menu_adapters(self):
        school = copy.deepcopy(self.school)
        school['stages'].update(copy.deepcopy(self.stages))
        maps = dict(main.SCHOOL_MAPS)
        maps.update((int(qid), stage.get('map_id', school['destination']['map_id'])) for qid, stage in self.stages.items())
        catalog = {}
        with patch.object(main, 'SCHOOL_MAPS', maps):
            main.add_school_points(catalog, school)
        points = {p['instance_id']: p for p in catalog[10005][0]['npcs']}
        self.assertIn(27143, points[21]['story_stages'])
        self.assertEqual(points[21]['template_id'], 10116033)
        for qid in (27127, 27141, 27142, 27143, 27144):
            self.assertIn(qid, points[403]['story_stages'])
        self.assertEqual(points[345]['layer'], 1)
        from story_places import QUEST_TRANSPORTS
        from story_travel_aid import AIDS
        self.assertEqual(QUEST_TRANSPORTS[1011610500],
            ((27095,27120,27125,27127,27130,27135,27140),10005,(403,10116105),1011610500,1040))
        self.assertTrue(set((27141,27142,27143,27144)).isdisjoint(QUEST_TRANSPORTS[1011610500][0]))
        self.assertEqual(AIDS[1011603300][4], (27140,))
        RESULTS['menu_adapters'] = dict(guide_27143_visible_in_preview=True,
                                       production_transport_restored_children=[27127],
                                       production_transport_missing_children=[27141,27142,27143,27144],
                                       production_transport_and_aid_allowlists_still_require_adaptation=True)

    def test_checkpoints_and_rewards_remain_on_original_events_and_parents(self):
        for parent in self.parents:
            self.assertNotIn(parent, main.BY_QUEST)
            self.assertNotIn(parent, main.EVENT_END)
            contract = self.data['parents'][str(parent)]['reward_contract']
            self.assertEqual(contract['parent_reward'], main.REWARDS[parent])
            self.assertIn(parent, main.PAID)
            self.assertFalse(contract['migration_may_add_receipt'])
        for event in self.data['preserved_event_boundaries']:
            self.assertNotIn(str(event['quest']), self.stages)
            self.assertEqual(event['definition'], vars(main.BY_QUEST[event['quest']][1]))
            self.assertEqual(event['scene_ids'], [scene for scene, spec in main.SCHOOL_SCENES.items() if spec.quest == event['quest']])
        RESULTS['checkpoints'] = dict(preserved_original_events=5, aggregate_parents_without_event_checkpoints=9)

    def test_reference_locations_and_input_snapshots(self):
        drift = []
        for path, snapshot in self.data['input_snapshots'].items():
            actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            if actual != snapshot['sha256']:
                drift.append(dict(path=path, baseline=snapshot['sha256'], current=actual))
        RESULTS['input_drift'] = drift
        # input_snapshots是历史取证哈希；共享整合后的变化在本次结果中逐项报告，勿改写历史。
        audit_snapshot = self.data['input_snapshots']['static/story_tangmen_shenwei_route_source_audit.json']
        self.assertEqual(hashlib.sha256(Path(audit_snapshot['path']).read_bytes()).hexdigest(),
                         audit_snapshot['sha256'])
        relocated = []
        for key, entry in self.data['reference_catalog'].items():
            lines = Path(entry['file']).read_text('utf8').splitlines()
            snippet = entry['snippet']
            if key=='accept_27085':
                # 保留历史snippet，只适配已批准的27042/27127接取表现。
                snippet = snippet.replace('27032,27085,', '27032,27042,27085,', 1)
                snippet = snippet.replace('27120,27130,', '27120,27127,27130,', 1)
                self.assertIn(27042, main.PRESENTATION_ON_ACCEPT)
                self.assertIn(27085, main.PRESENTATION_ON_ACCEPT)
                self.assertIn(27127, main.PRESENTATION_ON_ACCEPT)
            elif key=='transport_definition':
                snippet = snippet.replace('27120,27125,27130,', '27120,27125,27127,27130,', 1)
            positions = [i+1 for i, line in enumerate(lines) if line.strip()==snippet]
            self.assertTrue(positions, (key, entry))
            if entry['line'] not in positions or snippet!=entry['snippet']:
                relocated.append(dict(reference=key, historical_line=entry['line'], current_lines=positions,
                                      known_accept_27042_added=key=='accept_27085',
                                      known_accept_27127_added=key=='accept_27085',
                                      known_transport_27127_added=key=='transport_definition'))
        for parent in self.data['parents'].values():
            self.assertTrue(set(parent['production_references']) <= self.data['reference_catalog'].keys())
            self.assertTrue(set(parent['direct_parent_id_references']) <= set(parent['production_references']))
        RESULTS['production_references'] = len(self.data['reference_catalog'])
        RESULTS['reference_relocations'] = relocated


if __name__ == '__main__':
    unittest.main()
