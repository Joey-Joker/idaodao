from pathlib import Path
import sys,re,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
raw=m.EXE_PATH.read_bytes();targets={}
for term in (b'SkillClientTable',b'szIcon',b'szName',b'm_szIcon',b'm_szName'):
 for match in re.finditer(re.escape(term)+b'\0',raw):
  off=match.start()
  if off and raw[off-1]!=0:continue
  va=m.IB+m.PE.get_rva_from_offset(off);targets[va]=term.decode()
pattern=re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
for region in m.MAP['regions']:
 code=m.DUMP[region['off']:region['off']+region['size']]
 for match in pattern.finditer(code):
  at=match.start()
  if at+7>len(code):continue
  va=region['va']+at;target=va+7+struct.unpack_from('<i',code,at+3)[0]
  if target in targets and (targets[target]=='SkillClientTable' or 0x4900000<va<0x4c00000):print(hex(va),targets[target],hex(target))
