"""复核单移动组回包依据：安装包、既有采集及历史消费者代码。"""
import hashlib
import json
from pathlib import Path
import struct

from static.skill_semantics import audit_taibai_fenglei_behavior_source as source

ROOT = Path(__file__).resolve().parents[2]


def audit():
    setup = source.audit()
    base = source.source.base
    schemas = setup['schemas']
    for member, kind, start, end in (
        ('m_vecDisappearSet', 'disappear', 0x4a4b1f0, 0x4a4bbee),
        ('m_vecHitUpBehaviorSet', 'hit_up', 0x4a39c50, 0x4a3a5fa),
    ):
        base.SCHEMAS[kind] = base.normalize(kind, source.source.native_schema(start, end))
        base.ATOM_TYPES[member] = kind
        schemas[kind] = dict(start=hex(start), end=hex(end), fields=base.SCHEMAS[kind],
            sha256=hashlib.sha256(source.source.captured.rd(start, end-start)).hexdigest())
    rows = []
    with source.source.ARCHIVE.open('rb') as stream:
        entries, index = source.source.archive_index(stream)
        raw, origin = source.source.member(stream, entries, 'Data.Table.SkillBehavior.MenPai.SkillBehaviorZW', True)
    for behavior, offset, length in ((181022, 47997, 5208), (181060, 215296, 2136)):
        marker = struct.pack('<Hi', len(base.SCHEMAS['skill']), behavior)
        assert raw.count(marker) == 1 and raw.index(marker) == offset
        reader = source.Reader(raw, offset)
        row = reader.record('skill')
        assert reader.offset == offset + length and raw[reader.offset:reader.offset+2] == marker[:2]
        element, = [el for el in row['mBehaviorElements'] if el['mElementUsage'] == 1]
        attacker, = [case for case in element['mAttackerInfos'] if case['m_eStrikeType'] == 0]
        case, = attacker['mBehaviorCases']
        atom = case['mBehaviorAtom']
        dash, = atom['m_vecDashBehaviorSet']
        distance, rotation, reference = (-300, 0, 1) if behavior == 181022 else (400, 180, 0)
        assert (dash['m_eType'], dash['m_eTarget'], dash['m_fDis'], dash['m_fRotateAngle'],
                dash['m_eRefPosType'], dash['m_bIgnoreBlock']) == (5, 1, distance, rotation, reference, 0)
        for field in ('m_vecMoveBehaviorSet', 'm_vecMove3DBehaviorSet', 'm_vecCurveBeheaviorSet',
                      'm_kAdjustMoveBehaviorSet', 'm_vecAirDashBehaviorSet', 'm_vecJumpBehaviorSet',
                      'm_vecDJMoveBehaviorSet', 'm_vecSlideBehaviorSet', 'm_vecSmashBehaviorSet'):
            assert atom[field] == [], (behavior, field)
        rows.append(dict(row=row, next_id=struct.unpack_from('<i', raw, reader.offset+2)[0],
            selected_usage=1, selected_strike_type=0, selected_dash=dash, selected_movement_groups=1))

    path = ROOT / 'static/careers/all_motion_candidate_plan.json'
    captured = path.read_bytes()
    assert hashlib.sha256(captured).hexdigest() == 'b30e6b4ca4b1b42ca7305c5faa866d18614893894f5f2fdd32cc333590ca0424'
    candidates = [row for row in json.loads(captured)['rows'] if row['skill'] in (18105001, 18106001, 16103001, 16112001)]
    assert len(candidates) == 4
    for row in candidates:
        case, = row['defaultCases']
        group, = case['groups']
        assert set(group['members']) == {event['pointer'] for event in row['events']}
        assert row['adjust'] == [] and row['native_omitted_events'] == []
    code = []
    for start, size in ((0x3714F70, 0x4e), (0x3715546, 0x39), (0x49E5036, 0x8b)):
        data = source.source.captured.rd(start, size)
        code.append(dict(va=hex(start), bytes=data.hex(), sha256=hashlib.sha256(data).hexdigest()))
    assert source.source.captured.rd(0x3714f70, 4).hex() == '418d4701'
    assert source.source.captured.rd(0x3714f84, 3).hex() == '4403c0'
    assert source.source.captured.rd(0x3715546, 5).hex() == '448b7c2460'
    files = ('static/careers/all_motion_candidate_plan.json',
             'static/movement/roll_path_consumer_model_20261103.py',
             'static/movement/roll_path_consumer_native_20261103.txt',
             'static/skill_semantics/audit_school_single_motion_source.py',
             'static/skill_semantics/audit_taibai_fenglei_behavior_source.py',
             'static/skill_semantics/audit_taibai_yanhui_behavior_source.py')
    return dict(schema='school-single-movement-group-source-v1', date='2026-12-05',
        source=origin, archive_index_sha256=index, rows=rows, schemas=schemas,
        historical_capture=setup['historical_capture'], capture_sha256=setup['capture_sha256'],
        captured_default_groups=candidates, native_group_consumer=code,
        source_sha256={p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
        conclusion='原消费者每个移动组读取path[index+ordinal+1]；所列默认行为只有一个组。四点仍用于地形与阻挡裁剪，回包只发送裁剪后的起点和终点。',
        boundaries=['181022只采用routine0x101默认strike0；strike1的-250厘米不擅自映射为微明。',
                    '道生、苍龙、燕回分组使用已保存的原生对象采集；181022、离渊同时重新完整解析安装包行为行。',
                    '未扩展至翻滚、微明绕身或其他未证明组数的路径。',
                    '自有离线解析与历史采集，不是当前客户端运行观测或REA Evidence。'],
        runtime_observed=False, client_started=False, real_character_modified=False)


if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
