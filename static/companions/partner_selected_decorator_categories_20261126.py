"""仅映射当前伙伴动作可达技能的原category字段；不恢复全技能库或执行效果。"""
from collections import Counter, deque
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BUSINESS = HERE.parents[1]
sys.path[:0] = [str(HERE), str(BUSINESS), str(BUSINESS / 'static/mall/fashion_resources')]
import partner_effect_source_recovery_20261126 as codec
from parse_skill_logical_source import Reader, schema, CLONES
from extract_partner_ai_skills import decode_table, path_hash, ARCHIVE, INDEX_SHA

OUT = HERE / 'partner_selected_decorator_categories_20261126'
CATEGORIES = (318, 322, 316, 320)
CATEGORY_FIELDS = tuple('m_nCategory' + str(i) for i in range(1, 5)) + ('m_nCategoryArray',)
TABLE = codec.ROOT / 'analysis/server_build/out/tablebin_decomp.bin'


def save(name, value):
    path = OUT / name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    return path


class SmallReads:
    def __init__(self, stream):
        self.stream, self.largest_read = stream, 0

    def seek(self, at):
        return self.stream.seek(at)

    def read(self, size):
        chunks = []
        while size:
            chunk = self.stream.read(min(size, 65536))
            self.largest_read = max(self.largest_read, len(chunk))
            if not chunk:
                break
            chunks.append(chunk)
            size -= len(chunk)
        return b''.join(chunks)


def parse_xml(raw):
    return ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))


def source_range(mm, metadata):
    raw = mm[metadata['offset']:metadata['offset'] + metadata['bytes']]
    assert len(raw) == metadata['bytes'] and codec.sha(raw) == metadata['sha256']
    return raw


def extract_actions(node):
    result = []
    for state in node.findall('./astStates/astStates'):
        for group in state.findall('./stActSet/vecMutualExclusiveGroups/vecMutualExclusiveGroups'):
            for action in group.findall('./vecItems/vecItems'):
                target = action.find('./stTarget')
                result.append(dict(state_id=int(state.attrib['iId']), group_id=int(group.attrib['iId']),
                    group_priority=int(group.attrib['iPriority']), action_type=int(action.attrib['iType']),
                    delay_ms=int(action.attrib['iDelayMS']),
                    params=[int(p.attrib['v']) for p in action.findall('./vecParams/vecParams')],
                    target=None if target is None else dict(target.attrib)))
    return result


def actions_and_owners(combat, owner_tables):
    owners, ai_proofs = {}, {}
    with TABLE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        for kind, retained in owner_tables.items():
            for ordinal, row in enumerate(retained):
                if 'npc_id' not in row:
                    continue
                npc_id = int(row['npc_id'])
                npc = combat['partner_npcs'][str(npc_id)]
                raw = source_range(mm, npc['source'])
                attrs = parse_xml(raw).attrib
                assert int(attrs['dwNpcID']) == npc_id
                assert int(attrs['dwFightingAI']) == npc['ai']
                assert attrs['szName'] == npc['name'] and attrs['bIsPartner'] == npc['partner_flag']
                owners.setdefault(str(npc['ai']), []).append(dict(partner_id=int(row['id']),
                    form=kind, npc_id=npc_id, name=row['name'], ai_id=npc['ai'],
                    retained_file=str(HERE / ('PartnerAdvancedTable_0_rows.json' if kind == 'advanced' else 'PartnerTable_0_rows.json')),
                    retained_json_pointer=f'/{ordinal}', npc_original=dict(carrier=str(TABLE), **npc['source']),
                    npc_original_hex=raw.hex()))
        assert {o['npc_id'] for values in owners.values() for o in values} == {int(k) for k in combat['partner_npcs']}
        for ai_id, ai in combat['partner_ai'].items():
            assert ai_id in owners
            raw = source_range(mm, ai['source'])
            node = parse_xml(raw)
            assert int(node.attrib['iId']) == int(ai_id)
            assert extract_actions(node) == ai['actions'], ('original actions', ai_id)
            ai_proofs[ai_id] = dict(carrier=str(TABLE), **ai['source'], actions_verified=len(ai['actions']))
    actions = {}
    for ai_id, ai in combat['partner_ai'].items():
        for ordinal, action in enumerate(ai['actions']):
            assert action['action_type'] == 1 and len(action['params']) == 1
            key = f'{ai_id}:{ordinal}'
            actions[key] = dict(ai_id=int(ai_id), ordinal_zero_based=ordinal,
                original_action=action, root_skill=action['params'][0], owners=owners[ai_id],
                retained_json_pointer=f'/partner_ai/{ai_id}/actions/{ordinal}',
                original_ai=ai_proofs[ai_id])
    return actions, owners, ai_proofs


