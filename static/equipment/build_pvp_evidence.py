from pathlib import Path
import sys,io,contextlib,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s
ranges=[(0x1d32810,0x2b0),(0x1d5b3d3,0x40),(0x1e2a1e5,0x80),(0x2574e80,0x90),(0x2a71e40,0x140),(0x3c320a3,0x30),(0x3c3313f,0x20),(0x3c32637,0x22),(0x38e8360,0x30),(0x38f4dd0,0x80),(0x3ad1b10,0x80),(0x4b5be59,0x50)]
out=io.StringIO()
with contextlib.redirect_stdout(out):
 print('Saved static executable evidence; no execution or live attach.')
 print('Dump SHA256',hashlib.sha256(s.DUMP).hexdigest())
 print('PE SHA256',hashlib.sha256(s.EXE_PATH.read_bytes()).hexdigest())
 for va,size in ranges:s.dis(va,size)
(Path(__file__).parent/'PVP_EQUIPMENT_NATIVE_1101.txt').write_text(out.getvalue(),encoding='utf-8')
