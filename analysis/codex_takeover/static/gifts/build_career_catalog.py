"""Compile complete literal career branches from retained original resources."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gift_catalog import compile_row, parse_fixed
from gift_career_rules import BRANCH

snapshot = ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
rowpath = ROOT/'static/gifts/item_gift_rows.json'
itempath = ROOT/'static/mall/item_catalog.json'
rows = json.loads(rowpath.read_text(encoding='utf8'))['items']
items = json.loads(itempath.read_text(encoding='utf8'))['items']
bindings = {}
done = []
for line in snapshot.read_text(encoding='utf8').splitlines():
    event = json.loads(line).get('payload', {})
    if event.get('kind') == 'gift_item_binding_rows':
        bindings.update({row['id']: row['binding'] for row in event['rows']})
    elif event.get('kind') == 'gift_resource_done':
        done.append(event)
if len(done) != 1 or done[0]['errors'] or len(bindings) != done[0]['count']:
    raise ValueError('incomplete original binding snapshot')

rules = {}
for row in rows.values():
    script = row['other_effect'].strip()
    if 'GetActorCareer()' not in script or '30天' in row['name']:
        continue
    matches = list(BRANCH.finditer(script))
    if not matches or script[matches[0].start():] != ''.join(m.group(0) for m in matches) + 'end':
        continue
    prefix = script[:matches[0].start()]
    source_binding = bindings.get(row['id'])
    if source_binding not in (0, 1, 2):
        continue
    branches = {}
    try:
        for match in matches:
            career = int(match.group(1))
            if career in branches or career not in range(14):
                raise ValueError('invalid career branch')
            branch_script = prefix + match.group(2)
            grants = parse_fixed(branch_script)
            # Missing equipment binding remains unknown. Runtime requires an
            # already bound source before delivering such an item.
            branch_bindings = dict(bindings)
            branch_bindings[row['id']] = 2
            for grant in grants:
                branch_bindings.setdefault(grant['template_id'], None)
            compiled = compile_row(dict(row, other_effect=branch_script), items, branch_bindings)
            branches[career] = compiled['grants']
        # With no matching condition Lua still executes any unconditional
        # prefix. Validate it using the same item and effect checks.
        if prefix.strip():
            prefix_grants = parse_fixed(prefix)
            prefix_bindings = dict(bindings)
            prefix_bindings[row['id']] = 2
            for grant in prefix_grants:
                prefix_bindings.setdefault(grant['template_id'], None)
            prefix_row = compile_row(dict(row, other_effect=prefix), items, prefix_bindings)
            for career in set(range(14))-set(branches):
                branches[career] = prefix_row['grants']
    except ValueError:
        continue
    compiled.update(binding=source_binding, script=script, mode='native_career', career_grants=branches)
    compiled.pop('grants')
    rules[str(row['id'])] = compiled

out = {'schema': 'tianya-career-gifts', 'version': 1,
       'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in (snapshot, rowpath, itempath)}, 'items': rules}
path = ROOT/'static/gifts/career_gift_catalog.json'
path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf8')
print(f'{len(rules)} career gift rules written to {path}')
