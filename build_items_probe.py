"""Build two resource-verified consumable instances; no install or launch."""
from pathlib import Path
import json,hashlib
from native_items import NormalItem,build_update

HERE=Path(__file__).resolve().parent
source=HERE/'static/feature_resources/runtime_20261029_082614/items.jsonl'
rows={}
for line in source.read_text(encoding='utf8').splitlines():
    row=json.loads(line).get('payload',{})
    if row.get('kind')=='native_item_resource' and row.get('id') in (2220250,2002018):
        rows[row['id']]=row
assert set(rows)=={2220250,2002018}
items=[NormalItem(2220250,0x7000000000000001,5,0),
       NormalItem(2002018,0x7000000000000002,5,1)]
for i in items:
    r=rows[i.template_id]
    assert r['levelMin']==1 and r['useNum']==1 and r['packMax']>=5
    assert r['cooldown']==180000
packet=build_update(items)
out=HERE/'items_candidate.inner.bin'
out.write_bytes(packet)
manifest=dict(bytes=len(packet),sha256=hashlib.sha256(packet).hexdigest(),opcode='0x3e82',
              status='RESOURCE_VERIFIED_WIRE_CANDIDATE: requires native bag/use runtime test',
              items=[dict(**i.__dict__,name=rows[i.template_id]['name']) for i in items],
              resource_source=str(source),resource_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
              resources=list(rows.values()),
              effects='native_item_effects.make_inventory(actor_id); DA3 type26 current/max power pairs',
              assumptions=['Normal-item wire type2, extension subtype0 need native instance display/use test',
                           'GUIDs are new unique offline instance identifiers',
                           'Only these two immediate self restores are modeled; no general buff/arena/food system',
                           'Per-item180s cooldown enforced server-side; native cooldown UI pending'],
              runtime_prerequisite='Current ItemTable lookup confirms both IDs and category6 actor bag component exists')
(HERE/'items_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(manifest,ensure_ascii=False))
