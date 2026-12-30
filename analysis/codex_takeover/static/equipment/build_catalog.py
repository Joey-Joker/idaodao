"""Build exact ordinary EquipmentTable resources from a complete pure snapshot."""
from pathlib import Path
import argparse,collections,hashlib,json,struct
HERE=Path(__file__).resolve().parent
REQUIRED=(6003084,6005040,6006040,6004040,6008102)

def build(source,destination=HERE/'catalog.json'):
    source=Path(source);rows=[];head=None;done=None;errors=[]
    for line in source.read_text(encoding='utf-8').splitlines():
        outer=json.loads(line);p=outer.get('payload',outer.get('message',{}).get('payload',{}))
        if p.get('kind')=='equipment_catalog_table':head=p
        elif p.get('kind')=='equipment_catalog_batch':rows.extend(p['rows'])
        elif p.get('kind')=='equipment_catalog_done':done=p
        elif p.get('kind')=='equipment_catalog_failed':errors.append(p)
    if errors or head is None or done is None or done['total']!=len(rows) or done['scanned']!=head['count'] or done['position_read_failures']!=0:
        raise ValueError('Incomplete EquipmentTable snapshot')
    assert head['stride']==0x6e8
    items={};array_fields=('positions','position_places','martial_art_demand','job_demand','sex_demand','equip_careers','condition_types')
    for entry in rows:
        r=dict(entry);tid=r['id'];raw=bytes.fromhex(r['raw_hex'])
        if len(raw)!=0x6e8 or struct.unpack_from('<I',raw)[0]!=tid or str(tid) in items:raise ValueError('Invalid/duplicate EquipmentTable raw row')
        for key in array_fields:
            if type(r[key]) is not list or any(type(v) is not int for v in r[key]):raise ValueError('Missing '+key+' for '+str(tid))
        for key in ('name','use_condition','use_condition_fail_tip'):
            if type(r[key]) is not str:raise ValueError('Unreadable '+key+' for '+str(tid))
        if not any(0<=v<16 for v in r['positions']):raise ValueError('Nonordinary EquipmentTable row')
        r['template_id']=tid;r['allowed_slots']=[v for v in r['positions'] if 0<=v<16]
        r['set_id']=struct.unpack_from('<I',raw,0x4f4)[0]
        r['equip_type']=struct.unpack_from('<I',raw,0x548)[0]
        if r['equip_type'] not in (0,1,2):raise ValueError('Unknown eEquipType')
        r['allowed_containers']=[1] if r['positions'][0] in (13,14) else {0:[1,8],1:[1],2:[8]}[r['equip_type']]
        for key,off in [('level_min',0x18),('level_max',0x1c),('binding',0x98),('equip_career',0x2cc),('durability',0x2ec)]:
            if r[key]!=struct.unpack_from('<i',raw,off)[0]:raise ValueError('Field/raw mismatch '+key)
        r['raw_sha256']=hashlib.sha256(raw).hexdigest();items[str(tid)]=r
    if not all(str(i) in items for i in REQUIRED):raise ValueError('Missing requested ordinary equipment templates')
    doc={'schema':'original-equipment-resources','version':1,'source':str(source.resolve()),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
         'table':dict(world_offset=0x298,row_stride=0x6e8,total_rows=head['count'],ordinary_rows=len(items)),
         'enums':{'binding':{'0':'BIND_NONE','1':'BIND_USE','2':'BIND_GET'},'sex':{'1':'SEX_MALE','2':'SEX_FEMALE','3':'SEX_LOLI'},'equip_type':{'0':'EQUIP_TYPE_NONE','1':'EQUIP_TYPE_PVE','2':'EQUIP_TYPE_PVP'}},
         'field_evidence':'static/mall/fashion_resources/item_fields.json: current native reflection4B4D1D8..4B5AE66; BindType4B5DB98..4B5DC02; SexDemand4B5DC98..4B5DD08',
         'items':items,'audit':{'slot_counts':dict(collections.Counter(v for r in items.values() for v in r['allowed_slots'])),'binding_counts':dict(collections.Counter(r['binding'] for r in items.values())),
         'equip_type_counts':dict(collections.Counter(r['equip_type'] for r in items.values())),
         'nonempty_use_conditions':sum(bool(r['use_condition']) for r in items.values()),'requested_templates':list(REQUIRED)},
         'policy':['Only explicit current EquipmentTable slot references, no item-ID career/slot inference.','Source has full raw row bytes for separate attribute analysis.','Equipment bonuses such as nSTR are not inferred wear requirements.','Nonempty unsupported condition scripts must not be bypassed.','Binding resource enum and instance flags are distinct; BIND_USE transition preserves other instance bits.','eEquipType at548: native enum NONE0/PVE1/PVP2; sender routes1->container1,2->container8,NONE keeps request. Original first positions13/14 force container1. See pvp_domain_evidence.json.']}
    Path(destination).write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'rows':len(items),'audit':doc['audit'],'requested':{str(i):{k:items[str(i)][k] for k in ('name','allowed_slots','level_min','level_max','martial_art_demand','job_demand','sex_demand','binding','equip_career','equip_careers','use_condition','condition_types','position_places')} for i in REQUIRED}},ensure_ascii=False,indent=2))
    return doc
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source');a=parser.parse_args();build(a.source)
