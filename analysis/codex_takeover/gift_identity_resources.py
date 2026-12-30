"""Bridge one verified IdentityEquip definition into fixed gift compilation.

The original mall snapshot omitted this equipment table. This does not execute
tool-use scripts, change wear eligibility, or invent any gift acquisition route.
"""
import copy,hashlib,struct
from identity_tools import row,policies,PATH

TOOL_ID=4022007
RAW_SHA256='e5a60799bbc35b96fa672324ed524555767e1f9cdd1d0a9c99eac8b2220896bf'

def extend_item_resources(items,bindings):
    resource=row(TOOL_ID);raw=bytes.fromhex(resource['raw']);equipment=resource['equipment']
    if (resource['id']!=TOOL_ID or resource['source_table']!=0x2b0 or resource['kind']!='equipment'
        or len(raw)!=0x6e8 or hashlib.sha256(raw).hexdigest()!=RAW_SHA256
        or resource['raw_sha256']!=RAW_SHA256 or struct.unpack_from('<I',raw)[0]!=TOOL_ID):
        raise ValueError('Original fixed-gift tool identity changed')
    binding=struct.unpack_from('<i',raw,0x98)[0]
    uses=struct.unpack_from('<i',raw,0xbc)[0]
    if binding!=1 or equipment['binding']!=binding or uses!=100 or equipment['positions']!=[2]:
        raise ValueError('Original fixed-gift quiver policy changed')
    if any(equipment[k] for k in ('expire_type','expire_duration','expire_type2','expire_duration2',
        'count_limit_id','ext_param_type','type_param','equip_ext_type')):
        raise ValueError('Unsupported extended or timed fixed-gift tool')
    # Both original expiry schedules must be empty too. Retained addresses are
    # never dereferenced: only vector lengths in the captured row are checked.
    for off in (0x1c8,0x1f8):
        begin,end,capacity=struct.unpack_from('<QQQ',raw,off)
        if end!=begin or capacity<end:raise ValueError('Fixed-gift tool expiry schedule')
    policy=policies()[TOOL_ID]
    if policy.kind!='equipment' or policy.stack_limit!=1 or policy.use_count!=uses or policy.durability!=equipment['durability']:
        raise ValueError('Runtime and fixed-gift tool policy differ')
    items=copy.deepcopy(items);bindings=dict(bindings);key=str(TOOL_ID)
    original=items.get(key)
    if original is not None and (original.get('kind')!='equipment' or original.get('source_table')!=0x2b0):
        raise ValueError('Conflicting fixed-gift tool resource table')
    if TOOL_ID in bindings and bindings[TOOL_ID]!=binding:raise ValueError('Conflicting fixed-gift tool binding')
    items[key]=dict(template_id=TOOL_ID,name=resource['name'],kind='equipment',source_table=0x2b0,
        stack_limit=equipment['stack_limit'],durability=equipment['durability'],
        ext_param_type=equipment['ext_param_type'],type_param=equipment['type_param'],
        level_min=resource['min_level'],level_max=resource['max_level'],use_count=uses,
        raw_sha256=RAW_SHA256)
    bindings[TOOL_ID]=binding
    evidence=dict(template_id=TOOL_ID,source=str(PATH),source_sha256=hashlib.sha256(PATH.read_bytes()).hexdigest(),
        source_table=0x2b0,raw_sha256=RAW_SHA256,binding=binding,use_count=uses,
        boundary='Original permanent IdentityEquip item; ordinary mall capture omitted table2B0. No item or acquisition route granted.')
    return items,bindings,[evidence]
