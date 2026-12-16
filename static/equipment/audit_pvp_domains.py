"""Pure offline classification of current EquipmentTable eEquipType."""
from pathlib import Path
import collections
import contextlib
import hashlib
import io
import json
import re
import struct
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native

catalog=json.loads((HERE/'catalog.json').read_text(encoding='utf-8'))
values=collections.Counter()
samples={}
selected={}
for key,row in catalog['items'].items():
    raw=bytes.fromhex(row['raw_hex'])
    value=struct.unpack_from('<I',raw,0x548)[0]
    values[value]+=1
    sample={'id':int(key),'name':row['name'],'eEquipType':value,'positions':row['positions']}
    if len(samples.setdefault(value,[]))<8:samples[value].append(sample)
    if int(key) in [6003084,6005040,6006040,6004040,6008102]:selected[key]=sample

exe=native.EXE_PATH.read_bytes() if isinstance(native.EXE_PATH,Path) else Path(native.EXE_PATH).read_bytes()
names=[]
targets={}
for m in re.finditer(rb'[A-Za-z_][A-Za-z_0-9]{5,100}\x00',exe):
    name=m.group()[:-1].decode('ascii')
    up=name.upper()
    if ('EQUIP' in up and any(word in up for word in ['PVP','PVE','MODE','SWITCH','TWO_','TYPE'])):
        names.append({'name':name,'file_offset':hex(m.start())})
        if name in ['EQUIP_TYPE_NONE','EQUIP_TYPE_PVE','EQUIP_TYPE_PVP','AS_TWO_EQUIP_HELP_QUESTID','AS_TWO_EQUIP_NOTICE2','AS_TWO_EQUIP_NOTICE3']:
            targets[native.IB+native.PE.get_rva_from_offset(m.start())]=name

enum_refs=[]
for region in native.MAP['regions']:
    data=native.DUMP[region['off']:region['off']+region['size']]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',data):
        p=m.start()
        target=region['va']+p+7+struct.unpack_from('<i',data,p+3)[0]
        if target in targets:
            address=region['va']+p
            capture=io.StringIO()
            with contextlib.redirect_stdout(capture):native.dis(address,0x36 if targets[target].startswith('EQUIP_TYPE_') else 0x100)
            enum_refs.append({'address':hex(address),'name':targets[target],'disassembly':capture.getvalue()})

blocks={}
for label,va,size in [('field_registration',0x4b57de8,0x48),('client_requested_container',0x1df63e3,0x26),('client_container_choice',0x1df64d1,0xb6),('shared_slot_override',0x1df66fb,0x7),('shared_equip_state_gate',0x1df5a48,0x90),('pvp_help_continues_sender',0x19247a0,0x7e)]:
    o=io.StringIO()
    with contextlib.redirect_stdout(o):native.dis(va,size)
    blocks[label]={'address':hex(va),'disassembly':o.getvalue()}
out={'source':'catalog.json full raw rows','source_sha256':hashlib.sha256((HERE/'catalog.json').read_bytes()).hexdigest(),
     'field':{'name':'eEquipType','offset':0x548,'size':4,'registration':'0x4b57e12'},
     'distribution':dict(values),'samples':samples,'selected':selected,'native_names':names,'enum_refs':enum_refs,'native':blocks}
(HERE/'pvp_domain_evidence.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'distribution':dict(values),'selected':selected,'enum_refs':[{'address':v['address'],'name':v['name']} for v in enum_refs]},ensure_ascii=False,indent=2))
