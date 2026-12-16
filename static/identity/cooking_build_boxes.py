"""Normalize the retained actual four-item box capture, no process access."""
from pathlib import Path
import sys,json,hashlib,struct
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from identity_cooking import catalog
HERE=Path(__file__).resolve().parent
def build(source=HERE/'activity_resources_20261101_101929.json'):
    source=Path(source);raw=source.read_bytes();doc=json.loads(raw)
    if doc.get('read_only')is not True or doc.get('method')!='ReadProcessMemory':raise ValueError('original owned cook-box capture required')
    snap=doc['snapshot']['cook_boxes']
    if snap['missing']or {r['template_id']for r in snap['rows']}!={2220157,2220158,2220400,2220488}:raise ValueError('four original cook-box rows required')
    items={}
    for row in snap['rows']:
        b=bytes.fromhex(row['raw'])
        if(len(b)!=0x6e8 or hashlib.sha256(b).hexdigest()!=row['raw_sha256']or struct.unpack_from('<I',b)[0]!=row['template_id']
            or struct.unpack_from('<i',b,0xbc)[0]!=row['use_num']or struct.unpack_from('<i',b,0x1e0)[0]!=row['count_limit_id']):
            raise ValueError('original cook-box packed row mismatch')
        items[str(row['template_id'])]=dict(row,native_verified=True)
    limits={}
    for row in snap['item_limits']['rows']:
        b=bytes.fromhex(row['raw'])
        if len(b)!=32 or struct.unpack('<8i',b)!=tuple(row[k]for k in('id','day_limit','week_limit','day_hour','day_minute','week_day','week_hour','week_minute')):
            raise ValueError('original cook-box count limit mismatch')
        limits[str(row['id'])]=dict(row,native_verified=True)
    original=HERE/catalog().data['sources']['boxes']['file']
    if hashlib.sha256(original.read_bytes()).hexdigest()!=catalog().data['sources']['boxes']['sha256']:raise ValueError('original MingYu box XML changed')
    out=dict(schema='original-cook-box-resources-v1',sources=[dict(file=str(source.relative_to(CORE)),sha256=hashlib.sha256(raw).hexdigest()),
        dict(file=str(original.relative_to(CORE)),sha256=hashlib.sha256(original.read_bytes()).hexdigest())],items=items,limits=limits,
        extra_drop_headers=snap['drop_headers'],policy=dict(id='offline-original-selected-box-materials-no-missing-extras-v1',approved=True,
            original_extra_drop_restored=False,extra_random_bonus='none for missing5400/5401/5402',base_choices='original iItemsID/iItemsNum/iSelectType',
            bind_type='original1 force-bound/2 force-unbound/3 source-box-bound-flag',permanent='original use_num=-1',
            weekly='original item count-limit group16,10/week; existing shared item-limit counters, no independent second quota'))
    (HERE/'cooking_box_resources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print([(k,r['use_num'],r['count_limit_id'])for k,r in items.items()]);return out
if __name__=='__main__':build()
