from pathlib import Path
import re,sys,json,mmap
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import current_listen_static as m
HERE=Path(__file__).resolve().parent
rows=[];raw=m.EXE_PATH.read_bytes()
for h in re.finditer(rb'[A-Za-z_][A-Za-z0-9_.]{4,90}\x00',raw):
 s=h[0][:-1].decode()
 if any(k in s.lower() for k in ('giftdrop','dropctrl','rewardres','rewarditem','usereward','itemreward')):
  try:va=m.IB+m.PE.get_rva_from_offset(h.start())
  except:continue
  rows.append(dict(name=s,va=hex(va)))
(HERE/'reward_names.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
print(json.dumps(rows,indent=2))
