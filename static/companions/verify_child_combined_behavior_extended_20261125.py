"""独立从记录字段重新编码，并回读原SFC核验68条目标与紧邻下一行。"""
import base64
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct

from compression import zstd
from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'child_combined_behavior_extended_20261125.json'
OUTPUT = HERE / 'child_combined_behavior_extended_20261125_verification.json'
SCALARS = {'0x70bf50': 'i', '0x70c1c0': 'B', '0x70bb60': 'f', '0x70bcf0': 'H',
           '0x6dadf0': 'i', '0x70be90': 'B', '0x70c610': 'i'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def check_bytes(span, raw):
    start = span['_serialized_offset']
    end = start+span['_serialized_bytes']
    assert 0 <= start <= end <= len(raw)
    assert sha(raw[start:end]) == span['_serialized_sha256'], (start, end)
    if 'read_bytes_base64' in span:
        assert base64.b64decode(span['read_bytes_base64'], validate=True) == raw[start:end]
        assert span['end_offset_exclusive'] == end
    return start, end


def check_nested(value, raw, lower, upper, counts):
    if isinstance(value, dict):
        if '_serialized_offset' in value:
            start, end = check_bytes(value, raw)
            assert lower <= start <= end <= upper
            lower, upper = start, end
            counts['nested_record_hashes'] += 1
        for key, count in value.get('_declared_counts', {}).items():
            assert count == len(value[key]), key
            counts['declared_vector_counts'] += 1
        for child in value.values():
            check_nested(child, raw, lower, upper, counts)
    elif isinstance(value, list):
        for child in value:
            check_nested(child, raw, lower, upper, counts)


class Encoder:
    def __init__(self, evidence):
        self.schemas = evidence['schema_fields']
        self.atoms = evidence['atom_types']
        self.nested = evidence['extended_reflection']['nested_layouts']
        self.camera = evidence['reflection']['nested_layout_notes']['camera']

    def vector(self, kind, values):
        if kind in ('f', 'i'):
            content = b''.join(struct.pack('<'+kind, value) for value in values)
        else:
            content = b''.join(self.record(kind, value) for value in values)
        return struct.pack('<I', len(values))+content

    def record(self, kind, row):
        if kind in ('vec2_extended', 'vec4_extended', 'colorb_extended'):
            count = 2 if kind == 'vec2_extended' else 4
            assert len(row['values']) == count
            return struct.pack('<H', count)+struct.pack(
                '<'+('B' if kind == 'colorb_extended' else 'f')*count, *row['values'])
        fields = self.schemas[kind]
        assert set(row) - {key for key in row if key.startswith('_')} == {f['field'] for f in fields}, kind
        parts = [struct.pack('<H', len(fields))]
        for field in fields:
            name, ctor = field['field'], field['constructor']
            value = row[name]
            location = kind+'.'+name
            if location in self.nested:
                content = self.record(self.nested[location], value)
            elif (kind, name) == ('skill', 'mBehaviorElements'):
                content = self.vector('element', value)
            elif kind == 'element' and name in ('mAttackerInfos', 'mDefenderInfos', 'mPuppetInfos', 'mAffectedInfos'):
                content = self.vector('strike', value)
            elif (kind, name) == ('strike', 'mBehaviorCases'):
                content = self.vector('case', value)
            elif (kind, name) == ('case', 'mBehaviorAtom'):
                content = self.record('atom', value)
            elif kind == 'atom':
                content = self.vector(self.atoms.get(name, name), value)
            elif kind == 'camera' and name in self.camera:
                content = self.record(name, value)
            elif kind == 'camera' and name in ('s_cbt_shock_vertical', 's_cbt_shock_horizontal'):
                content = self.record('camera_shock', value)
            elif (kind, name) == ('motion_blur', 'mConfig'):
                content = self.record('motion_config', value)
            elif (kind, name) == ('custom_effect', 'mConfig'):
                content = self.record('custom_config', value)
            elif name == 'mResidueConfig':
                content = self.record('residue_config', value)
            elif (kind, name) == ('damage', 'm_TextColor') or (kind, name) == ('fade_in', 'mColor'):
                assert len(value) == 4
                content = struct.pack('<H4B', 4, *value)
            elif kind in ('residue', 'residue_config') and name == 'mColor':
                assert len(value) == 4
                content = struct.pack('<H4f', 4, *value)
            elif name in ('mAttachedAvatars', 'mSkillLevelGroups'):
                content = self.vector('i', value)
            elif (kind, name) == ('animation', 'mPriorities'):
                content = self.vector('priority', value)
            elif (kind, name) == ('animation', 'mSpeedScales'):
                content = self.vector('speedscale', value)
            elif (kind, name) == ('animation', 'mTimeBenchmarks'):
                content = self.vector('f', value)
            elif (kind, name) == ('effect', 'mRandomEffectAreas'):
                content = self.vector('random_effect_area', value)
            elif kind == 'effect' and name in ('yaw', 'roll', 'pitch'):
                content = self.record('random_range', value)
            elif kind == 'effect' and name in ('mRotBlend', 'mTranslateBlend', 'mScaleBlend'):
                content = self.record(dict(mRotBlend='rotation_blend', mTranslateBlend='translate_blend',
                                           mScaleBlend='scale_blend')[name], value)
            elif (kind, name) == ('move3d', 'mMove'):
                content = self.record('vec3', value)
            elif kind == 'change_morpheme' and name in ('mParams', 'mInvalidParams'):
                content = self.vector('morpheme_param', value)
            elif ctor in ('0x70c4e0', '0x70c440'):
                text = value.encode('utf8')
                size = len(text)
                assert size < 16384
                tag = bytes([0xc0+size]) if size < 64 else bytes([0x80+(size & 63), size >> 6])
                content = tag+text
            else:
                content = struct.pack('<'+SCALARS[ctor], value)
            parts.append(content)
        return b''.join(parts)


def verify():
    encoded_evidence = SOURCE.read_bytes()
    evidence = json.loads(encoded_evidence)
    request = json.loads((HERE / 'child_combined_runtime_sources_20261125.json').read_bytes())
    assert evidence['requested_groups'] == request['missing_behavior_ids_by_group']
    expected = {str(bid) for bids in evidence['requested_groups'].values() for bid in bids}
    assert len(expected) == 68 and set(evidence['behaviors']) == expected
    assert not evidence['failures'] and not evidence['missing']
    for source in evidence['protected_inputs']+evidence['native_sources']+evidence['schema_dependencies']+[evidence['parser']]:
        data = Path(source['path']).read_bytes()
        assert len(data) == source['bytes'] and sha(data) == source['sha256'], source['path']
    counts = Counter()
    raws = {}
    with Path(evidence['archive']['path']).open('rb') as stream:
        assert stream.read(12).hex() == evidence['archive']['header_hex']
        index = stream.read(evidence['archive']['index_bytes'])
        assert sha(index) == evidence['archive']['index_sha256']
        index = dict(struct.iter_unpack('<QI', index))
        for source in [evidence['archive']['behavior_directory'], *evidence['behavior_sources']]:
            value = 0x1712e27f4d2960db
            for byte in source['member'].replace('/', chr(92)).upper().encode('ascii'):
                value = (value*67+byte) & 0xffffffffffffffff
            assert index[value] == source['length_offset']
            stream.seek(source['length_offset'])
            assert struct.unpack('<I', stream.read(4))[0] == source['compressed_size']
            frame = stream.read(source['compressed_size'])
            assert sha(frame) == source['frame_sha256']
            encoded = zstd.decompress(frame)
            if 'table' not in source:
                check_bytes(source, encoded)
                counts['directory_members'] += 1
                continue
            assert sha(encoded) == source['encoded_sha256']
            prefix = encoded[:encoded[0]+1]
            plain = AES.new(struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab),
                AES.MODE_CBC, iv=(b'0'+prefix[1:]).ljust(16, b'\0')[:16]).decrypt(encoded[len(prefix)+384:])
            padding = plain[-1]
            assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding])*padding
            raw = plain[:-padding]
            assert len(raw) == source['decrypted_bytes'] and sha(raw) == source['decrypted_sha256']
            check_bytes(source['table_header'], raw)
            raws[source['table']] = raw
            counts['archive_tables'] += 1
    encoder = Encoder(evidence)
    unique_rows = set()
    for bid, entry in evidence['behaviors'].items():
        assert entry['complete'] and entry['boundary_verified']
        raw = raws[entry['table']]
        assert entry['record']['mID'] == int(bid)
        marker = struct.pack('<Hi', len(evidence['schema_fields']['skill']), int(bid))
        assert sum(table.count(marker) for table in raws.values()) == 1
        start, end = check_bytes(entry['consumed'], raw)
        successor = entry['next_record_check']
        next_start, next_end = check_bytes(successor['consumed'], raw)
        assert successor['complete'] and next_start == end
        assert successor['mID'] == successor['record']['mID'] != int(bid)
        for parsed in (entry, successor):
            span = parsed['consumed']
            key = entry['table'], span['_serialized_offset']
            if key in unique_rows:
                continue
            unique_rows.add(key)
            a, b = check_bytes(span, raw)
            check_nested(parsed['record'], raw, a, b, counts)
            rebuilt = encoder.record('skill', parsed['record'])
            assert rebuilt == raw[a:b], (bid, key, '逐字段重新编码与原字节不符')
            counts['independently_reencoded_rows'] += 1
            counts['independently_reencoded_bytes'] += len(rebuilt)
        counts['target_records'] += 1
        counts['next_record_boundaries'] += 1
    before = json.loads((HERE / 'child_combined_behavior_extended_20261125_before.json').read_bytes())
    baseline = before['summary']
    assert baseline['complete'] == 30 and baseline['boundary_verified'] == 17
    assert len([v for v in before['behaviors'].values() if not v['complete']]) == 38
    replay_path = HERE / 'child_combined_behavior_extended_20261125_baseline_replay.json'
    replay_bytes = replay_path.read_bytes()
    replay = json.loads(replay_bytes)
    assert replay['parse_mode'] == 'original_baseline' and replay['summary'] == baseline
    assert replay['parser'] == evidence['parser']
    first_failure = before['behaviors']['133214']['first_failure']
    assert first_failure['cursor_offset'] == 484293
    assert 'm_vecDashBehaviorSet' in first_failure['message']
    old = json.loads((HERE / 'child_combined_behavior_20261123.json').read_bytes())
    lookup = json.loads((HERE / 'companion_skill_lookup_20261123.json').read_bytes())
    nonzero = set()
    zero = []
    subskill_count = 0
    for entrance in request['stage_counts']:
        fields = lookup['skills'][entrance]['fields']
        for child in fields['m_kSubSkillsArray']:
            subskill_count += 1
            child_fields = lookup['skills'][str(child)]['fields']
            assert child_fields['m_nCastGroupID'] == int(entrance)
            if child_fields['m_nBehaviorID']:
                nonzero.add(str(child_fields['m_nBehaviorID']))
            else:
                zero.append(child)
    assert len(request['stage_counts']) == 560 and subskill_count == 3000
    assert len(nonzero) == 74 and nonzero <= set(old['behaviors']) | expected
    assert set(old['behaviors']) & nonzero == {str(bid) for bid in range(161211, 161217)}
    assert sorted(zero) == list(range(14131101, 14131141))
    counts.update(entrances=560, logical_subskills=subskill_count, covered_nonzero_behavior_ids=len(nonzero),
                  zero_behavior_subskills=len(zero))
    return dict(schema='child-combined-behavior-extended-byte-verification-v1',
        verified_local_time=datetime.now().astimezone().isoformat(),
        source=dict(path=str(SOURCE), bytes=len(encoded_evidence), sha256=sha(encoded_evidence)),
        before_source=dict(path=str(HERE / 'child_combined_behavior_extended_20261125_before.json'),
            sha256=sha((HERE / 'child_combined_behavior_extended_20261125_before.json').read_bytes())),
        baseline_summary=baseline, first_baseline_failure=first_failure,
        baseline_replay_source=dict(path=str(replay_path), sha256=sha(replay_bytes)),
        checks=dict(counts), protected_inputs_unchanged=True,
        result='PASS', limitations=evidence['limitations'])


def main():
    result = verify()
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(OUTPUT), checks=result['checks'], result=result['result']), ensure_ascii=False))


if __name__ == '__main__':
    main()
