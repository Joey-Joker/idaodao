"""只读回验合击既有快照的原包块及等级关系，输出独立证据。"""

import hashlib
import json
from pathlib import Path
import struct


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    snapshots = {}
    for name in ('companion_skill_lookup_20261123.json', 'companion_combat_sources_20261123.json',
                 'child_skill_progression_original_20261119.json', 'child_combined_behavior_20261123.json'):
        path = HERE / name
        raw = path.read_bytes()
        snapshots[name] = dict(path=str(path), sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    lookup = json.loads((HERE / 'companion_skill_lookup_20261123.json').read_bytes())
    combat = json.loads((HERE / 'companion_combat_sources_20261123.json').read_bytes())
    progression = json.loads((HERE / 'child_skill_progression_original_20261119.json').read_bytes())
    behavior = json.loads((HERE / 'child_combined_behavior_20261123.json').read_bytes())
    assert snapshots['companion_skill_lookup_20261123.json']['sha256'] == behavior['logical_source']['sha256']
    archive_path = Path(lookup['sources']['original_archive']['path'])
    checked_frames = []
    with archive_path.open('rb') as archive:
        assert struct.unpack('<III', archive.read(12)) == (0x1a434653, 4, 11011)
        index_hash = hashlib.sha256(archive.read(11011 * 12)).hexdigest()
        assert index_hash == lookup['sources']['original_archive']['index_sha256'] == behavior['archive']['index_sha256']
        sources = [(name, row['archive_length_offset'], row['compressed_bytes'], row['frame_sha256'])
                   for name, row in lookup['tables'].items()]
        sources += [(row['table'], row['length_offset'], row['compressed_size'], row['frame_sha256'])
                    for row in behavior['behavior_sources']]
        for table, offset, size, expected in sources:
            archive.seek(offset)
            assert struct.unpack('<I', archive.read(4))[0] == size
            actual = hashlib.sha256(archive.read(size)).hexdigest()
            assert actual == expected, table
            checked_frames.append(dict(table=table, length_offset=offset, compressed_bytes=size, sha256=actual))
    original = lookup['sources']['original_tablebin']
    table = original['child_table_reference']
    with Path(original['path']).open('rb') as stream:
        stream.seek(table['offset'])
        assert hashlib.sha256(stream.read(table['bytes'])).hexdigest() == table['sha256']
    ranks = {row[0]: row for row in progression['ranks']}
    stages = set()
    groups = set()
    stage_counts = {}
    behavior_targets = {}
    zero_behavior_stages = []
    for key, row in combat['child']['ranks'].items():
        rank = int(key)
        groups.add(row['group'])
        assert ranks[rank][1] == row['group']
        assert rank - row['group'] + 1 == row['level']
        spell = row['actor_skill']
        fields = lookup['skills'][str(spell)]['fields']
        assert fields['m_nSkillID'] == spell
        assert fields['m_fCDLength'] == 120000.0
        stage_numbers = set()
        for child in fields['m_kSubSkillsArray']:
            assert child not in stages
            stages.add(child)
            child_fields = lookup['skills'][str(child)]['fields']
            assert child_fields['m_nCastGroupID'] == spell
            stage_numbers.add(child_fields['m_nCastGroupSN'])
            target = behavior_targets.setdefault(str(row['group']), set())
            if child_fields['m_nBehaviorID']:
                target.add(child_fields['m_nBehaviorID'])
            else:
                zero_behavior_stages.append(child)
        assert stage_numbers == set(range(1, max(stage_numbers) + 1))
        stage_counts[str(spell)] = max(stage_numbers)
    assert len(combat['child']['ranks']) == 560 and len(groups) == 14 and len(stages) == 3000
    assert len(behavior['behaviors']) == 7 and all(row['complete'] for row in behavior['behaviors'].values())
    recovered = set(map(int, behavior['behaviors']))
    missing = {group: sorted(targets - recovered) for group, targets in behavior_targets.items() if targets - recovered}
    result = dict(schema='child-combined-runtime-source-check-v1', date='2026-11-25',
                  evidence_kind='既有解析快照复用；原始压缩块及ChildSkillTable有界SHA-256回读',
                  archive=str(archive_path), index_sha256=index_hash, snapshots=snapshots,
                  checked_frames=checked_frames, original_child_table=dict(path=original['path'], **table),
                  entrance_count=560, group_count=14, subskill_count=3000, complete_behavior_records=7,
                  stage_counts=stage_counts, zero_behavior_subskills=sorted(zero_behavior_stages),
                  missing_behavior_ids_by_group=missing,
                  missing_nonzero_behavior_count=len(set().union(*behavior_targets.values()) - recovered),
                  limitations=behavior['unresolved'])
    output = HERE / 'child_combined_runtime_sources_20261125.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(output=str(output), checked_frames=len(checked_frames), entrances=560, groups=14,
                          subskills=3000, behavior_records=7), ensure_ascii=False))


if __name__ == '__main__':
    main()
