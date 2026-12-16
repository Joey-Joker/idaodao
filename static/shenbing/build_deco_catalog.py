"""Crosscheck20 original native decorator rows against independent binary prefixes."""
from pathlib import Path
import hashlib,json,struct,sys

HERE=Path(__file__).resolve().parent


def build(path):
    path=Path(path);data=path.read_bytes();snapshots=[]
    for line in data.splitlines():
        event=json.loads(line);event=event.get('payload',event)
        if event.get('kind')=='shenbing_deco_resources':
            if event.get('error'):raise ValueError(event['error'])
            snapshots.append(event['snapshot'])
    if len(snapshots)!=1:raise ValueError('one decorator source snapshot required')
    snapshot=snapshots[0]
    if snapshot['missing'] or any(row.get('error') for row in snapshot['rows']):raise ValueError('incomplete native decorator source')
    requirements=json.loads((HERE/'deco_requirements.json').read_text(encoding='utf-8'))
    binary=json.loads((HERE/'deco_binary_headers.json').read_text(encoding='utf-8'))['by_id']
    enums=json.loads((HERE/'deco_enums.json').read_text(encoding='utf-8'))
    field_names={number:name for name,number in enums.items() if name.startswith('DF_')}
    types={number:name for name,number in enums.items() if name.startswith('DT_')}
    scopes={number:name for name,number in enums.items() if name.startswith('DST_')}
    result={}
    for original in snapshot['rows']:
        row=dict(original);raw=bytes.fromhex(row['raw'])
        if len(raw)!=0x158:raise ValueError('native decorator size')
        # Original49D97D7 registers this field through FLOAT helper70BB60,
        # despite its m_nLifeDamageValue name. Older reader versions usedS32.
        row['life_damage_value']=struct.unpack_from('<f',raw,0x94)[0]
        row['life_damage_value_raw']=struct.unpack_from('<I',raw,0x94)[0]
        known=binary[str(row['id'])]
        for field in ('group_id','categories','priority','fields','type','scope','level_group_ids','level_group_tip_ids','skill_categories'):
            if row[field]!=known[field]:raise ValueError('native/binary mismatch '+str(row['id'])+' '+field)
        for field,value in known['numeric_prefix'].items():
            if row[field]!=value:raise ValueError('native/binary numeric mismatch '+str(row['id'])+' '+field)
        row['field_names']=[field_names[i] for i in row['fields']]
        row['type_name']=types[row['type']];row['scope_name']=scopes[row['scope']]
        row['native_statement_pointers']={name:hex(struct.unpack_from('<Q',raw,offset)[0]) for name,offset in
           [('NeedsCostExtra',0xb0),('NeedsStatus',0xc8),('PreCast',0x120),('Logic',0x128)]}
        row['binary_crosscheck']='All fixed prefix fields and seven numeric scalars exactly match both Retail/JH original binary copies'
        row['server_supported']=False
        row['guard_reason']='Current offline Skills route has no authoritative decorator-aware damage/PreCast/piercing/cast-duration composition; client1B8 sync alone does not implement server gameplay'
        result[str(row['id'])]=row
    if set(map(int,result))!=set(requirements['deco_ids']):raise ValueError('decorator ID set mismatch')
    out={'schema':'original-shenbing-decorator-resources','version':1,
      'source':{'path':str(path.resolve()),'sha256':hashlib.sha256(data).hexdigest(),'native_table_rows':snapshot['count'],'stride':snapshot['stride']},
      'resources':result,'affected_level_rows':requirements['affected_rows'],'enums':enums,
      'client_sync':{'opcode':'0x1b8','encoder':'0x3bf1120','decoder':'0x3bf11c0','full_set_replacement':True},
      'support_limits':'Exact native resources plus independent binary crosscheck; no appearance-only or learned-skill substitution. Keep affected purchase/upgrade guards until authoritative skill effects exist.'}
    (HERE/'catalog_deco.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    return out


if __name__=='__main__':
    out=build(sys.argv[1]);print(json.dumps({'deco_ids':len(out['resources']),'affected_rows':len(out['affected_level_rows']),'server_supported':0}))
