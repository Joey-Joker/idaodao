from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MALL = ROOT / 'static/mall'
SOURCE = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase16_checkpoint_20261128.json'
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase16_checkpoint_partial_20261128.json'

data = json.loads(SOURCE.read_bytes())
data['schema'] = 'phase16-client-only-checkpoint-partial-v1'
data['recorded_at'] = datetime.now().astimezone().isoformat()
data['agent_results_received'] = 8
data['pending_agent_ids'] = [data['agent_ids'][1]]
data['partial_reason'] = 'Carver was asked to stop expansion and return a bounded result; no final response had arrived when this checkpoint was written.'
data['evidence'].append({'domain': 'transfer', 'report': 'no phase16 artifact; agent returned bounded no-new-edge result', 'result': 'No qualified new direct edge; no production modification.'})
data['artifacts']['phase16_checkpoint_20261128.json'] = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
if OUT.exists():
    raise FileExistsError(str(OUT))
OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'recorded_at': data['recorded_at'], 'agent_count': data['agent_count'], 'received': data['agent_results_received'], 'pending': len(data['pending_agent_ids']), 'goal_status': data['goal_status']}, ensure_ascii=False))
