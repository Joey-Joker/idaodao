from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MALL = ROOT / 'static/mall'
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase13_validated_checkpoint_20261128.json'
previous_path = OUT.with_name('phase12_validated_checkpoint_20261128.json')
previous = json.loads(previous_path.read_bytes())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


groups, hashes_by_group, expected_union = [], {}, {}
cross_run_drift = []
for stem in ('phase13_identity_contract_final_20261128',
             'phase13_identity_city_reservation_20261128'):
    path = MALL / (stem + '.json')
    report = json.loads(path.read_bytes())
    if report['exit_code'] != 0 or report['tests_run'] != 3 or report['input_drift']:
        raise ValueError('Selected scoped verification did not pass: ' + str(path))
    hashes_by_group[stem] = report['input_hashes_after']
    for p, value in report['input_hashes_after'].items():
        if p in expected_union and expected_union[p] != value:
            cross_run_drift.append(dict(path=p, earlier=expected_union[p], later=value))
        expected_union[p] = value
    groups.append(dict(report=str(path), sha256=digest(path),
        tests=report['tests_run'], seconds=report['test_seconds'],
        started_at=report['test_started_at'], finished_at=report['finished_at'],
        input_count=report['input_count'], runtime_drift=report['input_drift'],
        methods=[row['test'] for row in report['durations']]))
current = {p: digest(p) for p in expected_union}
post_run_drift = {name: [dict(path=p, tested=h, current=current[p])
    for p, h in values.items() if current[p] != h]
    for name, values in hashes_by_group.items()}
formal = {p: digest(p) for p in previous['current_scope']['formal_files']}
formal_drift = [p for p,h in formal.items() if h != previous['current_scope']['formal_files'][p]]
old_report = json.loads((MALL / 'phase12_joint_verify_20261128.json').read_bytes())
old_drift = [dict(path=p, tested=h, current=digest(p))
             for p,h in old_report['input_hashes_after'].items() if digest(p) != h]
required_reviews = [MALL / 'phase13_qizhen_bridge_review_20261128.receiver_addendum.json',
                    MALL / 'phase13_identity_contract_review_20261128.final_addendum.json']
for path in required_reviews:
    json.loads(path.read_bytes())
artifacts = {str(p): digest(p) for p in sorted(MALL.glob('phase13*')) if p.is_file()}
catalog = MALL / 'catalog.json'
catalog_hash = digest(catalog)
method_ids = {name for group in groups for name in group['methods']}
if len(method_ids) != 6:
    raise ValueError('Distinct scoped method count is not six')
record = dict(schema='phase13-validated-checkpoint-v1',
    recorded_at=datetime.now().astimezone().isoformat(),
    goal_status='active', goal_complete=False, user_available_material='client only',
    agent_ids=previous['agent_ids'], agent_count=len(previous['agent_ids']),
    agents_created_replaced_or_closed=0, new_owned_production_repairs=0,
    new_complete_product_support=0, remaining=previous['remaining'],
    current_scoped_verifications=groups, distinct_methods=6,
    execution_model='Two independent processes, three distinct methods in each. The earlier weaker three-method execution is superseded, not added.',
    union_input_count=len(expected_union), cross_run_input_drift=cross_run_drift,
    post_run_input_drift=post_run_drift, formal_eight_hashes=formal, formal_eight_drift=formal_drift,
    identity_source_sha256=digest(ROOT / 'identity_state.py'),
    production_changes_since_prior_31=old_drift,
    source_change_note='The identity changes are shared, not authored by this phase. Exact ba-to-f6 and f6-to-5135 snapshots exist; b08-to-current exact source diff remains unknown.',
    sale_catalog_sha256=catalog_hash,
    sale_catalog_unchanged_since_phase12=catalog_hash == previous['sale_catalog_sha256'],
    native_static_progress=[
        'Manager static address and the SSRCfg named-parameter/member-publication path; lookup receiver prefix independently reviewed.',
        'Dual wrapper stores P and returns A; static dispatcher candidate forwards A+0x20 to A+0x18 when invoked with this=A.',
        'Two house-global writer byte candidates are aligned/reachable within explicitly candidate-started local CFGs; original-PE code bytes differ from the historical dump.',
    ],
    remaining_direct_edges=[
        'House G+0x48 table population, actual entry dynamic type and vtable+0xd8 accept target.',
        'Actual dual dispatcher invocation with A, sender owner capture, and Q initialization/nonzero source.',
        'Qizhen condition81 evaluator/counter mutation and complete original draw settlement.',
        'Original gift batch/rank consumption contracts and yanxin UI selection event binding.',
    ],
    historical_verifications='31/335/Node25 were not rerun and are not added to the six distinct scoped methods.',
    native_static_decode_is_business_test=False,
    no_game_launch_attach_or_service_restart=True, production_or_formal_saves_written=[],
    artifacts=artifacts, previous_checkpoint_sha256=digest(previous_path))
with OUT.open('x', encoding='utf-8') as stream:
    json.dump(record, stream, ensure_ascii=False, indent=2)
checked = json.loads(OUT.read_bytes())
print(json.dumps({key: checked[key] for key in ('recorded_at','agent_count',
    'distinct_methods','union_input_count','cross_run_input_drift','post_run_input_drift',
    'formal_eight_drift','identity_source_sha256','production_changes_since_prior_31',
    'sale_catalog_unchanged_since_phase12','goal_status')}, ensure_ascii=False, indent=2))
