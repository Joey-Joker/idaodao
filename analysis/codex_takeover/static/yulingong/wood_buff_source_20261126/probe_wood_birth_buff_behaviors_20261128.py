"""复用764015行为schema，只提取主线程给定的四条出生Buff行为边。"""
from pathlib import Path
import json
import struct
import sys

CORE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CORE))
from Crypto.Cipher import AES
from static.yulingong.wood_buff_source_20261126 import probe_wood_buff_behavior_764015_20261128 as prior

HERE = Path(__file__).resolve().parent
PRIOR_EVIDENCE = HERE / 'wood_buff_behavior_764015_20261128.json'
BIRTH_EVIDENCE = HERE / 'wood_birth_buff_fields_20261128.json'
OUTPUT = HERE / 'wood_birth_buff_behaviors_20261128.json'
EDGES = ((764003, 764013), (764005, 764005), (764025, 764016), (769358, 769207))
PHASES = ('addSection', 'persistSection', 'removeSection')
EFFECT_FIELDS = (
    'm_nSignature', 'mEnable', 'm_fLeftTime', 'delayTime', 'fxName',
    'nodeName', 'targetNodeName', 'targetRole', 'followTarget', 'random',
    'fScale', 'x', 'y', 'z', 'yaw', 'roll', 'pitch',
    'mForceShow', 'mHideWhenDisappear', 'mForceFinish', 'fPlaySpeed',
    'fSampDistance', 'm_bDelayAdd', 'mRedoWhenLayerChange',
    'mExplodeBehavior', 'mExplodeEffect', 'mFlyObjID', 'mflyObjBuffbId',
    '_serialized_offset', '_serialized_bytes', '_serialized_sha256',
)


