"""沿已保存的 764017 -> 764015 字段边，定向提取原始 BuffBehavior。"""
from pathlib import Path
import hashlib
import json
import re
import struct
import sys

CORE = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
FASHION = CORE / 'static/mall/fashion_resources'
sys.path.insert(0, str(CORE))
from Crypto.Cipher import AES
from static.mall.fashion_resources import parse_cylinder_serialized_behaviors as behavior
from static.mall.fashion_resources.parse_skill_logical_source import Reader as TableReader
from static.yulingong.wood_buff_source_20261126 import extract_wood_buff_source_20261126 as source

OBJECT = 'Data.Table.BuffBehavior.BuffBehavior_YLG_S4'
MEMBER = r'Cache\Data\Table\BuffBehavior\BuffBehavior_YLG_S4.bin'
OUTPUT = HERE / 'wood_buff_behavior_764015_20261128.json'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    existing = (
        'BuffLogical.root.xml', 'BuffLogical_YLG_S4.original.bin',
        'BuffLogical_YLG_S4.decrypted.bin', 'extract_wood_buff_source_20261126.py',
        'inspect_wood_buff_readability_20261127.py',
        'probe_wood_buff_schema_reuse_20261128.py',
        'wood_buff_schema_reuse_20261128.json',
        'wood_buff_source_contract_20261126.txt', 'wood_buff_source_evidence.json',
    )
    dependencies = (
        'recover_cylinder_behavior_originals.py',
        'build_cylinder_original_behavior_facts.py',
        'cylinder_Data_Table_BuffBehavior.original.xml',
        'cylinder_behavior_original_carriers_20261112.json',
        'parse_cylinder_serialized_behaviors.py', 'parse_skill_logical_source.py',
        'cylinder_binary_reflection_schemas_20261112.json',
        'cylinder_extra_reflection_schemas_20261112.json',
    )
    tracked = [HERE / name for name in existing] + [FASHION / name for name in dependencies]
    tracked.append(Path(__file__).resolve())
    inputs = {str(path): dict(bytes=path.stat().st_size, sha256=digest(path.read_bytes()))
              for path in tracked}
    edge_path = HERE / 'wood_buff_schema_reuse_20261128.json'
    edge_raw = edge_path.read_bytes()
    if digest(edge_raw) != 'ac687e5eea5b93f0f909b421ea68e76bf0e8b2f3aad04f88f5c19fb1901d82b6':
        raise ValueError('已保存的字段边证据发生变化')
    edge = next(row for row in json.loads(edge_raw)['rows'] if row['id'] == 764017)
    if edge['fields']['dwBehaviorID'] != 764015:
        raise ValueError('字段边不再是 764017 -> 764015')

    manifest = json.loads((FASHION / 'cylinder_behavior_original_carriers_20261112.json').read_bytes())
    root_record = next(row for row in manifest['records'] if row['object'] == 'Data.Table.BuffBehavior')
    saved_root = (FASHION / root_record['file']).read_bytes()
    if digest(saved_root) != root_record['sha256']:
        raise ValueError('原 BuffBehavior 根表副本摘要不符')
    refs = [value.decode('ascii') for value in re.findall(rb'RefObj="([^"]+)"', saved_root)]
    if OBJECT not in refs:
        raise ValueError('原根表未声明目标分表')

    with source.ARCHIVE.open('rb') as stream:
        header = struct.unpack('<III', stream.read(12))
        if header != (0x1a434653, 4, 11011):
            raise ValueError('TableBin SFC 头不符')
        index_raw = stream.read(header[2] * 12)
        if len(index_raw) != manifest['index_bytes'] or digest(index_raw) != manifest['index_sha256']:
            raise ValueError('已有 SFC 索引摘要不符')
        index = dict(struct.iter_unpack('<QI', index_raw))
        root_offset, root_comp, root = source.read_member(stream, index, root_record['path'])
        if (root != saved_root or root_offset != root_record['offset']
                or digest(root_comp) != root_record['compressed_sha256']):
            raise ValueError('archive 根表与已有载体证据不符')
        offset, compressed, encoded = source.read_member(stream, index, MEMBER)

    prefix = b'\x0cBuffBehavior'
    if not encoded.startswith(prefix):
        raise ValueError('BuffBehavior 外层类型不符')
    iv = (b'0' + prefix[1:]).ljust(16, b'\0')[:16]
    encrypted = encoded[len(prefix) + 384:]
    if not encrypted or len(encrypted) % AES.block_size:
        raise ValueError('CBC 密文边界不符')
    padded = AES.new(source.KEY, AES.MODE_CBC, iv=iv).decrypt(encrypted)
    padding = padded[-1]
    if not 1 <= padding <= 16 or padded[-padding:] != bytes([padding]) * padding:
        raise ValueError('严格 PKCS7 校验失败')
    plain = padded[:-padding]
    if digest(plain) != 'abcdedd7eb741304880fe84e004ae6f4e79d9c2683c15d8fd1c45987902dd8e9':
        raise ValueError('目标分表明文摘要不符')
    header_reader = TableReader(plain)
    header_reader.prefix('BuffBehavior')
    header_reader.prefix('BuffBehavior')
    header_reader.count(1)
    row_count = header_reader.scalar('I')
    if row_count != 84:
        raise ValueError('目标分表声明行数不符')
    footer_start = plain.rindex(b'\x10QSSplitTableBase')
    footer = TableReader(plain, footer_start)
    footer.prefix('QSSplitTableBase')
    footer.count(1)
    if footer.scalar('I') != 0:
        raise ValueError('split-table 尾部值不符')
    footer.prefix('GameObj')
    footer.count(2)
    footer_object, footer_flags = footer.string(), footer.scalar('I')
    if footer_object != OBJECT or footer_flags != 0x600c00 or footer.offset != len(plain):
        raise ValueError('对象尾部或 EOF 不符')

    marker = struct.pack('<I', 764015)
    id_offset = plain.find(marker)
    if id_offset < 0 or plain.find(marker, id_offset + 1) >= 0:
        raise ValueError('目标 ID 必须在此唯一分表中仅出现一次')
    start = id_offset - 2
    reader = behavior.Reader(plain, start)
    row = reader.record('buff_element')
    end = reader.offset
    if (row['mID'] != 764015 or (start, end) != (34478, 36107)
            or row['_serialized_sha256'] != 'a19bbef0785fbcee3622b73515c4b6bc94d8491e184a4a63eca96240e9cba923'):
        raise ValueError('完整原行边界或摘要不符')
    next_field_count, next_id = struct.unpack_from('<HI', plain, end)
    if next_field_count != 5 or next_id != 764016 or end >= footer_start:
        raise ValueError('紧邻下一行的头边界不符')

    vector_names = [field['field'] for field in behavior.SCHEMAS['buff_atom']]
    phase_summary = []
    for case_index, case in enumerate(row['mBehaviorCases']):
        for phase in ('addSection', 'persistSection', 'removeSection'):
            atom = case[phase]
            nonempty = {name: len(atom[name]) for name in vector_names if atom[name]}
            phase_summary.append(dict(
                case_index=case_index, phase=phase,
                offset=atom['_serialized_offset'], bytes=atom['_serialized_bytes'],
                sha256=atom['_serialized_sha256'], vector_fields=len(vector_names),
                empty_vectors=len(vector_names) - len(nonempty),
                nonempty_vectors=nonempty, event_count=sum(nonempty.values()),
            ))
            case[phase] = {name: value for name, value in atom.items()
                           if name.startswith('_serialized_') or value}

    schema_evidence = {}
    schema_sources = {}
    for filename in ('cylinder_binary_reflection_schemas_20261112.json',
                     'cylinder_extra_reflection_schemas_20261112.json'):
        for kind, definition in json.loads((FASHION / filename).read_bytes()).items():
            schema_sources[kind] = (filename, definition)
    for kind in ('buff_element', 'buff_case', 'buff_atom', 'effect', 'random_range',
                 'rotation_blend', 'translate_blend', 'scale_blend'):
        filename, definition = schema_sources[kind]
        schema_evidence[kind] = dict(
            source=filename, normalized_fields=len(behavior.SCHEMAS[kind]),
            registration={name: value for name, value in definition.items() if name != 'fields'},
        )
        if kind in ('buff_element', 'buff_case'):
            schema_evidence[kind]['fields'] = behavior.SCHEMAS[kind]

    changed = [str(path) for path in tracked
               if digest(path.read_bytes()) != inputs[str(path)]['sha256']]
    if changed:
        raise ValueError('只读输入发生变化: ' + ', '.join(changed))
    result = dict(
        schema='original-wood-buffbehavior-764015-v1', inputs=inputs,
        edge=dict(source=str(edge_path), buff_id=764017, field='dwBehaviorID',
                  value=764015, field_span=edge['spans']['dwBehaviorID'],
                  logical_row_sha256=edge['sha256'], reused_saved_result_only=True),
        archive=dict(path=str(source.ARCHIVE), header=list(header),
                     index_bytes=len(index_raw), index_sha256=digest(index_raw)),
        root=dict(path=root_record['path'], archive_offset=root_offset,
                  sha256=digest(root), references=len(refs), declared_object=OBJECT),
        member=dict(path=MEMBER, path_hash=f'{source.path_hash(MEMBER):016x}',
                    archive_offset=offset, compressed_bytes=len(compressed),
                    compressed_sha256=digest(compressed), encoded_bytes=len(encoded),
                    encoded_sha256=digest(encoded), plaintext_bytes=len(plain),
                    plaintext_sha256=digest(plain), declared_rows=row_count,
                    footer_offset=footer_start, footer_object=footer_object,
                    footer_flags=hex(footer_flags), footer_hex=plain[footer_start:].hex(),
                    footer_ends_at_eof=True),
        decoding=dict(algorithm='AES-128-CBC', skipped_signature_bytes=384,
                      iv_hex=iv.hex(), strict_pkcs7=True, duplicated_class_prefix=True,
                      rsa_signature_verified=False),
        schema_reuse=schema_evidence,
        row=dict(offset=start, end_exclusive=end, bytes=end-start,
                 sha256=digest(plain[start:end]), raw_hex=plain[start:end].hex(), fields=row),
        phase_summary=phase_summary,
        next_row_header=dict(offset=end, field_count=next_field_count, id=next_id,
                             header_hex=plain[end:end+6].hex(), full_row_parsed=False),
        omission='仅省略 add/persist/removeSection 内的空事件向量；其余字段和原行 hex 全保留。',
        findings=[
            '764017.dwBehaviorID=764015 来自已有解析 JSON；本 probe 未重跑 BuffLogical 34 字段解析。',
            '764015 原名为乾金环被困特效；仅记录原字符串，不据此定义捕获玩法。',
            '一个 case：enSex=0，三种 size 标记均为1，bRedoAddWhenAddLayer=0。',
            'add/remove 各94个事件向量全空；persist 只有 m_vecEffectBehaviorSet 一条。',
            '唯一 Effect 的 mEnable=1、fxName=yyptl_clh_atk07a、delayTime=0、m_fLeftTime=0。',
            'fSampDistance=1000 是独立字段原值，不能当作延迟1000。',
        ],
        unknowns=[
            'enSex、targetRole 等枚举值的原生语义未追踪。',
            '对象尾部 flags 原值为0x600c00；未解释各位含义。',
            '零时间值的运行时约定、真实持续时间与特效生命周期尚无运行时证据。',
            '此客户端 BuffBehavior 配置不能证明捕获条件、成功判定、结算或 CallPendantMonster 的关系。',
        ],
        validation=dict(parsed_target_rows=1, archive_members_read=2,
                        raw_row_digest_and_next_header=True, existing_inputs_unchanged=True,
                        full_regression_run=False),
    )
    with OUTPUT.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(dict(output=str(OUTPUT), row_id=row['mID'],
                          row_range=[start, end], row_bytes=end-start,
                          phases=phase_summary, existing_inputs_unchanged=True), ensure_ascii=False))


if __name__ == '__main__':
    main()