def edges(skill, fields):
    result, unresolved = [], []
    for ordinal, target in enumerate(fields['m_kSubSkillsArray']):
        result.append(dict(source_skill=skill, target_skill=target, kind='declared_subskill',
                           field='m_kSubSkillsArray', ordinal_zero_based=ordinal))
    for field, expression in fields.items():
        if not field.endswith('Func') or expression is None:
            continue
        for frame_index, frame in enumerate(expression['frames']):
            for operation_index, operation in enumerate(frame['operations']):
                if operation['operation_name'] != 'CastSkill':
                    continue
                args = operation['arguments']
                evidence = dict(source_skill=skill, kind='literal_CastSkill', field=field,
                    frame_zero_based=frame_index, operation_zero_based=operation_index,
                    conditions=frame['conditions'], operation=operation)
                if len(args) >= 3 and args[2]['flag'] == 0 and args[2]['value'].isdecimal():
                    result.append(dict(target_skill=int(args[2]['value']), **evidence))
                else:
                    unresolved.append(evidence)
    return result, unresolved


def closure(actions, rows):
    roots = {action['root_skill'] for action in actions.values()}
    queue, selected, missing, graph, dynamic = deque(sorted(roots)), set(), set(), {}, []
    while queue:
        skill = queue.popleft()
        if skill in selected or skill in missing:
            continue
        if str(skill) not in rows:
            missing.add(skill)
            continue
        selected.add(skill)
        graph[skill], unknown = edges(skill, rows[str(skill)]['fields'])
        dynamic.extend(unknown)
        queue.extend(e['target_skill'] for e in graph[skill])
    action_paths = {skill: [] for skill in selected}
    for action_id, action in actions.items():
        seen = {action['root_skill']: []}
        queue = deque([action['root_skill']])
        while queue:
            skill = queue.popleft()
            if skill not in selected:
                continue
            action_paths[skill].append(dict(action_id=action_id, path=seen[skill],
                                           direct_action_reference=not seen[skill]))
            for edge in graph[skill]:
                target = edge['target_skill']
                if target not in seen:
                    seen[target] = seen[skill] + [edge]
                    queue.append(target)
    return roots, selected, missing, graph, dynamic, action_paths


