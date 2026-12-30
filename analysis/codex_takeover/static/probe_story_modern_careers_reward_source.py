"""定点核对四职业本门父奖励；不导入生产，不创建角色或Store。"""
import argparse
import ast
from collections import Counter
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'static/story_modern_careers_reward_source_audit.json'
ROUTES = 'static/story_modern_careers_route_source_audit.json'
REWARDS = 'static/story_quest_rewards.json'
SCHOOLS = 'static/story_school_openings.json'
INPUTS = (ROUTES, REWARDS, SCHOOLS, 'story_opening.py')
CAREERS = {6: 'SHAOLIN', 10: 'CONGLONG', 12: 'CHANGSHENG', 13: 'WANXIANG'}
KINDS = {'QUEST_REWARD_ITEM_ITEM': 'item', 'QUEST_REWARD_ITEM_EQUIP': 'equip',
         'QUEST_REWARD_ITEM_SKILL': 'skill'}
SCALARS = {'silver': 'nMoneyReward', 'experience': 'nExpReward', 'exp_max_level': 'nExpMaxLevel'}


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def span(raw, offset):
    return dict(offset=offset, end_offset=offset + len(raw), sha256=sha256(raw))


def element(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def compare(qid, expected, current):
    if current is None:
        empty = not any(expected[field] for field in SCALARS) and not expected['goods'] and not expected.get('xiuwei', 0)
        return dict(status='catalog_absent_zero_reward' if empty else 'missing_reward_row',
                    catalog_present=False, differences=[] if empty else [dict(
                        path=[str(qid)], source=expected, current=None)])
    differences = []
    for field in SCALARS:
        if expected[field] != current[field]:
            differences.append(dict(path=[str(qid), field], source=expected[field], current=current[field]))
    if expected.get('xiuwei', 0) != current.get('xiuwei', 0):
        differences.append(dict(path=[str(qid), 'xiuwei'], source=expected.get('xiuwei', 0),
                                current=current.get('xiuwei', 0)))
    if len(expected['goods']) != len(current['goods']):
        differences.append(dict(path=[str(qid), 'goods'], source=expected['goods'], current=current['goods']))
    else:
        for index, (source, actual) in enumerate(zip(expected['goods'], current['goods'])):
            assert set(source) == set(actual), (qid, index, source, actual)
            for field in source:
                if source[field] != actual[field]:
                    differences.append(dict(path=[str(qid), 'goods', index, field],
                                            source=source[field], current=actual[field]))
    return dict(status='field_mismatch' if differences else 'exact_match',
                catalog_present=True, differences=differences)


def runtime_evidence(text):
    tree = ast.parse(text)
    branch, = [node for node in ast.walk(tree) if isinstance(node, ast.If)
               and ast.unparse(node.test) == "good['kind'] == 'skill'"]
    references = sorted({node.slice.value for statement in branch.body for node in ast.walk(statement)
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == 'good'
        and isinstance(node.slice, ast.Constant)})
    def link(needle):
        return dict(path=(ROOT / 'story_opening.py').as_posix(),
                    line=next(i for i, line in enumerate(text.splitlines(), 1) if needle in line))
    return dict(skill_branch=dict(**link("if good['kind'] == 'skill':"),
                    referenced_good_fields=references, count_is_read='count' in references,
                    source=ast.get_source_segment(text, branch).split('else:', 1)[0].rstrip()),
                reward_presence_gate=link('if qid in REWARDS:'),
                experience_cap=link("if not reward['exp_max_level'] or quick.role['level'] <= reward['exp_max_level']:"),
                silver_wallet=link("state.wallets['bound_silver'] = state.wallets.get('bound_silver', 0) + reward['silver']"),
                observation='当前技能分支检查已学技能并安排学习包刷新，不读取count；本审计不运行也不推断未学分支的可达性。')


def audit():
    inputs = {name: (ROOT / name).read_bytes() for name in INPUTS}
    route = json.loads(inputs[ROUTES])
    schools = json.loads(inputs[SCHOOLS])
    current = json.loads(inputs[REWARDS])
    source_path = Path(route['source']['path'])
    assert source_path.resolve() == (ROOT.parent / 'server_build/out/tablebin_decomp.bin').resolve()
    careers, rows, edits = {}, {}, []
    read_bytes = 0
    with source_path.open('rb') as stream:
        for career, symbol in CAREERS.items():
            school = schools[str(career)]
            parents = [school['quest'], school['first'], *school['following']]
            prior_order = route['careers'][str(career)]['source_parent_order']
            assert prior_order[:len(parents)] == parents, (career, parents, prior_order)
            public = school['hangzhou'][0] if 'hangzhou' in school else school['shaolin'][0]
            assert public not in parents
            careers[str(career)] = dict(career_enum=symbol, parent_order=parents,
                audited_through=parents[-1], excluded_public_entry=public,
                boundary='只取本门quest/first/following父任务，含职业专属移交父任务；不读取公共后续原行')
            for qid in parents:
                old = route['quests'][str(qid)]
                stream.seek(old['offset'])
                raw = stream.read(old['end_offset'] - old['offset'])
                read_bytes += len(raw)
                assert sha256(raw) == old['sha256'], qid
                node = element(raw)
                assert int(node.attrib['dwQuestID']) == qid
                assert node.attrib['enCareer'] in ('ANY_MARTIALART', symbol)
                start = raw.index(b'<regularItemReward ')
                end = raw.index(b'</regularItemReward>', start) + len(b'</regularItemReward>')
                block = raw[start:end]
                parsed = node.findall('./regularItemReward/regularItemReward')
                fragments = list(re.finditer(rb'<regularItemReward\b[^<>]*/>', block))
                assert [element(m.group()).attrib for m in fragments] == [n.attrib for n in parsed]
                expected = {field: int(node.attrib[attribute]) for field, attribute in SCALARS.items()}
                expected['goods'] = []
                if int(node.attrib['nXiuweiReward']):
                    expected['xiuwei'] = int(node.attrib['nXiuweiReward'])
                active, padding = [], []
                for index, (item, match) in enumerate(zip(parsed, fragments)):
                    value = item.attrib
                    if value['enumItemType'] == 'QUEST_REWARD_ITEM_NONE':
                        assert value['dwItemReward'] == value['nItemRewardCount'] == '0', (qid, index)
                        padding.append(index)
                        continue
                    # 本次80条均为ANY；不猜其他职业的枚举映射或未学分支。
                    assert value['nCareer'] == 'ANY_MARTIALART', (qid, index, value)
                    assert value['bBinding'] in ('true', 'false')
                    good = dict(career=None, kind=KINDS[value['enumItemType']], id=int(value['dwItemReward']),
                                count=int(value['nItemRewardCount']), bound=value['bBinding'] == 'true')
                    active.append(dict(original_slot=index, attributes=value, normalized=good,
                        **span(match.group(), old['offset'] + start + match.start())))
                    expected['goods'].append(good)
                actual = current.get(str(qid))
                comparison = compare(qid, expected, actual)
                for change in comparison['differences']:
                    change['json_pointer'] = '/' + '/'.join(str(v) for v in change['path'])
                    if len(change['path']) == 4 and change['path'][1] == 'goods':
                        evidence = active[change['path'][2]]
                        change['source_item_span'] = {key: evidence[key] for key in ('offset', 'end_offset', 'sha256')}
                        change['original_regular_slot'] = evidence['original_slot']
                    edits.append(change)
                rows[str(qid)] = dict(quest=qid, career=career, name=node.attrib['szStepName'],
                    source_row=dict(**span(raw, old['offset']), reused_reference=str(qid)),
                    source_reward_attributes={key: value for key, value in node.attrib.items()
                        if key in SCALARS.values() or 'Reward' in key},
                    regular_item_reward=dict(**span(block, old['offset'] + start),
                        declared_attributes=node.find('./regularItemReward').attrib,
                        actual_slots=len(parsed), active=active, ignored_none_slots=padding,
                        ignored_rule='仅省略enumItemType=NONE且id/count都为0的占位；技能count=0完整保留'),
                    source_expected=expected, current_record=actual, comparison=comparison)
    assert len(rows) == sum(len(c['parent_order']) for c in careers.values()) == 28
    assert set(rows).isdisjoint(('25093', '5414', '5415', '5472', '5402', '2622'))
    draft = deepcopy(current)
    for change in edits:
        owner = draft
        for key in change['path'][:-1]:
            owner = owner[key]
        assert owner[change['path'][-1]] == change['current']
        owner[change['path'][-1]] = change['source']
    for key, row in rows.items():
        assert compare(int(key), row['source_expected'], draft.get(key))['status'] in ('exact_match', 'catalog_absent_zero_reward')
    changed_rows = [key for key in current if current[key] != draft[key]]
    assert set(changed_rows) == {change['path'][0] for change in edits}
    assert set(current) == set(draft)
    runtime = runtime_evidence(inputs['story_opening.py'].decode('utf8'))
    assert not runtime['skill_branch']['count_is_read']
    statuses = Counter(row['comparison']['status'] for row in rows.values())
    goods = [good for row in rows.values() for good in row['source_expected']['goods']]
    result = dict(schema='story-modern-careers-reward-source-audit-v1', canonical=ROOT.as_posix(),
        audited_at=datetime.now().astimezone().isoformat(),
        scope=dict(careers=list(CAREERS), parent_rows=28, source_only=True,
            excluded='九华共同前缀、子桥段独立奖励、条件补技2622、首次公共合流及之后任务、运行时未学技能分支'),
        source=dict(path=source_path.as_posix(), reused_audit=(ROOT / ROUTES).as_posix(),
            range_end_semantics='exclusive byte offset', exact_row_reads=28, total_bytes_read=read_bytes,
            full_pack_scan=False, previous_audit_limit='既有审计只保留技能奖励子集；本次按整行offset/hash定点重读奖励段'),
        careers=careers, rows=rows,
        summary=dict(status_counts=dict(statuses), active_regular_goods=len(goods),
            goods_by_kind=dict(Counter(g['kind'] for g in goods)),
            zero_count_skill_goods=sum(g['kind'] == 'skill' and g['count'] == 0 for g in goods),
            field_differences=len(edits), differing_quests=changed_rows,
            missing_catalog_zero_rows=[key for key, row in rows.items() if row['comparison']['status'] == 'catalog_absent_zero_reward'],
            absent_zero_row_meaning='3420在本次核对的原字段全零、无regular奖励；当前按qid in REWARDS跳过奖励，不构成有值奖励漏发。',
            runtime_impact='3处count字面差异不被当前skill分支消费；不据此声称多授技能或未学分支已恢复。'),
        runtime_evidence=runtime,
        integration_draft=dict(target=(ROOT / REWARDS).as_posix(), applied=False, field_edits=edits,
            normalized_copy_matches_source=True, missing_zero_row_added=False,
            changed_quest_keys=changed_rows, unchanged_outside_changed_quest_keys=True),
        input_snapshots={name: dict(size_bytes=len(raw), sha256=sha256(raw)) for name, raw in inputs.items()},
        boundaries=dict(production_files_written=[], shared_catalog_written=False, shared_progress_written=False,
            runtime_imports=0, store_access=False, real_save_access=False, game_started=False,
            game_restarted=False, game_injected=False, characters_created=0, gameplay_runs=0),
        validation=dict(command='E:/Python315/python.exe -B static/probe_story_modern_careers_reward_source.py --write-audit',
            source_row_hashes_verified=28, regular_blocks_verified=28,
            original_slot_count=sum(row['regular_item_reward']['actual_slots'] for row in rows.values()),
            scope_boundary_verified=True, minimal_draft_roundtrip_verified=True,
            no_production_modules_imported=True))
    after = {name: sha256((ROOT / name).read_bytes()) for name in INPUTS}
    result['validation']['input_hashes_unchanged'] = all(after[name] == sha256(raw) for name, raw in inputs.items())
    result['input_sha256_after'] = after
    assert result['validation']['input_hashes_unchanged'], '输入并发更新；重新定点核对后再写审计'
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-audit', action='store_true')
    arguments = parser.parse_args()
    report = audit()
    if arguments.write_audit:
        with OUTPUT.open('x', encoding='utf8', newline='\n') as file:
            file.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2))
    for change in report['integration_draft']['field_edits']:
        print(json.dumps(change, ensure_ascii=False))
    print('source checks:', json.dumps(report['validation'], ensure_ascii=False))
    if arguments.write_audit:
        print('audit:', OUTPUT)
