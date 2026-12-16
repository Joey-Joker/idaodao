from pathlib import Path
import mmap,re,sys
sys.path.insert(0,'analysis/codex_takeover/static');import current_listen_static as m
raw=m.EXE_PATH.read_bytes()
for term in (b'115B',b'Wish',b'Return',b'Resale',b'ReSale',b'Treasure',b'ReturnActivity',b'ResaleActivity'):
 hits=[(hex(m.IB+m.PE.get_rva_from_offset(h.start())),h[0].decode('ascii','replace')) for h in re.finditer(rb'[ -~]{4,}',raw) if term.lower() in h[0].lower() and len(h[0])<180]
 print(term,hits[:100])
p=Path('analysis/server_build/out/tablebin_decomp.bin')
with p.open('rb') as f:
 with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as d:
  for term in ('返场活动','返场','探宝','许愿'):
   needle=term.encode();start=0;print('TERM',term)
   for i in range(12):
    at=d.find(needle,start)
    if at<0:break
    print(at,d[max(at-180,0):at+180].decode('utf8','replace'));start=at+len(needle)
