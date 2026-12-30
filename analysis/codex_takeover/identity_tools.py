"""Original IdentityEquip2B0 tools and native container7 wear plans.

Source: read-only owned-client snapshot; full raw original rows and qualification
vectors retained. 1D410B0 maps wire7 slot to native slot+887, independently of
ordinary PVE/PVP equipment. Verified GET tools retain their instance deadline.
"""
import copy,hashlib,json,struct
from functools import lru_cache
from pathlib import Path
from dataclasses import asdict,replace
from native_items import EquipmentItem,build_update,build_result,build_equip_notification,decode_transfer
from equipment_protocol import equipment_quantity,bound_flags

PATH=Path(__file__).resolve().parent/'static/identity/activity_resources_20261101_081925.json'
CONTAINER=7
SLOTS=7

@lru_cache(maxsize=1)
def _catalog():
    doc=json.loads(PATH.read_text(encoding='utf8'))
    if not doc.get('read_only') or doc.get('method')!='ReadProcessMemory':raise ValueError('Tool original snapshot provenance')
    rows=doc['snapshot']['fishing_equipment']['rows'];out={}
    for row in rows:
        if row['source_table']!=0x2b0:continue
        raw=bytes.fromhex(row['raw']);tid=row['id'];r=row['equipment']
        if len(raw)!=0x6e8 or struct.unpack_from('<I',raw)[0]!=tid or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:raise ValueError('Tool raw identity/hash')
        if not r['positions'] or any(type(v)is not int or not 0<=v<SLOTS for v in r['positions']):raise ValueError('Original tool positions')
        if r['binding'] not in (0,1,2):raise ValueError('Original tool binding')
        if tid in out:raise ValueError('Duplicate original tool')
        out[tid]=copy.deepcopy(row)
    if len(out)!=39:raise ValueError('Original IdentityEquip39 rows missing')
    return out

def rows():return copy.deepcopy(_catalog())
def row(tid):
    try:return copy.deepcopy(_catalog()[tid])
    except KeyError:raise ValueError('Not original identity equipment') from None
def policies():
    from native_purchase_store import ItemPolicy
    return {tid:ItemPolicy('equipment',1,r['equipment']['durability'],(0,1),max(0,struct.unpack_from('<i',bytes.fromhex(r['raw']),0xbc)[0])) for tid,r in _catalog().items()}

def require_eligible(tid,slot,role,*,item=None,now=None):
    resource=row(tid);r=resource['equipment']
    if slot not in r['positions']:raise ValueError('身份工具部位不匹配')
    if role['level']<resource['min_level'] or resource['max_level'] and role['level']>resource['max_level']:raise ValueError('身份工具等级不足')
    gender={0:1,1:2,2:3}[int.from_bytes(bytes.fromhex(role['model'])[:4],'big')]
    if r['sex_demand'] and gender not in r['sex_demand']:raise ValueError('身份工具性别条件')
    for k in ('martial_art_demand','equip_careers'):
        if r[k] and -1 not in r[k] and role['career'] not in r[k]:raise ValueError('身份工具门派条件')
    chosen={v['identity_id'] for v in role['core']['identities'] if v['identity_state']==2}
    if r['job_demand'] and -1 not in r['job_demand'] and not chosen.intersection(r['job_demand']):raise ValueError('身份工具身份条件')
    if r['use_condition'] or any(r['condition_types']) or any(r[k] for k in ('preprocess_type','extra_effect_type','count_limit_id')):raise ValueError('身份工具原特殊条件尚未接通')
    if r['expire_type'] or r['expire_type2']:
        from native_item_lifetime import rules,activate
        expected={k:r[k]for k in('expire_type','expire_duration','expire_type2','expire_duration2')}
        expected.update(expire_cron_bytes=0,expire_cron2_bytes=0)
        if (r['expire_type']!=2 or r['expire_type2']or rules().get(str(tid))!=expected
            or item is None or now is None or item.template_id!=tid):
            raise ValueError('限时身份工具需要原到期记录')
        activate(item,now)
    return resource

def decode_request(mid,inner,actor):
    if mid!=0x3e80 or len(inner)<29 or inner[28]!=1:return None
    command=decode_transfer(inner)
    if CONTAINER not in (command['source'],command['destination']):return None
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('身份工具请求角色不匹配')
    return dict(command,action='tool_move')

def quote(role,items,equipped,command,*,bag_slots=32,now=None):
    from original_bag_layout import MAX_ORDINARY_SLOTS
    if type(bag_slots)is not int or not 32<=bag_slots<=MAX_ORDINARY_SLOTS:raise ValueError('身份工具背包容量无效')
    src=(command['source'],command['source_slot']);dst=(command['destination'],command['destination_slot'])
    for c,s in (src,dst):
        if type(s)is not int or c not in (2,CONTAINER) or not 0<=s<(bag_slots if c==2 else SLOTS):raise ValueError('身份工具转移槽位无效')
    equipment_quantity(command['count'])
    all_items=[*items,*equipped]
    source=next((i for i in all_items if (i.container,i.position)==src),None)
    dest=next((i for i in all_items if (i.container,i.position)==dst),None)
    if type(source)is not EquipmentItem or source.lingshi is not None:raise ValueError('源位置不是身份工具')
    row(source.template_id)
    if src==dst:return {'response':[build_result(1,0,source.template_id,command['callback'])]}
    if dest is not None and (type(dest)is not EquipmentItem or dest.lingshi is not None):raise ValueError('身份工具目标无法交换')
    flags={}
    for item,loc in ((source,dst),(dest,src)):
        if item is None:continue
        if loc[0]==CONTAINER:
            resource=require_eligible(item.template_id,loc[1],role,item=item,now=now)
            flags[str(item.guid)]=bound_flags(item.flags,resource['equipment']['binding'],equipping=True)
    moved=[replace(source,container=dst[0],position=dst[1],flags=flags.get(str(source.guid),source.flags))]
    if dest is not None:moved.append(replace(dest,container=src[0],position=src[1],flags=flags.get(str(dest.guid),dest.flags)))
    occupied={(i.container,i.position) for i in moved};clear=[k for k in (src,dst) if k not in occupied]
    load=source.guid if dst[0]==CONTAINER else dest.guid if dest else 0
    unload=source.guid if src[0]==CONTAINER else dest.guid if dest else 0
    return {'equipment_move':{'source':asdict(source),'destination':asdict(dest) if dest else None,'to':list(dst),'flags':flags},
            'response':[build_update(moved,clear=clear),build_equip_notification(load,unload),build_result(1,0,source.template_id,command['callback'])]}
