from pathlib import Path
import collections,hashlib,json,sys,os,tempfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from gift_catalog import compile_row
from gift_identity_resources import extend_item_resources
SOURCE=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
events=[json.loads(line).get('payload',{}) for line in SOURCE.read_text(encoding='utf-8').splitlines()]
done=[e for e in events if e.get('kind')=='gift_resource_done']
if len(done)!=1 or done[0]['errors']:raise ValueError('incomplete source snapshot')
rows=[r for e in events if e.get('kind')=='gift_item_rows' for r in e['rows']]
bindings={r['id']:r['binding'] for e in events if e.get('kind')=='gift_item_binding_rows' for r in e['rows']}
if len(rows)!=done[0]['matched'] or len(bindings)!=done[0]['count']:raise ValueError('source row count mismatch')
items=json.loads((ROOT/'static/mall/item_catalog.json').read_text(encoding='utf-8'))['items']
items,bindings,tool_sources=extend_item_resources(items,bindings)
supported={};rejected={};counts=collections.Counter()
for row in rows:
    is_gift=('AddGoods' in row['other_effect'] or 'RandomBox' in row['other_effect'] or row['use_rewards']
             or row['gift_drop_ctrl'] or row['reward_id'] or any(t in row['name'] for t in ('盒','礼包','宝箱')))
    if not is_gift:continue
    try:supported[str(row['id'])]=compile_row(row,items,bindings)
    except ValueError as error:
        rejected[str(row['id'])]={'name':row['name'],'reason':str(error)};counts[str(error)]+=1
doc={'schema':'tianya-fixed-gifts','version':1,'source':str(SOURCE),'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
     'source_counts':done[0],'items':supported,'unsupported':rejected,
     'additional_item_sources':tool_sources,
     'binding_policy':'Explicit true binds; omitted binding propagates source use/get binding and actual source flag; target BIND_GET binds. Explicit false suppresses propagation. Offline policy: original server Lua absent. 1410008 -> bound180932 additionally confirmed by original description.'}
target=HERE/'fixed_gift_catalog.json';temporary=None
try:
    with tempfile.NamedTemporaryFile(dir=HERE,prefix=target.name+'.',suffix='.tmp',delete=False) as stream:
        temporary=Path(stream.name)
        stream.write(json.dumps(doc,ensure_ascii=False,indent=2).encode('utf-8'))
        stream.flush();os.fsync(stream.fileno())
    os.replace(temporary,target);temporary=None
finally:
    if temporary is not None:temporary.unlink(missing_ok=True)
print(json.dumps({'supported':len(supported),'rejected':len(rejected),'reasons':dict(counts),'target':supported.get('1410008')},ensure_ascii=False,indent=2))
