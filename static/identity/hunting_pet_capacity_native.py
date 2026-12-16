"""Read-only retained identity-pet capacity getter call-site evidence."""
import sys,struct,re,contextlib,io
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    out=io.StringIO();hits=[]
    for r in n.MAP['regions']:
        d=n.DUMP[r['off']:r['off']+r['size']]
        for m in re.finditer(b'\xe8',d):
            if m.start()+5>len(d):continue
            va=r['va']+m.start()
            if va+5+struct.unpack_from('<i',d,m.start()+1)[0]!=0x18e9bb0:continue
            ins=list(n.MD.disasm(n.rd(va+5,40),va+5))
            if not any(op.type==3 and op.mem.disp==0x88 for i in ins for op in i.operands):continue
            hits.append(hex(va))
            with contextlib.redirect_stdout(out):n.dis(va,210)
    with contextlib.redirect_stdout(out):
        n.dis(0x1cb233c,70);n.dis(0x4c33b8f,180);n.dis(0x4c33360,188)
    (HERE/'hunting_pet_capacity_native.txt').write_text(out.getvalue(),encoding='utf8');print(hits)
if __name__=='__main__':main()
