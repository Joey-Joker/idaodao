import sys,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
at=0x336f0c4;a=at-0x700;raw=m.rd(a,0x700);idx=raw.rfind(b'\xcc\xcc\xcc\xcc');start=a+idx+4
while m.rd(start,1)==b'\xcc':start+=1
print(hex(start))
with (Path(__file__).parent/'upgrade_caller.txt').open('w',encoding='utf8') as f,contextlib.redirect_stdout(f):m.dis(start,at-start+100)
