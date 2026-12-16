from datetime import datetime
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MALL = ROOT / 'static/mall'
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase14_validated_checkpoint_20261128.json'
PREVIOUS = OUT.with_name('phase13_validated_checkpoint_20261128.json')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(name):
    return json.loads((MALL / name).read_bytes())


previous = json.loads(PREVIOUS.read_bytes())
joint = read('phase14_joint_verify_20261128.json')
if joint['exit_code'] != 0 or not joint['passed'] or joint['tests_run'] != 13 or joint['input_drift'] or joint['violations']:
    raise ValueError('The thirteen-method current-source verification did not pass')
if len({row['test'] for row in joint['durations']}) != 13:
    raise ValueError('The thirteen methods are not distinct')
post_test_drift = [dict(path=p, tested=h, current=digest(p))
                   for p, h in joint['input_hashes_after'].items() if digest(p) != h]
if post_test_drift:
    raise ValueError('Inputs changed after scoped verification: ' + str(post_test_drift))
formal = {p: digest(p) for p in previous['formal_eight_hashes']}
formal_drift = [p for p, h in formal.items() if h != previous['formal_eight_hashes'][p]]
catalog_hash = digest(MALL / 'catalog.json')
old_joint = read('phase12_joint_verify_20261128.json')
native_catalog = ROOT / 'native_mall_catalog.py'
if formal_drift or catalog_hash != previous['sale_catalog_sha256']:
    raise ValueError('Formal saves or sale catalog changed')
if digest(native_catalog) != old_joint['input_hashes_after'][str(native_catalog)]:
    raise ValueError('The original sale catalog implementation changed')

vip = read('phase14_vip_observer_identity_20261128.verification.json')
vip_review = read('phase14_vip_observer_review_20261128.json')
adjacent = read('phase14_vip_adjacent_20261128.json')
paint_review = read('phase14_paint_unmount_review_20261128.json')
if vip_review['actionable_findings'] or paint_review['actionable_findings']:
    raise ValueError('An independent review has actionable findings')
if vip_review['new_targeted_validation']['cases'] != 1 or vip_review['new_targeted_validation']['execution']['exit_code'] != 0:
    raise ValueError('The independent valid-clock case did not pass')
if [(row['reported_cases'], row['exit_code']) for row in adjacent['runs']] != [(127, 0), (25, 0)]:
    raise ValueError('The directly adjacent Node suites did not pass')
for row in adjacent['inputs']:
    if digest(row['path']) != row['sha256_after'] or not row['unchanged']:
        raise ValueError('The tested Node source changed: ' + row['path'])

pairs = [
    ('static/learning/status_vip_observer_20261127.js',
     'phase14_vip_observer_identity_20261128.production_before.js',
     'a894c76585fee881d617385a42b35398e07441c123e307696f45df2f062ea2dd',
     '3a007e4ae0adc41619e1d8e3adf5174e6c49f83f1c505475699bd93a50ec8cea', 1, 'Hegel'),
    ('native_hair_palette.py', 'phase14_paint_unmount_20261128.before.py',
     '7268f046309c5dfa78e64d9753776bba5a615ee730a148c676886aa8c98207cf',
     '2823cf008bf7ac3719cb497e20053dba7371c426dca2dac61cc845d7417ea036', 2, 'Huygens'),
    ('native_fitting_lottery.py', 'phase14_qizhen_claim_wallet_20261128.production_before.py',
     'd4e18decfbf5f4cee5a8810439713b8eade3c9b137d645592f714d97c22f220f',
     '65c587370c43a1994e62f714316122a7e77d928d7c92696f69f99a45198b39da', 1, 'parent; Dewey reproduction'),
    ('static/test_qizhen_milestone_consumer_20261126.py', 'phase14_qizhen_claim_wallet_20261128.test_before.py',
     'a8d4a5a13d6b835f25c9528f1a392114b1721c7f80f13d196264797b900509d8',
     '5dbecba98d8085e5e2a6da22e666ff6f323765e9a53489d1796ad9eabc0bfd3a', 0, 'parent; strengthened first/replay wallet contract'),
]
changes, unified = [], []
for relative, before_name, before_hash, after_hash, count, author in pairs:
    source, before = ROOT / relative, MALL / before_name
    if digest(source) != after_hash or digest(before) != before_hash:
        raise ValueError('The exact before/current source pair changed: ' + relative)
    old, new = before.read_bytes().decode('utf-8'), source.read_bytes().decode('utf-8')
    diff = ''.join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
        fromfile=str(before), tofile=str(source)))
    unified.append(diff)
    changes.append(dict(path=str(source), before_snapshot=str(before), before_sha256=before_hash,
        after_sha256=after_hash, behavior_fixes=count, author=author,
        exact_before_origin='Reconstructed from the explicit independent-review recipe and verified against the complete prepatch SHA' if relative.endswith('.js') else 'Captured exact bytes before the local patch'))
diff_path = MALL / 'phase14_integrated_changes_20261128.diff'
with diff_path.open('x', encoding='utf-8', newline='') as stream:
    stream.write('\n'.join(unified))
