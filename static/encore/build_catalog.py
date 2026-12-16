"""汇总原生返场三表，保留来源和缺失的历史引用。"""
from pathlib import Path
import hashlib
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
snapshot = HERE / 'table_snapshot.json'
document = json.loads(snapshot.read_text(encoding='utf8'))
if document['capture_complete'] is not True or document['read_only'] is not True:
    raise ValueError('必须使用完整的只读原生表快照')
tables = document['decoded_tables']
sources = {'table_snapshot.json': hashlib.sha256(snapshot.read_bytes()).hexdigest()}
comparison = {}
for name, table in (('main', 'FashionEncoreSalesMainTable'),
                    ('activity', 'FashionEncoreSalesActivityTable'),
                    ('wish', 'FashionEncoreSalesXuyuanTable')):
    path = HERE / (table + '.xml')
    raw = path.read_text(encoding='utf8')
    root = ET.fromstring(re.sub(r'\s+\[[^\]]+\]="[^"]*"', '', raw))
    rows = [entry.attrib for entry in root.iter('m_Items') if 'nID' in entry.attrib or 'nId' in entry.attrib]
    original = {int(row.get('nID', row.get('nId'))): row for row in rows}
    runtime = {row['nId']: row for row in tables[name]['rows']}
    if set(original) - set(runtime):
        raise ValueError(('原资源行未出现在运行时表中', name))
    differences = []
    obsolete = set()
    comparison[name] = dict(xml_rows=len(original), runtime_rows=len(runtime), runtime_added_ids=sorted(set(runtime)-set(original)), differences=differences)
    for key in original:
        row = runtime[key]
        for field, value in original[key].items():
            if field in ('nID', 'nId', 'm_enumQuality'):
                continue
            field = {'nOneSSRId': 'nOneSSRIdArray', 'nOneSSRIdRatio': 'nOneSSRIdRatioArray'}.get(field, field)
            if field not in row:
                obsolete.add(field)
                continue
            if field == 'sDesc':
                value = ''.join(value.split())
                actual = ''.join(row[field].split())
            elif type(row[field]) is bool:
                value = value in ('1', 'TRUE', 'true')
                actual = row[field]
            elif type(row[field]) is int:
                value = int(value)
                actual = row[field]
            elif type(row[field]) is list:
                value = [int(v) for v in value.split(';') if v]
                actual = row[field]
            else:
                actual = row[field]
            if actual != value:
                differences.append(dict(id=key, field=field, xml=value, runtime=actual))
    comparison[name]['xml_only_fields'] = sorted(obsolete)
    sources[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()

main = {str(row['nId']): row for row in tables['main']['rows']}
activities = tables['activity']['rows']
wishes = tables['wish']['rows']
phase = max(row['nNumber'] for row in activities)
current = {row['nMainCfgID'] for row in activities if row['nNumber'] == phase}
current.update(row['nMainCfgID'] for row in wishes if row['nNumber'] == phase)
if any(str(key) not in main for key in current):
    raise ValueError('当前返场期次引用了缺失的外观')
catalog = dict(schema='tianya-original-fashion-encore-v1', sources=sources,
    original_xml_comparison=comparison,
    exe_sha256=document['exe_sha256'], main=main, activities=activities, wishes=wishes,
    latest_phase=phase,
    missing_historical_ids=sorted({row['nMainCfgID'] for row in activities + wishes if str(row['nMainCfgID']) not in main}),
    unresolved=['拼图逐阶段服务端概率；m_PuzzleGroup只给出组编号'])
(HERE / 'runtime_catalog.json').write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding='utf8')
print('完成原始XML对照；共有字段差异', sum(len(v['differences']) for v in comparison.values()), '；采用当前运行时表：外观', len(main), '活动关联', len(activities), '许愿候选', len(wishes), '最新期次', phase)
