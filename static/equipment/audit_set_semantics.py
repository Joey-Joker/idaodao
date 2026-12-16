"""Offline-only evidence extraction for native equipment-set membership/counting."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as native

config_path = HERE.parent / 'knack/support_data_org_dyn_2363687.bin'
config = config_path.read_bytes()
fragment = re.search(rb'<mDataFileSetting mDataFileName="EquipSetTable.xml".*?</mDataFileSetting>', config, re.S).group()
(HERE / 'EquipSetTable_original_compiler_config.xml').write_bytes(fragment)

blocks = {}
for label, va, size in [
    ('reflection', 0x24039b0, 0xc20),
    ('row_copy', 0x1e5a2e0, 0x210),
    ('row_group_lookup', 0x1e5a4f0, 0x1d2),
    ('count_equipped_members', 0x1e2a140, 0x27f),
    ('tooltip_count_call', 0x1979b47, 0x36),
    ('tooltip_threshold_comparison', 0x197a14d, 0x20),
]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        native.dis(va, size)
    blocks[label] = {'address': hex(va), 'disassembly': out.getvalue()}

snapshot_path = HERE.parent / 'feature_resources/runtime_20261101_015816/items.jsonl'
snap = None
for line in snapshot_path.open(encoding='utf-8'):
    payload = json.loads(line).get('payload', {})
    if payload.get('kind') == 'equipment_set_snapshot':
        snap = payload['snapshot']
        break
assert snap is not None
rows = []
for row in snap['rows']:
    raw = bytes.fromhex(row['raw_hex'])
    vectors = {v['offset']: list(struct.unpack('<' + 'I' * (v['size'] // 4), bytes.fromhex(v['hex']))) for v in row['vectors']}
    rows.append({'id': row['id'], 'group_id': struct.unpack_from('<I', raw, 4)[0],
                 'level': raw[8],
                 'parts': [vectors[off] for off in range(0x48, 0x108, 0x18)],
                 'thresholds': [{'count': struct.unpack_from('<H', raw, off)[0],
                                 'property': struct.unpack_from('<I', raw, off + 4)[0],
                                 'skill': struct.unpack_from('<I', raw, off + 8)[0]}
                                for off in range(0x108, 0x144, 12)]})

groups = {}
for row in rows:
    groups.setdefault(row['group_id'], []).append(row)
selected = [r for r in rows if r['id'] == 60011 or r['group_id'] == 80101]
report = {
    'scope': 'Offline read only; no processes, save files, or production code modified.',
    'source': str(config_path), 'source_sha256': hashlib.sha256(config).hexdigest(),
    'snapshot': str(snapshot_path), 'snapshot_sha256': hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
    'compiler_fragment': 'EquipSetTable_original_compiler_config.xml',
    'proven': [
        'Compiler calls nCond_N activation-required part count, Property_N activated attribute, Skill_N activated skill.',
        'Reflection maps 8 part groups at +48,+60,+78,+90,+a8,+c0,+d8,+f0. Aggregate +30 is a client list.',
        '1e2a140 loops 16 equipped positions, tests each item template ID against each of the 8 row vectors, and increments once per matching vector.',
        'No SetLevel arithmetic or >= tier comparison occurs in count function; exact membership IDs govern inclusion.',
        '197a15c/197a166 marks threshold active when part count >= nCond_1. Further effects repeat row triples.',
        'Reflection ends at Skill_5 +140; +144..147 is padding, not proven priority fields.',
    ],
    'limitations': [
        'The field actor+1238 is active equipment container1/8, not career. Native492 writer1d32810 and497 success reply1d328c0 establish it. Active container8 chooses encoded position0x37e+i first, then ordinary i fallback; active1 reverses priority.',
        'This proves client membership/count/threshold semantics. Multi-tier effect precedence needs a separate consumer audit before enabling all tier rows together.',
        'Compiler mentions priority key/level but current native reflection does not include them. Raw padding is not a supported source.',
    ],
    'row_count': len(rows), 'group_count': len(groups),
    'selected_rows': selected, 'native': blocks,
}
(HERE / 'set_semantics_evidence.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'rows': len(rows), 'groups': len(groups), 'selected_rows': selected,
                  'evidence': str(HERE / 'set_semantics_evidence.json')}, ensure_ascii=False, indent=2))