def verify_exact_rows(rows, selected, lookup, expanded, field_schema):
    tables, output, packed = {}, {}, bytearray()
    normalized = [dict(field, underlying_constructor='enum_clone_4bytes')
        if field['field'] in CLONES or field.get('underlying_constructor', field['constructor']) == '0x70c610'
        else field for field in field_schema]
    with ARCHIVE.open('rb') as stream:
        small = SmallReads(stream)
        assert struct.unpack('<III', small.read(12)) == (0x1a434653, 4, 11011)
        index_raw = small.read(11011 * 12)
        assert codec.sha(index_raw) == INDEX_SHA
        index = dict(struct.iter_unpack('<QI', index_raw))
        used_tables = sorted({rows[str(skill)]['source_table'] for skill in selected})
        for table in used_tables:
            if table in lookup['tables']:
                metadata = lookup['tables'][table]
            else:
                saved = expanded['source']['tables'][table]
                metadata = dict(saved, archive_member=saved['member'], archive_length_offset=saved['archive_offset'])
            raw, original = decode_table(small, index, table, metadata)
            original['record_verification_scope'] = '仅闭包选中行的精确offset/length；未遍历该表其他记录'
            tables[table] = original
            for skill in sorted(selected):
                row = rows[str(skill)]
                if row['source_table'] != table:
                    continue
                body = raw[row['offset']:row['offset'] + row['length']]
                assert codec.sha(body) == row['sha256'], skill
                reader = Reader(body)
                decoded = reader.record(field_schema)
                assert reader.offset == len(body) and decoded['fields'] == row['fields'], skill
                assert decoded['fields']['m_nSkillID'] == skill
                assert codec.encode_row(normalized, decoded['fields']) == body, skill
                original_spans = {k: [a + row['offset'], b + row['offset']] for k, (a, b) in decoded['spans'].items()}
                assert all(original_spans[name] == span for name, span in row['field_byte_spans'].items())
                values, evidence = {}, {}
                for name in (*CATEGORY_FIELDS, 'm_iSkillCategoryId'):
                    values[name] = decoded['fields'][name]
                    a, b = original_spans[name]
                    chunk = raw[a:b]
                    fmt = '<' + ('I' + 'i' * len(values[name]) if name == 'm_nCategoryArray' else 'i')
                    args = (len(values[name]), *values[name]) if name == 'm_nCategoryArray' else (values[name],)
                    assert struct.pack(fmt, *args) == chunk
                    evidence[name] = dict(member_span=[a, b], raw_hex=chunk.hex(), sha256=codec.sha(chunk))
                matched = {cat: [dict(field=name, ordinal_zero_based=ordinal)
                    for name in CATEGORY_FIELDS
                    for ordinal, value in enumerate(values[name] if isinstance(values[name], list) else [values[name]])
                    if value == cat] for cat in CATEGORIES}
                output[skill] = dict(original_categories=values, category_field_evidence=evidence,
                    matched_categories={cat: hits for cat, hits in matched.items() if hits},
                    auxiliary_field_boundary='m_iSkillCategoryId原值单列；不把它混入m_nCategory1..4/m_nCategoryArray成员关系',
                    source_table=table, archive_member=original['member'],
                    record_ordinal_zero_based=row['record_ordinal_zero_based'],
                    original_member_offset=row['offset'], bytes=row['length'], sha256=row['sha256'],
                    retained_json_pointer='/skills/' + str(skill),
                    selected_rows_artifact_offset=len(packed), full_record_roundtrip=True,
                    original_fields_decoded=114, missing_category_fields=[])
                output[skill]['category_spans_recovered_from_exact_row'] = [name
                    for name in (*CATEGORY_FIELDS, 'm_iSkillCategoryId') if name not in row['field_byte_spans']]
                packed.extend(body)
    artifact = OUT / 'selected_skill_rows.bin'
    artifact.write_bytes(packed)
    return output, tables, codec.stamp_file(artifact), small.largest_read


def text_report(r):
    lines = [
        '四个选中Decorator的当前伙伴技能闭包category映射（2026-11-26）', '',
        '结论：四类均在当前伙伴实际引用技能的原m_nCategoryArray中出现；下列只是在本闭包中的资源成员映射，不是全游戏全集或实际效果触发证明。',
        f'范围：11基础伙伴+6晋升形态，17个NPC、16套AI、323个原动作、137个不同动作入口；沿原声明子技能和字面CastSkill闭包为{r["summary"]["closure_skills"]}个技能。',
        '复用companion_combat_sources_20261123.json的原NPC/AI动作及companion_skill_lookup_20261123.json的原行；',
        '其余动作的精确行复用既有partner_ai_skill_resources_20261124.json，不重跑其全表提取器。',
        '既有340行集合遗漏的20211309→20211310、20212609→20212610已沿原LogicFunc中的EventSource目标字面CastSkill补入；两个目标均已存在基础lookup。',
        '没有把子技能或CastSkill路径解释为立即施放、同时命中或特定时序。', '',
        '四个Decorator共享原category数组[318,322,316,320]，本轮只读上一阶段证据，不重跑Buff/Deco提取。',
    ]
    for cat in CATEGORIES:
        entry = r['categories'][cat]
        lines.append(f'category {cat}: {len(entry["skill_ids"])}个闭包技能，其中{len(entry["direct_action_skill_ids"])}个为直接AI动作入口。')
        lines.append('  原skill ID：' + ','.join(map(str, entry['skill_ids'])))
        lines.append('  逐伙伴/形态闭包命中数：' + '; '.join(f'{p["name"]}/{p["form"]}#{p["partner_id"]}={p["skill_count"]}' for p in entry['owner_counts']))
    lines += ['', '逐skill的伙伴/动作证据：']
    for skill, row in sorted(r['skills'].items()):
        owners = sorted({f'{o["name"]}/{o["form"]}#{o["partner_id"]}:NPC{o["npc_id"]}'
                         for ref in row['action_references'] for o in r['actions'][ref['action_id']]['owners']})
        actions = sorted({ref['action_id'] for ref in row['action_references']})
        lines.append(f'{skill} cats={json.dumps(row["original_categories"], ensure_ascii=False)}; owners=' + ','.join(owners) + '; actions=' + ','.join(actions))
    lines += [
        '', '覆盖与边界：',
        '四个目标category全部仅命中m_nCategoryArray；m_nCategory1..4没有这些值。m_iSkillCategoryId单列保留，不混用。',
        '唯一无四类命中的可达skill20211613：m_nCategory1..4全0，m_nCategoryArray=[]；这是真实空值，非缺字段。其原引用由20211601.LogicFunc的CastSkill到达。',
        '本闭包缺失技能ID=[]；六个类别相关字段均已从原行精确解码；缺类别字段=[]。',
        '所有342行的完整114字段都重解码对照并重编码一致，保留selected_skill_rows.bin及每行原成员offset/length/SHA；六类别字段共2052个跨度重编码一致。',
        '20211310/20212610的基础lookup仅保留33项字段跨度，六个类别字段值存在但未保留类别跨度；本轮从这两条精确原行补齐12个类别跨度。',
        '独立工具首次核验误要求旧lookup也有全部114项跨度而失败；修为逐项核对旧已存跨度，并从原行恢复完整跨度后通过。没有修改旧lookup。',
        '原载体只读取两精确SFC成员（gjhb与PartnerEquip），不遍历其中非闭包行；原AI/NPC只按现有范围mmap核验SHA和动作属性。',
        '323个动作及每skill到动作的路径逐条保留在evidence.json；category_members.json提供category→skill→伙伴/动作索引。',
        '17形态共享AI时保留各自伙伴归属（韩莹莹基础/晋升共享20211002），不按技能名称猜归属。',
        '当前combat JSON整文件与基础lookup所记历史引用SHA不同；不当成同一快照。本轮原NPC/16AI范围SHA和323动作逐项重核，不依赖历史整文件一致声明。',
        '', '仍未证明：',
        '这些category的全游戏技能全集、category名称/语义、运行时类别变更、field72处理器及概率/冷却/生命周期。',
        '原表成员关系不能证明Decorator已挂载或效果已执行；本轮不修改生产/规则，不启动游戏/服务/GM/Ghidra。',
        '无需为本映射补全更多全局技能；如后续实现需要触发语义，仍应取得field72消费者。',
        '', '复跑：E:/Python315/python.exe -B ' + str(Path(__file__).resolve()),
    ]
    return '\n'.join(lines) + '\n'


