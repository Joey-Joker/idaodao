from pathlib import Path
import sys,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s
raw=s.EXE_PATH.read_bytes();targets=[]
for name in ('m_spEquipSetTable','EquipSetTable','E_EQUIP_ATTR_COND_NONE','E_EQUIP_ATTR_COND_MAP_TAG'):
 pos=0
 while (p:=raw.find(name.encode()+b'\0',pos))>=0:
  pos=p+len(name);targets.append((s.IB+s.PE.get_rva_from_offset(p),name))
for region in s.MAP['regions']:
 data=s.DUMP[region['off']:region['off']+region['size']]
 for sig in (b'\x48\x8d\x15',b'\x4c\x8d\x05'):
  pos=0
  while (p:=data.find(sig,pos))>=0:
   pos=p+3
   if p+7>len(data):continue
   va=region['va']+p;t=va+7+struct.unpack_from('<i',data,p+3)[0]
   for addr,name in targets:
    if t==addr:print(name,hex(va));s.dis(va-36,100)