if diff_path.read_bytes().decode('utf-8') != '\n'.join(unified):
    raise ValueError('Exact diff readback mismatch')

old_input_drift = []
for p, h in old_joint['input_hashes_after'].items():
    actual = digest(p)
    if actual != h:
        old_input_drift.append(dict(path=p, tested=h, current=actual))
artifacts = {str(p): digest(p) for p in sorted(MALL.glob('phase14*')) if p.is_file()}
report = dict(schema='phase14-validated-checkpoint-v1', recorded_at=datetime.now().astimezone().isoformat(),
    goal_status='active', goal_complete=False, user_available_material='client only',
    agent_ids=previous['agent_ids'], agent_count=len(previous['agent_ids']),
    agents_created_replaced_or_closed=0, all_original_nine_reused_this_turn=True,
    new_owned_production_repairs=4, production_files_changed=3, new_complete_product_support=0,
    remaining=previous['remaining'], exact_changes=changes, exact_diff=str(diff_path),
    current_python_verification=dict(report=str(MALL / 'phase14_joint_verify_20261128.json'),
        sha256=digest(MALL / 'phase14_joint_verify_20261128.json'), tests=13,
        new_method_definitions=5, existing_methods=8, seconds=joint['seconds'],
        started_at=joint['started_at'], finished_at=joint['finished_at'],
        input_count=joint['input_count'], runtime_input_drift=joint['input_drift'],
        post_test_input_drift=post_test_drift, groups=joint['groups']),
    current_node_verifications=[
        dict(report=str(MALL / 'phase14_vip_observer_identity_20261128.after.json'), cases=4, origin='new synthetic counterexamples', exit_code=0),
        dict(report=str(MALL / 'phase14_vip_observer_review_20261128.test.result.json'), cases=1, origin='independent new valid-clock case', exit_code=0),
        dict(report=str(MALL / 'phase14_vip_adjacent_20261128.json'), groups=[127, 25], origin='existing directly adjacent suites rerun once each', exit_codes=[0, 0]),
    ],
    count_boundary='The thirteen-method Python run contains the four already-passed paint methods; do not add their standalone four again. Node groups are separate processes. No historical 335/31/phase13-six rerun or cumulative sum is claimed.',
    formal_eight_hashes=formal, formal_eight_drift=formal_drift,
    sale_catalog_sha256=catalog_hash, sale_catalog_unchanged_since_phase13=True,
    native_mall_catalog_sha256=digest(native_catalog), native_mall_catalog_unchanged_since_phase12=True,
    source_changes_since_historical_31=old_input_drift,
    native_static_progress=[
        'Qinglong: twenty original config rows, source window hash matched; same commodity 11491 and cost item 1002385; no active-id/start/end field in the static rows.',
        'Qinglong: one bounded selector window and one status-reader prefix connect incoming object fields +4/+0x815/+0x819 to owner +0x38/+0x2c0/+0x2c8 and then config/time checks. No actual event state was observed.',
        'Dual: W fields are conditionally copied to stack temporary T; the visible virtual calls use this=L or T, not A. This does not close actual sender dispatch.',
        'House: the new direct successor appends to G+0x70/+0x78/+0x80; retained candidates provide no qualified G+0x48 writer seed.',
    ],
    next_direct_edges=[
        'Actual client status input for Qinglong config/time, then authoritative draw settlement; static configuration cannot select an active event.',
        'House destination provenance reaching G+0x48 or T+i*8 and actual entry accept target; do not blindly follow generic copying.',
        'Dual L/T virtual slot target and actual sender owner capture, plus Q source, with source/version identity retained.',
        'Qizhen actual condition81 counter mutation and full original draw settlement; no invented count or random probabilities.',
        'Gift batch/rank consumers and yanxin UI selection binding still require qualified direct seeds.',
    ],
    protocol_evidence_note='The old shared decoder 0x3CC80F0 and comment-only 0x3CC64E0 are not treated as a proven direct call edge. Local STATUS body length 73 is not an observed original response.',
    independent_reviews=[str(MALL / 'phase14_vip_observer_review_20261128.json'), str(MALL / 'phase14_paint_unmount_review_20261128.json')],
    no_game_launch_attach_or_service_restart=True, transaction_writes='system temporary directories only',
    formal_save_writes=[], sale_state_changes=[], artifacts=artifacts,
    previous_checkpoint_sha256=digest(PREVIOUS))
if report['agent_count'] != 9 or sum(row['behavior_fixes'] for row in changes) != 4:
    raise ValueError('Agent or owned repair count mismatch')
with OUT.open('x', encoding='utf-8') as stream:
    json.dump(report, stream, ensure_ascii=False, indent=2)
saved = json.loads(OUT.read_bytes())
print(json.dumps({key: saved[key] for key in ('recorded_at', 'agent_count', 'new_owned_production_repairs',
    'production_files_changed', 'new_complete_product_support', 'formal_eight_drift',
    'sale_catalog_unchanged_since_phase13', 'source_changes_since_historical_31', 'goal_status')}, ensure_ascii=False, indent=2))
