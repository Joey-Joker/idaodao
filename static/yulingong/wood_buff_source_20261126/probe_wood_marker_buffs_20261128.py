"""只解码两个已保存 BuffLogical row_hex，不读取 archive 或扫描全表。"""
from pathlib import Path
import ast
import hashlib
import json
import struct
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
CORE = HERE.parents[2]
FASHION = CORE / 'static/mall/fashion_resources'
sys.path.insert(0, str(FASHION))
from parse_skill_logical_source import Reader

EVIDENCE = HERE / 'wood_buff_source_evidence.json'
SCHEMA_EVIDENCE = HERE / 'wood_buff_schema_reuse_20261128.json'
READER_SOURCE = HERE / 'probe_wood_buff_schema_reuse_20261128.py'
WOOD_PLAIN = HERE / 'BuffLogical_YLG_S4.decrypted.bin'
OUTPUT = HERE / 'wood_marker_buffs_20261128.json'
CALLBACKS = (
    'ShowIconFunc', 'ShowBehaviorFunc', 'SkillOutFunc', 'CanUseItemFunc',
    'BuffOutFunc', 'SetDisapperableFunc', 'PersistFunc',
    'BreakSkillBehaviorFunc', 'BuffInFunc',
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load_verified_reader():
    tree = ast.parse(READER_SOURCE.read_text(encoding='utf-8'), filename=str(READER_SOURCE))
    class_node = next(node for node in tree.body
                      if isinstance(node, ast.ClassDef) and node.name == 'BuffReader')
    namespace = {'Reader': Reader}
    exec(compile(ast.Module(body=[class_node], type_ignores=[]),
                 str(READER_SOURCE) + ':BuffReader', 'exec'), namespace)
    return namespace['BuffReader']


def source_ref(path):
    raw = path.read_bytes()
    return dict(path=str(path.relative_to(CORE)), bytes=len(raw), sha256=sha(raw))


def main():
    inputs = (EVIDENCE, SCHEMA_EVIDENCE, READER_SOURCE, WOOD_PLAIN)
    before = {str(path): source_ref(path) for path in inputs}
    evidence = json.loads(EVIDENCE.read_bytes())
    schema_evidence = json.loads(SCHEMA_EVIDENCE.read_bytes())
    if len(schema_evidence['field_order']) != 34:
        raise ValueError('已核验 Buff field_order 不再是34字段')
    fields = schema_evidence['field_order']
    if [field['field'] for field in fields if field['field'].endswith('Func')] != list(CALLBACKS):
        raise ValueError('已核验的九个 QS 字段名或顺序不符')
    reader_class = load_verified_reader()

    candidates = {row['id']: row for row in evidence['target_row_candidates']}
    alienworld = next(row for row in evidence['id_982216_lookup']['matches']
                      if row['id'] == 982216
                      and row['object'] == 'Data.Table.BuffLogical.BuffLogical_AlienWorld')
    sources = (
        ('wood_ylg_s4', 769356, candidates[769356],
         'sha256', 'row_offset', 'row_end'),
        ('bufflogical_alienworld', 982216, alienworld,
         'row_sha256', 'row_offset', 'row_end'),
    )
    rows = []
    for source_name, ident, retained, digest_key, start_key, end_key in sources:
        raw = bytes.fromhex(retained['row_hex'])
        start, end = retained[start_key], retained[end_key]
        expected_sha = retained[digest_key]
        if end - start != len(raw) or sha(raw) != expected_sha:
            raise ValueError('row_hex 长度、范围或原始行摘要不符: ' + str(ident))
        if source_name == 'wood_ylg_s4':
            plain = WOOD_PLAIN.read_bytes()
            if sha(plain) != evidence['decrypted']['sha256'] or plain[start:end] != raw:
                raise ValueError('769356 row_hex 与已保存明文精确范围不符')

        parsed = reader_class(raw).record(fields)
        values = parsed['fields']
        if (parsed['offset'] != 0 or parsed['length'] != len(raw)
                or parsed['sha256'] != expected_sha or values['dwBuffID'] != ident):
            raise ValueError('字段解析未精确结束或 dwBuffID/sha 不符: ' + str(ident))
        id_span = parsed['spans']['dwBuffID']
        if raw[slice(*id_span)] != struct.pack('<I', ident):
            raise ValueError('dwBuffID 原始字段字节不符: ' + str(ident))
        nonnull_callbacks = [name for name in CALLBACKS if values[name] is not None]
        if nonnull_callbacks:
            raise ValueError('发现非空 QS 回调: ' + str(ident) + ' ' + str(nonnull_callbacks))

        rows.append(dict(
            source=source_name, declared_object=retained.get('object'),
            original_range=dict(start=start, end_exclusive=end, bytes=len(raw)),
            sha256=expected_sha, raw_hex=raw.hex(),
            parsed_range=dict(start=parsed['offset'], end_exclusive=parsed['length'],
                              consumed_bytes=parsed['length']),
            fields=values, spans=parsed['spans'],
            qs=dict(fields=list(CALLBACKS), nonnull=[], all_empty=True),
            behavior_edge=dict(dwBuffID=values['dwBuffID'], dwBehaviorID=values['dwBehaviorID'],
                               edge_present=values['dwBehaviorID'] != 0,
                               field_span=list(parsed['spans']['dwBehaviorID'])),
        ))

    after = {str(path): source_ref(path) for path in inputs}
    if before != after:
        raise ValueError('只读输入在探测期间发生变化')
    ylg, alien = rows
    result = dict(
        schema='original-wood-marker-buff-rows-v1',
        method='只解析既有证据中的两个 row_hex；BuffReader 类与34字段序复用已核验 schema probe；不读取 archive、不扫描全表。',
        inputs=before,
        rows=rows,
        findings=[
            dict(id=769356, values={name: ylg['fields'][name] for name in
                 ('sName', 'sDesc', 'sPic', 'bShow', 'bShowTipBuffSrc', 'dwBehaviorID')},
                 conclusion='本行保存标签/说明/图标字符串，bShow=0，九个QS为空且dwBehaviorID=0；没有由本行指向BuffBehavior的边。'),
            dict(id=982216, values={name: alien['fields'][name] for name in
                 ('sName', 'sDesc', 'sPic', 'bShow', 'bShowTipBuffSrc', 'bDebuff', 'dwBehaviorID')},
                 conclusion='本行保存说明/图标字符串，bShow=1、bDebuff=1，九个QS为空且dwBehaviorID=0；没有由本行指向BuffBehavior的边。'),
            '两行在此34字段记录内仅观察到标签/提示及标志数据；不能据此证明运行时效果仅限UI，也不能排除记录外的原生处理。',
        ],
        validation=dict(rows_decoded=2, schema_fields=34, qs_fields_per_row=9,
                        nonnull_qs=0, nonzero_dwBehaviorID_edges=0,
                        exact_row_end_id_and_sha_verified=True,
                        ylg_row_matches_saved_plain=True, archive_read=False,
                        full_table_parse=False, inputs_unchanged=True),
    )
    with OUTPUT.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(dict(output=str(OUTPUT),
                          rows=[dict(id=row['fields']['dwBuffID'],
                                     dwBehaviorID=row['fields']['dwBehaviorID'],
                                     name=row['fields']['sName'], desc=row['fields']['sDesc'],
                                     icon=row['fields']['sPic'],
                                     row_range=[row['original_range']['start'],
                                                row['original_range']['end_exclusive']],
                                     bytes=row['original_range']['bytes'], sha256=row['sha256'])
                                     for row in rows],
                          validation=result['validation']), ensure_ascii=False))


if __name__ == '__main__':
    main()
