"""Bounded read-only resource and native string evidence collection."""
from pathlib import Path
import json
import mmap
import re
import sys
import xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m

HERE=Path(__file__).resolve().parent
static=HERE.parent
text=(static/'attr_definition_original.xml').read_text(encoding='utf-8')
root=ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',text))
selected=[n.attrib for n in root.iter() if any(t in str(n.attrib).lower()
          for t in ('speed_back','acceleration'))]
print('DEFINITION',json.dumps(selected,ensure_ascii=False))
hits=[]
with (m.ROOT/'analysis/server_build/out/tablebin_decomp.bin').open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    for term in (b'attr_speed_back=',b'attr_speed_up_acceleration=',b'attr_speed_down_acceleration=',b'BackWalkSpeed=',b'wBack_walk_speed',b'BackSpeed='):
        pos=0
        for _ in range(8):
            hit=mm.find(term,pos)
            if hit<0:break
            pos=hit+len(term)
            hits.append(dict(term=term.decode(),offset=hit,context=mm[max(0,hit-80):hit+200].decode('utf-8',errors='replace')))
print('RESOURCE_HITS',json.dumps(hits,ensure_ascii=False))
raw=m.EXE_PATH.read_bytes()
names=[]
for match in re.finditer(rb'[A-Z_]{4,}MSGID_[A-Z_]*(?:QUIT|LOGOUT|EXIT)[A-Z_]*\x00',raw):
    names.append(dict(va=hex(m.IB+m.PE.get_rva_from_offset(match.start())),name=match.group()[:-1].decode()))
print('EXIT_NAMES',json.dumps(names))
(HERE/'speed_defaults_exit_evidence.json').write_text(json.dumps(dict(definitions=selected,resource_hits=hits,exit_names=names),ensure_ascii=False,indent=2),encoding='utf-8')
