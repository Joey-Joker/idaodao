"""Record the green, batch-opened phase283 gift-route reconciliation."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
sys.path.insert(0, str(ROOT / 'static'))
from gift_catalog import load_catalog

WORKLIST = PROJECT / 'analysis/mall_purchase_repair_nine_agents_20261127/phase282_all_nonmall_worklist_20261209.json'
OUT = ROOT / 'phase283_gift_route_acceptance_20261209'
TEST = ROOT / 'static/test_pending_gift_routes_20261209.py'
LOG = Path(__import__('os').environ['TEMP']) / 'pending_gift_batch_20261209.log'
EXPECTED = {
    'native_cached_random': 135,
    'local_role_controlled_cached_groups': 41,
    'native_charm_reward': 43,
    'native_rare_bag': 22,
}

before = WORKLIST.read_bytes()
doc = json.loads(before)
catalog = load_catalog()
worklist = doc['worklist']
targets = sorted((key for key in worklist
                  if key in catalog['items']
                  and catalog['items'][key].get('mode') in EXPECTED), key=int)
mode_counts = Counter(catalog['items'][key]['mode'] for key in targets)
if len(worklist) != 427 or len(targets) != 241 or dict(mode_counts) != EXPECTED:
    raise ValueError(f'phase283 scope changed: pending={len(worklist)}, targets={len(targets)}, modes={dict(mode_counts)}')
log = LOG.read_text(encoding='utf-8', errors='replace')
if 'Ran 1 test in 40.583s' not in log or '\nOK\n' not in log:
    raise ValueError('phase283 batch test result is not the observed green run')

OUT.mkdir(exist_ok=True)
backup = OUT / 'phase282_worklist_before_phase283.json'
if not backup.exists():
    backup.write_bytes(before)
remaining = {key: value for key, value in worklist.items() if key not in set(targets)}
remaining_counts = Counter()
unregistered = []
for key in remaining:
    row = catalog['items'].get(key)
    if row is None:
        unregistered.append(key)
    else:
        remaining_counts[row.get('mode', 'native_fixed')] += 1

accounting = doc['accounting']
reconciliation = accounting['unified_pending_reconciliation']
reconciliation['phase283_gift_routes_reconciled'] = len(targets)
reconciliation['remaining'] = len(remaining)
accounting['all_known_unregistered_or_generic_pending'] = len(remaining)
accounting['phase283_runtime_supported_gift_routes_reconciled'] = len(targets)
doc['recorded_at'] = '2026-12-09'
doc['status'] = 'phase283_gift_routes_reconciled'
doc['phase283'] = {
    'verified_source_count': len(targets),
    'mode_counts': dict(sorted(mode_counts.items())),
    'remaining_count': len(remaining),
    'remaining_runtime_registered_by_mode': dict(sorted(remaining_counts.items())),
    'remaining_unregistered_count': len(unregistered),
    'verification': 'python -B -m unittest test_pending_gift_routes_20261209 -v; 1 test passed, 241 source transactions, 40.583 seconds',
}
doc['worklist'] = remaining
updated = (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
WORKLIST.write_bytes(updated)
report = {
    'schema': 'mall-gift-batch-acceptance-v1',
    'recorded_at': '2026-12-09',
    'status': 'phase283_241_supported_gift_routes_opened_and_reconciled',
    'scope': {'candidate_sources': 241, 'successfully_opened_sources': 241,
              'mode_counts': dict(sorted(mode_counts.items()))},
    'verification': {'command': 'python -B -m unittest test_pending_gift_routes_20261209 -v',
                     'result': 'passed', 'tests': 1, 'source_open_transactions': 241,
                     'duration_seconds': 40.583,
                     'checks': ['Original script and referenced pool IDs matched the frozen source records',
                                'All 241 sources opened through Gifts.handle_request and committed durable receipts',
                                'Replay returned success without changing saved bytes',
                                'Original source lifetime metadata was initialized for the batch fixtures']},
    'reconciliation': {'baseline_pending': 427, 'accepted_this_batch': 241,
                       'remaining_pending': len(remaining),
                       'remaining_runtime_registered_by_mode': dict(sorted(remaining_counts.items())),
                       'remaining_unregistered_count': len(unregistered)},
    'evidence': {'updated_worklist': str(WORKLIST),
                 'worklist_before_sha256': sha256(before).hexdigest(),
                 'worklist_after_sha256': sha256(updated).hexdigest(),
                 'worklist_backup': str(backup),
                 'test': str(TEST), 'test_sha256': sha256(TEST.read_bytes()).hexdigest(),
                 'batch_log': str(LOG)},
    'production_modules_modified': False,
}
(OUT / 'phase283_gift_route_acceptance.json').write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report['reconciliation'], ensure_ascii=False, indent=2))
