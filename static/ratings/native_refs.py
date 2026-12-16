"""Bounded RIP references into retained native code; no target execution."""
import sys,re,struct,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as n
HERE=Path(__file__).resolve().parent
terms=[b'prime_attr_gongli',b'stUnitAttrZhanliTransTable',b'UnitAttrZhanliTransTable',b'UNIT_PRIME_ATTR_LEVEL_RES_TABLE',b'm_fGongliTransRatio',b'm_fLiDaoTransRatio',b'GongliScoreSumMax',b'Data.Table.UnitAttrZhanliTrans',b'm_pstUnitAttrZhanliTransTable',b'UnitAttrZhanliTrans.xml']
terms += [b'm_spUnitPrimeAttrLevelTable',b'Data.Table.UnitPrimeAttrLevelResTable']
targets={};raw=n.EXE_PATH.read_bytes()
for term in terms:
    off=0
    while (off:=raw.find(term+b'\0',off))>=0:
        try:targets[n.IB+n.PE.get_rva_from_offset(off)]=term.decode()
        except Exception:pass
        off+=1
refs=[]
for region in n.MAP['regions']:
    code=n.DUMP[region['off']:region['off']+region['size']]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
        i=m.start()
        if i+7>len(code):continue
        va=region['va']+i;target=va+7+struct.unpack_from('<i',code,i+3)[0]
        if target in targets:refs.append((va,targets[target]))
with (HERE/'native_refs.txt').open('w',encoding='utf-8') as f,contextlib.redirect_stdout(f):
    print('TARGETS',targets);print('REFS',refs)
    for va,term in refs:
        print('\nTERM',term);n.dis(va,110)
print(refs)
