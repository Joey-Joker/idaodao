"""Parse the original stEquipAdditionalProperty reflection registration."""
from pathlib import Path
import re,json
P=Path(__file__).resolve().parent
lines=(P/'additional_reflection.txt').read_text(encoding='utf-8').splitlines()
starts=[]
for i,line in enumerate(lines):
 m=re.search(r'^([0-9a-f]+).*lea\s+rdx,.*\] ([A-Za-z][A-Za-z0-9_]+)$',line)
 if m:starts.append((i,m[1],m[2]))
result=[]
for n,(i,va,name) in enumerate(starts):
 end=starts[n+1][0] if n+1<len(starts) else min(len(lines),i+30)
 block=lines[i:end];offset=None;kind=None
 for line in block:
  if m:=re.search(r'mov\s+edx, (0x[0-9a-f]+|\d+)\s*$',line):offset=int(m[1],0)
  if re.search(r'xor\s+edx, edx',line):offset=0
  if 'call     0x70bf50' in line:kind='i32'
  if 'call     0x70bb60' in line:kind='f32'
 if offset is not None and kind and offset<=0x174 and not name.endswith('Array'):
  result.append(dict(name=name,offset=offset,type=kind,registration='0x'+va))
(P/'field_metadata.json').write_text(json.dumps(dict(stride=0x210,source='native reflection23FD2D0..23FECF0',fields=result),ensure_ascii=False,indent=2),encoding='utf-8')
print('fields',len(result))
print([(hex(r['offset']),r['name'],r['type']) for r in result])
