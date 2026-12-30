"""Retain exact IdentityEquip fishing tool rows and original container7 mapping."""
from pathlib import Path
import hashlib,json,os,struct
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'activity_resources_20261101_081020.json'

def main():
    j=json.loads(SOURCE.read_text(encoding='utf-8'))
    if j.get('read_only')is not True or j.get('method')!='ReadProcessMemory':raise ValueError('Owned pure RPM provenance required')
    snap=j['snapshot']['fishing_equipment'];rows={}
    for row in snap['rows']:
        if row['source_table']!=0x2b0 or row['kind']!='equipment':continue
        raw=bytes.fromhex(row['raw'])
        if len(raw)!=0x6e8 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:raise ValueError('Tool full resource provenance')
        positions=row['equipment']['positions']
        if positions not in ([4],[6]):raise ValueError('Unexpected original fishing tool position')
        out=dict(row);out.update(container=7,native_slot=0x377+positions[0],tool_type='rod'if positions==[4]else'bait',
                                 binding=struct.unpack_from('<i',raw,0x98)[0],sell_mode=struct.unpack_from('<i',raw,0x9c)[0])
        rows[str(row['id'])]=out
    if len(rows)!=15:raise ValueError('Incomplete exact fishing tools')
    doc=dict(schema='original-identity-fishing-equipment',version=1,items=rows,
             source=dict(file=SOURCE.name,sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),session=j['session'],exe_sha256=j['exe_sha256']),
             native_mapping=dict(container=7,base=0x377,source='3E82 consumer1D410B0 cmp cl7;1D410B5 lea edi,[rax+377];next container8 base37E',
                                 fishing_float_consumer='287CA14 native-slot37B→3770460→template+20→GetFishingFloatNpcId',
                                 music_consumer='18E5AB0 /18E5C1A native-slot37A for identity instrument'),
             limitations=['Equipment identity tools are from world+2B0, not normal item or world+298 PVE/PVP equipment.',
                          'Original durability0 is valid and must not be treated as broken.',
                          'Original bait rows specify equipped probability bonuses; per-catch bait consumption is not invented.'])
    target=HERE/'fishing_tools_catalog.json';tmp=target.with_suffix('.json.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,target)
    print(json.dumps(dict(items=len(rows),rods=[int(k)for k,v in rows.items()if v['tool_type']=='rod'],bait=[int(k)for k,v in rows.items()if v['tool_type']=='bait'])))
if __name__=='__main__':main()
