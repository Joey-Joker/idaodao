"""Narrow original world field/Trap reflection xrefs, retained bytes only."""
import sys,re,struct,io,contextlib
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    data=n.EXE_PATH.read_bytes();targets={}
    for name in(b'm_spAnimalTrapTable',b'm_spAnimalTable',b'dwAnimalTrapID',b'ActorCanPutAnimalTrap',b'mAnimalTrapProperty',b'stAnimalTrapProperty'):
        off=data.find(name+b'\0')
        if off>=0:targets[n.IB+n.PE.get_rva_from_offset(off)]=name.decode()
    pattern=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    out=io.StringIO()
    for r in n.MAP['regions']:
        b=n.DUMP[r['off']:r['off']+r['size']]
        for m in pattern.finditer(b):
            at=r['va']+m.start();target=at+7+struct.unpack_from('<i',b,m.start()+3)[0]
            if target not in targets:continue
            print(targets[target],hex(at))
            with contextlib.redirect_stdout(out):n.dis(at,220)
    (HERE/'hunting_reflection_native.txt').write_text(out.getvalue(),encoding='utf8')
    names=[];last=None
    for i in n.MD.disasm(n.rd(0x48ddd60,0x1000),0x48ddd60):
        if i.mnemonic=='add'and len(i.operands)==2 and i.operands[0].type==1 and i.reg_name(i.operands[0].reg)=='rcx'and i.operands[1].type==2:last=i.operands[1].imm
        for op in i.operands:
            if op.type==3 and op.mem.base and i.reg_name(op.mem.base)=='rip':
                text=n.string(i.address+i.size+op.mem.disp)
                if text and any(s in text for s in('nEffect','nCapture','nDodge','nTrap','szGeneral','dwAnimal')):names.append((hex(i.address),text,hex(last or 0)))
    print(names)
if __name__=='__main__':main()