def audit_saved():
    report = json.loads((OUT / 'evidence.json').read_bytes())
    packed = (OUT / 'selected_skill_rows.bin').read_bytes()
    field_schema = schema()
    checked_paths = 0
    for skill_text, row in report['skills'].items():
        skill = int(skill_text)
        start = row['selected_rows_artifact_offset']
        body = packed[start:start + row['bytes']]
        assert codec.sha(body) == row['sha256']
        reader = Reader(body)
        decoded = reader.record(field_schema)
        assert reader.offset == len(body) and decoded['fields']['m_nSkillID'] == skill
        assert {k: decoded['fields'][k] for k in (*CATEGORY_FIELDS, 'm_iSkillCategoryId')} == row['original_categories']
        derived_edges, unknown = edges(skill, decoded['fields'])
        assert not unknown
        assert derived_edges == [edge for edge in report['skill_edges'] if edge['source_skill'] == skill]
        for ref in row['action_references']:
            at = report['actions'][ref['action_id']]['root_skill']
            for edge in ref['path']:
                assert edge['source_skill'] == at and edge in report['skill_edges']
                at = edge['target_skill']
            assert at == skill
            checked_paths += 1
    for cat in CATEGORIES:
        expected = sorted(int(skill) for skill, row in report['skills'].items()
            if cat in row['original_categories']['m_nCategoryArray'] or
               any(row['original_categories'][name] == cat for name in CATEGORY_FIELDS[:-1]))
        assert expected == report['categories'][str(cat)]['skill_ids']
    return dict(persisted_skill_rows_redecoded=len(report['skills']),
        persisted_action_paths_verified=checked_paths, categories_recomputed=4,
        exact_original_edge_lists_verified=True, no_global_universe_claim=True)


