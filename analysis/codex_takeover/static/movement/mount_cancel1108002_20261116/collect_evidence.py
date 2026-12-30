"""Offline, fixed-file source extraction. Does not import or execute game code."""
from pathlib import Path
import hashlib
import json

CORE = Path('D:/天涯明月刀/analysis/codex_takeover')
OUT = Path(__file__).resolve().parent
SOURCES = [
    'static/learning/common_conditions.json',
    'static/combat/shared_buff_resources.json',
    'static/movement/97ee5dbdee424130bfc03c0e3d2b8a7d_buff_resource_events.json',
    'static/movement/4785e646c95644e48e49d9b92c9f21f8_legacy_mount_resources.json',
    'static/movement/ecf7116d434d4b1eb65593a35afe7236_mount_equipment_resources.json',
    'static/movement/4ef8838c5ac04bf8b94594476be930b3_mount_flight_resources.json',
    'native_common_skills.py',
    'native_mount_flight.py',
    'native_mount_status.py',
    'native_jump_request.py',
    'native_gameplay.py',
    'native_entry_skills.py',
    'static/movement/special_jump_resource_reader.py',
    'read_entry_buff_conditions.py',
]


def compact(functions):
    return {
        name: [
            {
                part: [
                    [op['operation_name'], [a['value'] for a in op['arguments']]]
                    for op in frame[part]
                ]
                for part in ('conditions', 'operations')
            }
            for frame in function['frames']
        ]
        for name, function in functions.items()
    }


data = {}
manifest = []
for rel in SOURCES:
    raw = (CORE / rel).read_bytes()
    manifest.append({'path': str(CORE / rel), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
    if rel.endswith('.json'):
        data[rel] = json.loads(raw)

common = data[SOURCES[0]]
root = next(r for r in common['rows'] if r['id'] == 1108001)
assert not any(r['id'] == 1108002 for r in common['rows'])
assert len(bytes.fromhex(root['raw_hex'])) == 0x238
assert hashlib.sha256(bytes.fromhex(root['raw_hex'])).hexdigest() == root['raw_sha256']
buff = data[SOURCES[1]]['definitions']['11017']
assert buff['behavior'] == 11028
assert hashlib.sha256(bytes.fromhex(buff['raw_hex'])).hexdigest() == buff['raw_sha256']
capture = data[SOURCES[2]]
resource = capture['conditions']['mount_resource']
assert capture['capture_complete'] and resource['stable']
replacements = [e for e in resource['compact_events'] if e['type'] == 41]
assert len(replacements) == 1
event = replacements[0]
assert (event['source_skill'], event['destination_skill']) == (1108001, 1108002)
assert hashlib.sha256(bytes.fromhex(event['raw_hex'])).hexdigest() == event['raw_sha256']

flight = data[SOURCES[5]]['conditions']['resources']
stop = next(r for r in flight['rows'] if r['id'] == 20201692)
summary = {
    'scope': 'Fixed retained files only. No game, UI, network, process, SFC, or full repository scan.',
    'common_row_count': len(common['rows']),
    '1108002_common_definition_present': False,
    '1108001': {
        'selection': root['selection'], 'learning_fields': root['learning_fields'],
        'raw_sha256': root['raw_sha256'], 'functions': compact(root['functions']),
    },
    '11017': {'behavior': buff['behavior'], 'raw_sha256': buff['raw_sha256'], 'functions': compact(buff['functions'])},
    '11028_replace_skill_event': event,
    '20201692': {
        'selection': stop['selection'], 'learning_fields': stop['learning_fields'],
        'raw_sha256': stop['raw_sha256'], 'functions': compact(stop['functions']),
    },
    'unknown_1108002': [
        'FullSkill raw row and original name/tips', 'NeedNotLearn/clientSkill flags',
        'selection and client Lua stage/body', 'all 8 original QS callbacks',
        'cooldowns, behavior, category and air/ground requirements',
    ],
    'sources': manifest,
}
(OUT / 'evidence.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'common_rows': len(common['rows']), 'replacement': [1108001, 1108002], 'verified_raw_hashes': 3, 'output': str(OUT / 'evidence.json')}, ensure_ascii=False))
