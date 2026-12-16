from pathlib import Path
import mmap
p=Path('analysis/server_build/out/tablebin_decomp.bin')
with p.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as d:
 for key in ('STR_CHESS_SCHEME_DELETE_LAST_TIP','STR_CHESS_SCHEME_DELETE_CONFIRM'):
  at=d.find(key.encode())
  print(key,at,d[max(0,at-80):at+300].decode('utf8','replace'))