def main():
    OUT.mkdir(exist_ok=True)
    paths = {key: HERE / filename for key, filename in (
        ('combat', 'companion_combat_sources_20261123.json'),
        ('lookup', 'companion_skill_lookup_20261123.json'),
        ('expanded', 'partner_ai_skill_resources_20261124.json'),
        ('base', 'PartnerTable_0_rows.json'), ('advanced', 'PartnerAdvancedTable_0_rows.json'))}
    before = {key: codec.stamp_file(path) for key, path in paths.items()}
    inputs = {key: json.loads(path.read_bytes()) for key, path in paths.items()}
    combat, lookup, expanded = inputs['combat'], inputs['lookup'], inputs['expanded']
    assert before['lookup']['sha256'] == expanded['source']['existing_lookup_sha256']
    previous = HERE / 'partner_selected_effect_definitions_20261126'
    old_manifest = json.loads((previous / 'manifest.json').read_bytes())
    old_files = old_manifest['files'] + [codec.stamp_file(previous / 'manifest.json')]
    for artifact in old_files:
        assert codec.stamp_file(Path(artifact['path'])) == artifact
    old = json.loads((previous / 'evidence.json').read_bytes())
    decorators = {}
    for identifier in (11300013, 11300025, 11301046, 11301058):
        row = old['definitions']['deco_partner']['rows'][str(identifier)]
        assert row['fields']['m_nSkillCategoryArray'] == list(CATEGORIES)
        decorators[identifier] = dict(category_field='m_nSkillCategoryArray', values=list(CATEGORIES),
            evidence=str(previous / 'evidence.json'), json_pointer=f'/definitions/deco_partner/rows/{identifier}',
            original_member=old['definitions']['deco_partner']['source']['member'],
            original_row_offset=row['offset'], row_sha256=row['sha256'],
            category_span=row['spans']['m_nSkillCategoryArray'])
    rows = dict(lookup['skills'])
    overlap = set(rows) & set(expanded['skills'])
    assert all(rows[key]['fields'] == expanded['skills'][key]['fields'] and
               rows[key]['sha256'] == expanded['skills'][key]['sha256'] for key in overlap)
    rows.update(expanded['skills'])
    actions, owners, ai_proofs = actions_and_owners(combat, {k: inputs[k] for k in ('base', 'advanced')})
    assert {ai_id: sorted({a['params'][0] for a in ai['actions']}) for ai_id, ai in combat['partner_ai'].items()} == expanded['action_roots_by_ai']
    roots, selected, missing, graph, dynamic, action_paths = closure(actions, rows)
    field_schema = schema()
    skills, tables, row_artifact, largest_read = verify_exact_rows(rows, selected, lookup, expanded, field_schema)
    for skill, record in skills.items():
        record['action_references'] = action_paths[skill]
        record['direct_ai_root'] = skill in roots
        record['retained_sources'] = [dict(path=str(paths[key]), json_pointer='/skills/' + str(skill))
            for key in ('lookup', 'expanded') if str(skill) in inputs[key]['skills']]
        assert action_paths[skill], ('no owner path', skill)
    categories = {}
    for cat in CATEGORIES:
        ids = sorted(skill for skill, row in skills.items() if cat in row['matched_categories'])
        counts = Counter()
        for skill in ids:
            owners_for_skill = {(o['partner_id'], o['form'], o['name'])
                for ref in action_paths[skill] for o in actions[ref['action_id']]['owners']}
            counts.update(owners_for_skill)
        categories[cat] = dict(skill_ids=ids, direct_action_skill_ids=sorted(roots & set(ids)),
            matched_fields=sorted({hit['field'] for skill in ids for hit in skills[skill]['matched_categories'][cat]}),
            owner_counts=[dict(partner_id=pid, form=form, name=name, skill_count=count)
                          for (pid, form, name), count in sorted(counts.items())],
            members={skill: dict(original_categories=skills[skill]['original_categories'],
                matches=skills[skill]['matched_categories'][cat],
                action_references=action_paths[skill], source_table=skills[skill]['source_table'],
                original_member_offset=skills[skill]['original_member_offset'], row_sha256=skills[skill]['sha256']) for skill in ids})
    result = dict(schema='partner-selected-decorator-categories-20261126-v1', decorators=decorators,
        scope='当前基础/晋升伙伴原NPC到AI动作及原声明子技能/字面CastSkill闭包；不是全游戏类别全集。',
        inputs=before, sources=dict(tables=tables, archive_path=str(ARCHIVE), archive_index_sha256=INDEX_SHA,
            schema=codec.stamp_file(BUSINESS / 'static/mall/fashion_resources/skill_element_binary_field_order_v2_20261112.json'),
            original_ai_ranges=ai_proofs, selected_original_rows=row_artifact,
            parser=codec.stamp_file(BUSINESS / 'static/mall/fashion_resources/parse_skill_logical_source.py'),
            reused_encoder=codec.stamp_file(HERE / 'partner_effect_source_recovery_20261126.py'),
            exact_member_decoder=codec.stamp_file(HERE / 'extract_partner_ai_skills.py')),
        summary=dict(partner_forms=sum(len(values) for values in owners.values()), npc_count=len(combat['partner_npcs']),
            ai_count=len(owners), original_actions=len(actions), action_roots=len(roots), closure_skills=len(selected),
            per_category={cat: len(row['skill_ids']) for cat, row in categories.items()},
            no_target_category_skills=sorted(skill for skill, row in skills.items() if not row['matched_categories']),
            base_lookup_action_roots=len(roots & {int(k) for k in lookup['skills']}),
            prior_expanded_closure_rows=len(expanded['skills']),
            literal_cast_additions_to_prior_expanded=sorted(selected - {int(k) for k in expanded['skills']})),
        categories=categories, skills=skills, actions=actions, skill_edges=[e for items in graph.values() for e in items],
        missing_skill_ids=sorted(missing), nonliteral_CastSkill=dynamic, missing_category_fields=[],
        closure_boundary=dict(global_category_universe_claimed=False, unrelated_skill_tables_opened=0,
            other_rows_in_used_tables_traversed=0, execution_order_inferred=False,
            retained_path_scope='每动作到每可达skill保留一条最短引用路径；不穷举多路径，也不推断执行时序。',
            categories_absent_does_not_prove_no_effect=True, runtime_integration=False),
        input_identity_boundary=dict(current_combat_sha256=before['combat']['sha256'],
            lookup_historical_combat_reference=lookup['sources']['tablebin_reference'],
            same_whole_combat_snapshot=before['combat']['sha256'] == lookup['sources']['tablebin_reference']['sha256'],
            original_bounded_npc_and_ai_reverified=True),
        parser_development_observations=[dict(observed_failure='首次运行在全字段跨度与旧field_byte_spans字典相等断言处失败。',
            reason='20211310/20212610旧lookup仅保留33项跨度，类别值已存在但六类别跨度不在所存子集中。',
            correction='逐项对照旧有跨度；按原schema重解码精确原行恢复114项跨度，不用缺省值，不改旧lookup。')])
    assert len(selected) == 342 and not missing and not dynamic
    assert result['summary']['per_category'] == {318: 159, 322: 39, 316: 88, 320: 55}
    assert result['summary']['no_target_category_skills'] == [20211613]
    assert all(row['matched_fields'] == ['m_nCategoryArray'] for row in categories.values())
    assert all(codec.stamp_file(path) == before[key] for key, path in paths.items())
    assert all(codec.stamp_file(Path(artifact['path'])) == artifact for artifact in old_files)
    result['validation'] = dict(exact_original_records_redecoded_and_reencoded=len(skills),
        original_category_spans_verified=len(skills) * 6, original_action_records_verified=len(actions),
        source_member_count=len(tables), missing_target_categories=[cat for cat, row in categories.items() if not row['skill_ids']],
        previous_effect_deliverables_unchanged=True, previous_effect_extraction_rerun=False,
        input_files_unchanged=True, largest_archive_physical_read=largest_read,
        target_process_starts=0, production_modified=False, existing_tests_modified=False)
    evidence = save('evidence.json', result)
    save('category_members.json', dict(categories=categories, actions=actions, closure_boundary=result['closure_boundary']))
    (OUT / 'findings.txt').write_text(text_report(result), encoding='utf8')
    saved = json.loads(evidence.read_bytes())
    assert saved['summary']['closure_skills'] == 342
    assert {int(k): len(v['skill_ids']) for k, v in saved['categories'].items()} == result['summary']['per_category']
    assert codec.stamp_file(Path(row_artifact['path'])) == row_artifact
    summary = dict(result['summary'], **result['validation'], evidence=codec.stamp_file(evidence),
                   saved_output_verification=audit_saved())
    save('verification.json', summary)
    (OUT / 'run.log').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    files = [Path(__file__).resolve()] + [OUT / name for name in ('evidence.json', 'category_members.json',
        'findings.txt', 'selected_skill_rows.bin', 'verification.json', 'run.log')]
    save('manifest.json', dict(files=[codec.stamp_file(path) for path in files], manifest_path=str(OUT / 'manifest.json')))
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    if sys.argv[1:] == ['--verify']:
        print(json.dumps(audit_saved(), ensure_ascii=False))
    else:
        assert not sys.argv[1:], '只支持无参数提取或--verify核验已有交付'
        main()