def main():
    previous = json.loads(PRIOR_EVIDENCE.read_bytes())
    tracked = [Path(path) for path in previous['inputs']]
    tracked += [PRIOR_EVIDENCE, BIRTH_EVIDENCE,
                HERE / 'probe_wood_birth_buffs_20261128.py', Path(__file__).resolve()]
    inputs = {str(path): dict(bytes=path.stat().st_size, sha256=prior.digest(path.read_bytes()))
              for path in tracked}
    for path, evidence in previous['inputs'].items():
        if inputs[path]['sha256'] != evidence['sha256']:
            raise ValueError('764015 已验证输入发生变化: ' + path)
    birth = json.loads(BIRTH_EVIDENCE.read_bytes())
    logical = {row['id']: row for row in birth['rows']}
    for buff_id, behavior_id in EDGES:
        if logical[buff_id]['fields']['dwBehaviorID'] != behavior_id:
            raise ValueError('主线程保存的字段边不符: ' + str(buff_id))

    with prior.source.ARCHIVE.open('rb') as stream:
        header = struct.unpack('<III', stream.read(12))
        if list(header) != previous['archive']['header']:
            raise ValueError('SFC 头与764015证据不符')
        index_raw = stream.read(header[2] * 12)
        if prior.digest(index_raw) != previous['archive']['index_sha256']:
            raise ValueError('SFC 索引与764015证据不符')
        index = dict(struct.iter_unpack('<QI', index_raw))
        offset, compressed, encoded = prior.source.read_member(stream, index, prior.MEMBER)
    member = previous['member']
    if (offset != member['archive_offset']
            or prior.digest(compressed) != member['compressed_sha256']
            or prior.digest(encoded) != member['encoded_sha256']):
        raise ValueError('目标行为分表载体与764015证据不符')
    prefix = b'\x0cBuffBehavior'
    if not encoded.startswith(prefix):
        raise ValueError('原类型前缀不符')
    padded = AES.new(prior.source.KEY, AES.MODE_CBC,
                     iv=bytes.fromhex(previous['decoding']['iv_hex'])).decrypt(encoded[len(prefix) + 384:])
    padding = padded[-1]
    if not 1 <= padding <= 16 or padded[-padding:] != bytes([padding]) * padding:
        raise ValueError('严格PKCS7校验失败')
    plain = padded[:-padding]
    if (prior.digest(plain) != member['plaintext_sha256']
            or not plain.startswith(prefix + prefix)
            or plain[member['footer_offset']:].hex() != member['footer_hex']):
        raise ValueError('明文、双前缀或精确对象尾部不符')

    vectors = [field['field'] for field in prior.behavior.SCHEMAS['buff_atom']]
    rows, summary = [], []
    for buff_id, behavior_id in EDGES:
        marker = struct.pack('<HI', 5, behavior_id)
        start = plain.find(marker)
        if start < 0 or plain.find(marker, start + 1) >= 0:
            raise ValueError('唯一目标行头不成立: ' + str(behavior_id))
        reader = prior.behavior.Reader(plain, start)
        row = reader.record('buff_element')
        end = reader.offset
        if row['mID'] != behavior_id or not start < end < member['footer_offset']:
            raise ValueError('解析行ID或范围不符: ' + str(behavior_id))
        next_count, next_id = struct.unpack_from('<HI', plain, end)
        if next_count != 5:
            raise ValueError('未在下一原行头结束: ' + str(behavior_id))
        phases, effects = [], []
        for case_index, case in enumerate(row['mBehaviorCases']):
            for phase in PHASES:
                atom = case[phase]
                nonempty = {name: len(atom[name]) for name in vectors if atom[name]}
                if set(nonempty) - {'m_vecEffectBehaviorSet'}:
                    raise ValueError('出现初查以外的事件类型: ' + str(nonempty))
                phases.append(dict(
                    case_index=case_index, phase=phase, vector_fields=len(vectors),
                    empty_vectors=len(vectors) - len(nonempty), nonempty_vectors=nonempty,
                    offset=atom['_serialized_offset'], bytes=atom['_serialized_bytes'],
                    sha256=atom['_serialized_sha256'],
                ))
                compact = {name: value for name, value in atom.items() if name.startswith('_serialized_')}
                if atom['m_vecEffectBehaviorSet']:
                    compact['m_vecEffectBehaviorSet'] = [
                        {name: effect[name] for name in EFFECT_FIELDS}
                        for effect in atom['m_vecEffectBehaviorSet']
                    ]
                    effects.extend(dict(
                        case_index=case_index, phase=phase,
                        **{name: effect[name] for name in (
                            'fxName', 'mEnable', 'nodeName', 'fScale', 'delayTime', 'm_fLeftTime',
                        )},
                    ) for effect in atom['m_vecEffectBehaviorSet'])
                case[phase] = compact
        edge = logical[buff_id]
        rows.append(dict(
            edge=dict(buff_id=buff_id, behavior_id=behavior_id,
                      source=str(BIRTH_EVIDENCE), logical_row_sha256=edge['sha256'],
                      field_span=edge['spans']['dwBehaviorID']),
            offset=start, end_exclusive=end, bytes=end-start,
            sha256=prior.digest(plain[start:end]), raw_hex=plain[start:end].hex(), fields=row,
            phase_summary=phases,
            next_row_header=dict(offset=end, field_count=next_count, id=next_id,
                                 raw_hex=plain[end:end+6].hex(), full_row_parsed=False),
        ))
        summary.append(dict(buff_id=buff_id, behavior_id=behavior_id,
                            row_range=[start, end], raw_name=row['szName'],
                            case_count=len(row['mBehaviorCases']),
                            phase_event_counts=[sum(item['nonempty_vectors'].values()) for item in phases],
                            effects=effects))
    changed = [path for path, value in inputs.items()
               if prior.digest(Path(path).read_bytes()) != value['sha256']]
    if changed:
        raise ValueError('既有输入发生变化: ' + ', '.join(changed))
    result = dict(
        schema='original-wood-birth-buffbehavior-rows-v1', inputs=inputs,
        reused_schema_evidence=str(PRIOR_EVIDENCE),
        normalized_schema_fields={kind: value['normalized_fields']
                                  for kind, value in previous['schema_reuse'].items()},
        archive=previous['archive'], root=previous['root'], member=member,
        schema_and_root_checks_reused_with_input_digests=True,
        raw_names_are_uninterpreted=True, rows=rows, summary=summary,
        projection=dict(
            empty_event_vectors_omitted=True, effect_fields_retained=list(EFFECT_FIELDS),
            other_effect_fields='未展开到JSON；完整原行raw_hex保留，可按已验证schema复核。',
        ),
        unknowns=[
            '不由Buff/行为/特效名称推断捕获、护盾、移速、成功判定或结算。',
            '时间字段仅保留原浮点值，单位及生命周期约定未通过原生消费代码或运行时验证。',
            'targetRole、enSex、random等字段仅记录原值，未解释枚举或业务含义。',
        ],
        validation=dict(parsed_bufflogical_rows=0, parsed_buffbehavior_rows=len(rows),
                        archive_members_read=1, complete_row_to_next_header=True,
                        existing_inputs_unchanged=True, full_regression_run=False),
    )
    with OUTPUT.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(dict(output=str(OUTPUT), summary=summary,
                          existing_inputs_unchanged=True), ensure_ascii=False))


if __name__ == '__main__':
    main()
