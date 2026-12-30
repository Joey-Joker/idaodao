"""Bounded retained native hunting-mode registration evidence, no target I/O."""
from pathlib import Path
import sys,re,struct,json,io,contextlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    data=n.EXE_PATH.read_bytes(); rows=[]; output=io.StringIO()
    for name in ('EnterHuntingMode','ExitHuntingMode','ReloadHuntingControlModeParams'):
        off=data.find(name.encode()+b'\0')
        if off<0:continue
        va=n.IB+n.PE.get_rva_from_offset(off)
        refs=[]
        for m in re.finditer(re.escape(struct.pack('<Q',va)),data):
            if len(refs)>=20:break
            pointer=struct.unpack_from('<Q',data,m.start()+8)[0]
            refs.append({'at':hex(n.IB+n.PE.get_rva_from_offset(m.start())), 'next':hex(pointer)})
            if n.IB<pointer<n.IB+n.PE.OPTIONAL_HEADER.SizeOfImage:
                with contextlib.redirect_stdout(output):
                    print(name,hex(pointer));n.dis(pointer,560)
        rows.append({'name':name,'string':hex(va),'refs':refs})
    targets={0x22dae90,0x22db2d0,0x221bb20,0x221bb70}
    refs=[]
    for region in n.MAP['regions']:
        chunk=n.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(b'\xe8',chunk):
            if m.start()+5>len(chunk):continue
            at=region['va']+m.start();dest=at+5+struct.unpack_from('<i',chunk,m.start()+1)[0]
            if dest in targets:refs.append({'at':hex(at),'target':hex(dest)})
    for va,size in ((0x22dae90,1050),(0x22db2d0,400)):
        with contextlib.redirect_stdout(output):n.dis(va,size)
    rows.append({'direct_calls':refs})
    (HERE/'hunting_mode_refs.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
    (HERE/'hunting_mode_native.txt').write_text(output.getvalue(),encoding='utf8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
