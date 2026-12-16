from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MALL = ROOT / 'static/mall'
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase15_checkpoint_20261128.json'
PREV = OUT.with_name('phase14_validated_checkpoint_20261128.json')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


prev = json.loads(PREV.read_bytes())
for change in prev['exact_changes']:
    if digest(change['path']) != change['after_sha256']:
        raise ValueError('Phase14 production source drift: ' + change['path'])
formal = {p: digest(p) for p in prev['formal_eight_hashes']}
if formal != prev['formal_eight_hashes']:
    raise ValueError('Formal save drift')
catalog = digest(MALL / 'catalog.json')
if catalog != prev['sale_catalog_sha256']:
    raise ValueError('Sale catalog drift')
native_catalog = digest(ROOT / 'native_mall_catalog.py')
if native_catalog != prev['native_mall_catalog_sha256']:
    raise ValueError('Native sale catalog drift')

artifacts = [
    'phase15_dual_slot_20261128.json',
    'phase15_dual_slot_20261128.md',
    'phase15_paint_consumer_20261128.json',
    'phase15_paint_consumer_20261128.report.json',
]
for name in artifacts:
    if not (MALL / name).is_file():
        raise ValueError('Missing phase15 artifact: ' + name)

report = dict(
    schema='phase15-client-only-checkpoint-v1',
    recorded_at=datetime.now().astimezone().isoformat(),
    goal_status='active',
    goal_complete=False,
    user_available_material='client only',
    agent_ids=prev['agent_ids'],
    agent_count=9,
    all_original_nine_reused=True,
    new_owned_production_repairs=0,
    new_complete_product_support=0,
    remaining=prev['remaining'],
    evidence=[
        dict(domain='dual_career', report=str(MALL / 'phase15_dual_slot_20261128.json'),
             result='PE table 0x535D058 slots are 0x729B70, 0x729C20, 0x71D9C0; PE/dump/map hashes verified, but PE and historical dump lineage is unproven, so no historical callee window was taken.'),
        dict(domain='paint_activity14', report=str(MALL / 'phase15_paint_consumer_20261128.report.json'),
             result='Bounded client consumer edge 0x2BE8F80 -> 0x3203000 confirmed; result/UI fields only, no ticket debit, producer, settlement, persistence or pity mutation.'),
        dict(domain='alliance_and_seal', result='No new qualified seed. Seal chain candidate 0x1911B70 -> 0x1912000 remains unparsed; owner/lifecycle/real record and mall binding absent.'),
        dict(domain='vip', result='No real same-generation account VIP36 evidence; phase14 remains synthetic observer validation only.'),
        dict(domain='gifts', result='No new qualified 10631/9684/9388 consumer callee; special pools and Zanhua step semantics remain incomplete.'),
        dict(domain='house', result='No qualified G+0x48 writer or same-p object/vtable seed.'),
        dict(domain='yanxin', result='No new UI selection to actual scroll request handler binding.'),
    ],
    unchanged=dict(formal_eight_drift=[], sale_catalog_unchanged=True,
                   native_mall_catalog_unchanged=True, phase14_production_source_drift=[],
                   production_writes=[], formal_save_writes=[], sale_state_changes=[]),
    next_edges=[
        'Obtain a qualified same-generation client state source for VIP/alliance/seal conditions.',
        'Close an activity producer/settlement contract before enabling paint or Qinglong draws.',
        'Resolve dual PE/dump lineage before following 0x71D9C0.',
        'Resolve direct Zanhua step-state persistence or authoritative producer before implementing 9388.',
    ],
    artifacts={name: digest(MALL / name) for name in artifacts},
    previous_checkpoint_sha256=digest(PREV),
)
with OUT.open('x', encoding='utf-8') as stream:
    json.dump(report, stream, ensure_ascii=False, indent=2)
saved = json.loads(OUT.read_bytes())
print(json.dumps({'recorded_at': saved['recorded_at'], 'agent_count': saved['agent_count'],
                  'new_repairs': saved['new_owned_production_repairs'],
                  'new_support': saved['new_complete_product_support'],
                  'remaining_eligibility': saved['remaining']['missing_actual_eligibility'],
                  'remaining_uses': saved['remaining']['complete_use_pending'],
                  'goal_status': saved['goal_status']}, ensure_ascii=False))
