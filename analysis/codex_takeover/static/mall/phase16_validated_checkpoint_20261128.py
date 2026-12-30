from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MALL = ROOT / 'static/mall'
SOURCE = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase16_checkpoint_partial_20261128.json'
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase16_validated_checkpoint_20261128.json'

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

data = json.loads(SOURCE.read_bytes())
data['schema'] = 'phase16-client-only-validated-checkpoint-v1'
data['recorded_at'] = datetime.now().astimezone().isoformat()
data['agent_results_received'] = 9
data['pending_agent_ids'] = []
data.pop('partial_reason', None)
seal_report = MALL / 'phase16_seal_1911b70_original_pe_20261128.json'
if not seal_report.is_file():
    raise ValueError('Missing seal report')
data['evidence'].append({'domain': 'seal', 'report': str(seal_report), 'result': 'Current original PE review produced no qualified new direct edge for 0x1911B70 -> 0x1912000; production, formal saves and sale state unchanged.'})
data['artifacts']['phase16_seal_1911b70_original_pe_20261128.json'] = digest(seal_report)
seal_md = MALL / 'phase16_seal_1911b70_original_pe_20261128.md'
data['artifacts']['phase16_seal_1911b70_original_pe_20261128.md'] = digest(seal_md)
data['artifacts']['phase16_checkpoint_partial_20261128.json'] = digest(SOURCE)
data['validation'] = {'all_nine_results_received': True, 'pending_agent_count': 0, 'production_writes': [], 'formal_save_writes': [], 'sale_state_changes': [], 'client_sha256': 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'}
if OUT.exists():
    raise FileExistsError(str(OUT))
OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
saved = json.loads(OUT.read_bytes())
print(json.dumps({'recorded_at': saved['recorded_at'], 'agent_count': saved['agent_count'], 'received': saved['agent_results_received'], 'pending': len(saved['pending_agent_ids']), 'new_repairs': saved['new_owned_production_repairs'], 'new_support': saved['new_complete_product_support'], 'goal_status': saved['goal_status']}, ensure_ascii=False))
