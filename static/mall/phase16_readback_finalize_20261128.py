import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MALL = ROOT / 'static/mall'
CHECKPOINT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase16_validated_checkpoint_20261128.json'
PHASE14 = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase14_validated_checkpoint_20261128.json'

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

data = json.loads(CHECKPOINT.read_bytes())
checkpoint_before = digest(CHECKPOINT)
previous = json.loads(PHASE14.read_bytes())
exact = []
for change in previous['exact_changes']:
    actual = digest(change['path'])
    exact.append({'path': change['path'], 'expected_after_sha256': change['after_sha256'], 'actual_sha256': actual, 'match': actual == change['after_sha256']})
formal = {path: digest(path) for path in previous['formal_eight_hashes']}
data['validation']['hash_readback'] = {
    'phase14_exact_changes': exact,
    'phase14_exact_changes_match': all(item['match'] for item in exact),
    'formal_eight_hashes_match': formal == previous['formal_eight_hashes'],
    'sale_catalog_match': digest(MALL / 'catalog.json') == previous['sale_catalog_sha256'],
    'native_mall_catalog_match': digest(ROOT / 'native_mall_catalog.py') == previous['native_mall_catalog_sha256'],
}
data['validation']['checkpoint_before_readback_sha256'] = checkpoint_before
data['validation']['readback_command_completed'] = True
CHECKPOINT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
saved = json.loads(CHECKPOINT.read_bytes())
print(json.dumps({'checkpoint_sha256': digest(CHECKPOINT), 'exact_changes_match': saved['validation']['hash_readback']['phase14_exact_changes_match'], 'formal_match': saved['validation']['hash_readback']['formal_eight_hashes_match'], 'sale_catalog_match': saved['validation']['hash_readback']['sale_catalog_match'], 'native_catalog_match': saved['validation']['hash_readback']['native_mall_catalog_match']}, ensure_ascii=False))
