"""Summarize remaining gift mechanisms from the live catalog and frozen rows."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
sys.path.insert(0, str(ROOT))
from gift_catalog import load_catalog

WORKLIST = PROJECT / 'analysis/mall_purchase_repair_nine_agents_20261127/phase282_all_nonmall_worklist_20261209.json'
ROWS = ROOT / 'static/gifts/item_gift_rows.json'
OUT = ROOT / 'phase283_gift_route_acceptance_20261209/remaining_classification.json'

pending = json.loads(WORKLIST.read_bytes())['worklist']
source_rows = json.loads(ROWS.read_bytes())['items']
catalog = load_catalog()
registered = defaultdict(list)
unsupported = defaultdict(list)
calls = Counter()
for key in pending:
    row = source_rows[key]
    if key in catalog['items']:
        registered[catalog['items'][key].get('mode', 'native_fixed')].append(key)
        continue
    reason = catalog['unsupported'].get(key, 'not_registered')
    if isinstance(reason, dict):
        reason = reason.get('reason') or reason.get('category') or str(reason)
    unsupported[str(reason)].append(dict(id=key, name=row['name'], script=row['other_effect']))
    for call in re.findall(r'([A-Za-z_][A-Za-z0-9_]*)\s*\(', row['other_effect']):
        calls[call] += 1

result = {
    'pending_count': len(pending),
    'runtime_registered_count': sum(map(len, registered.values())),
    'runtime_registered_by_mode': {key: sorted(value, key=int) for key, value in sorted(registered.items())},
    'unregistered_count': sum(map(len, unsupported.values())),
    'unregistered_by_reason': {key: sorted(value, key=lambda row: int(row['id']))
                               for key, value in sorted(unsupported.items())},
    'script_call_counts': dict(calls.most_common()),
}
OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: (len(value) if type(value) is dict else value)
                  for key, value in result.items() if key != 'unregistered_by_reason'},
                 ensure_ascii=False, indent=2))
print(json.dumps({key: len(value) for key, value in unsupported.items()}, ensure_ascii=False, indent=2))
