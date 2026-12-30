from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MALL = ROOT / 'static/mall'
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase16_checkpoint_20261128.json'
PREV = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase15_checkpoint_20261128.json'

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

prev = json.loads(PREV.read_bytes())
artifacts = [
    'phase16_pe_direct_edges_20261128.py',
    'phase16_pe_direct_edges_20261128.json',
    'phase16_paint_callgraph_20261128.json',
    'phase16_qizhen_counter_binding_20261128.json',
    'phase16_house_pe_g48_20261128.json',
    'phase16_house_pe_g48_20261128.md',
    'phase16_dual_slot_20261128.json',
    'phase16_yanxin_send_path_20261128.json',
    'phase16_yanxin_send_path_20261128.md',
    'phase16_gift_consumer_binding_20261128.json',
]
for name in artifacts:
    if not (MALL / name).is_file():
        raise ValueError('Missing phase16 artifact: ' + name)

remaining = prev['remaining']
report = {
    'schema': 'phase16-client-only-checkpoint-v1',
    'recorded_at': datetime.now().astimezone().isoformat(),
    'goal_status': 'active',
    'goal_complete': False,
    'user_available_material': 'client only',
    'agent_ids': prev['agent_ids'],
    'agent_count': 9,
    'all_original_nine_reused': True,
    'agent_results_received': 7,
    'pending_agent_ids': [prev['agent_ids'][1], prev['agent_ids'][4]],
    'new_owned_production_repairs': 0,
    'new_complete_product_support': 0,
    'remaining': remaining,
    'evidence': [
        {'domain': 'current_pe_direct_edges', 'report': str(MALL / 'phase16_pe_direct_edges_20261128.json'), 'result': 'Current PE SHA verified. 0x1912000 and 0x71D9C0 do not form authenticated function boundaries in the current PE windows; 0x3203000 is a short anomalous window. Literal scans alone do not bind gift IDs to consumers.'},
        {'domain': 'paint', 'report': str(MALL / 'phase16_paint_callgraph_20261128.json'), 'result': '0x68B3 response dispatch reaches 0x2BE8990 and type 2 reaches 0x3203000; no debit, producer, settlement, persistence or pity edge.'},
        {'domain': 'qizhen', 'report': str(MALL / 'phase16_qizhen_counter_binding_20261128.json'), 'result': 'DRAW response updates local record time/entry state; no iFree_num, pool counter, pity or local persistence writer.'},
        {'domain': 'dual_career', 'report': str(MALL / 'phase16_dual_slot_20261128.json'), 'result': '0x71D9C0 maps to current PE offset 0x31D9C0 but decodes only 1c bf; second-slot contract remains unknown.'},
        {'domain': 'house', 'report': str(MALL / 'phase16_house_pe_g48_20261128.json'), 'result': 'Two G+0x48 candidates fail current-PE byte identity against the historical dump; no migration.'},
        {'domain': 'yanxin', 'report': str(MALL / 'phase16_yanxin_send_path_20261128.json'), 'result': 'Historical UI/send chain lacks same-build binding to current PE; no request handler or RID/slot contract.'},
        {'domain': 'gifts', 'report': str(MALL / 'phase16_gift_consumer_binding_20261128.json'), 'result': '10631/9684/9388 still lack a qualified actual consumer callee or complete receipt/persistence edge.'},
        {'domain': 'vip', 'report': str(MALL / 'static/learning/status_vip_observer_20261127.evidence.json'), 'result': 'No same-generation real account VIP state source; synthetic observer validation remains insufficient for the 142 eligibility rows.'},
    ],
    'unchanged': {
        'production_writes': [],
        'formal_save_writes': [],
        'sale_state_changes': [],
        'new_supported_products': [],
        'catalog_claim': 'not modified by phase16; inherited phase15 checkpoint remains the baseline',
    },
    'next_edges': [
        'Collect pending Carver and Herschel results.',
        'Keep VIP/alliance/seal eligibility unresolved without a real same-generation state source.',
        'Keep paint/qizhen unresolved until debit, producer, settlement and persistence edges are directly bound.',
    ],
    'artifacts': {name: digest(MALL / name) for name in artifacts},
    'previous_checkpoint_sha256': digest(PREV),
}
if OUT.exists():
    raise FileExistsError(str(OUT))
OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
saved = json.loads(OUT.read_bytes())
print(json.dumps({'recorded_at': saved['recorded_at'], 'agent_count': saved['agent_count'], 'received': saved['agent_results_received'], 'pending': len(saved['pending_agent_ids']), 'new_repairs': saved['new_owned_production_repairs'], 'new_support': saved['new_complete_product_support'], 'goal_status': saved['goal_status']}, ensure_ascii=False))
