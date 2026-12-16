from pathlib import Path
import mmap,re,sys
sys.path.insert(0,'analysis/codex_takeover/static');import current_listen_static as m
raw=m.EXE_PATH.read_bytes()
for h in re.finditer(rb'[ -~]{4,}',raw):
 if b'encore' in h[0].lower():print(hex(m.IB+m.PE.get_rva_from_offset(h.start())),h[0].decode())
out=Path('analysis/codex_takeover/static/encore');out.mkdir(exist_ok=True)
with Path('analysis/server_build/out/tablebin_decomp.bin').open('rb') as f:
 with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as d:
  for h in re.finditer(rb'<NewObj ObjName="[^"]*(?:Encore|encore)[^"]*"',d):
   start=h.start();end=d.find(b'</NewObj>',start);name=h[0].split(b'"')[1].decode();print(name,start,end)
   (out/(name+'.xml')).write_bytes(d[start:end+9])
