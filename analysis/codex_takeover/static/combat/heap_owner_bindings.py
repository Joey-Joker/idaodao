"""Finite original pointer-table/RTTI checks for known heap-owner callers."""
from pathlib import Path
import json,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
TARGETS=[0x1a7de30,0x1a7e430,0x3238310,0x3238680,0x3352d20,0x3239450,0x3717d40]
raw=n.EXE_PATH.read_bytes();rows=[]
for target in TARGETS:
    off=0;refs=[]
    while (off:=raw.find(struct.pack('<Q',target),off))>=0:
        try:va=n.IB+n.PE.get_rva_from_offset(off)
        except Exception:off+=1;continue
        nearby=[]
        for delta in (-16,-8,8,16):
            if off+delta<0 or off+delta+8>len(raw):continue
            p=struct.unpack_from('<Q',raw,off+delta)[0];s=n.string(p)
            if s:nearby.append({'relative':delta,'pointer':hex(p),'string':s})
        rtti=[]
        for delta in range(8,0x300,8):
            if off-delta<0:break
            col=struct.unpack_from('<Q',raw,off-delta)[0]
            try:
                h=n.rd(col,24)
                if len(h)!=24:continue
                sig,offset,cd,td,cds,selfrva=struct.unpack('<6I',h)
                if sig!=1 or selfrva+n.IB!=col:continue
                name=n.string(n.IB+td+16)
                if name and name.startswith('.?A'):rtti.append({'vtable':hex(va-delta+8),'slot_offset':delta-8,'name':name,'locator':hex(col)})
            except Exception:pass
        refs.append({'table_entry':hex(va),'nearby_names':nearby,'bounded_rtti':rtti});off+=1
    rows.append({'function':hex(target),'literal_pointer_refs':refs})
(HERE/'heap_owner_bindings.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
print(json.dumps(rows,indent=2))
