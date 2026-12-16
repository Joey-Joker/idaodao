"""Bounded retained-code inspection, no target process access."""
import sys,json,struct,bisect
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as n

def main():
    out={}
    directory=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    funcs=list(struct.iter_unpack('<III',n.PE.get_data(directory.VirtualAddress,directory.Size)))
    starts=[n.IB+x[0] for x in funcs]
    for a in (0x399b8a0,0x399bb90,0x399cdb0,0x399cb40):
        ix=bisect.bisect_right(starts,a)-1
        lo,hi=starts[ix],n.IB+funcs[ix][1]
        print('bounds',hex(a),hex(lo),hex(hi))
    for a in (0x399b8a0,0x399baa0,0x399cdb0,0x399cb40):
        fs=[]
        for i in n.MD.disasm(n.rd(a,0x230 if a!=0x399cdb0 else 0x268),a):
            for op in i.operands:
                if op.type==3 and op.mem.base and i.reg_name(op.mem.base)=='rip':
                    text=n.string(i.address+i.size+op.mem.disp)
                    if text and text.startswith('['):fs.append(text)
        print('labels',hex(a),fs)
    for a,s in [(0x399bb90,160),(0x399c420,270),(0x399c530,144),(0x399c5c0,272),(0x399c6d0,528),(0x399c8e0,600),(0x399cb40,500),(0x399b570,630)]:
        fields=[]
        for i in n.MD.disasm(n.rd(a,s),a):
            for op in i.operands:
                if op.type==3 and op.mem.base and i.reg_name(op.mem.base)=='rip':
                    text=n.string(i.address+i.size+op.mem.disp)
                    if text and text.startswith('['):fields.append(text)
        print(hex(a),fields)
    for at,size in [(0x399ae00,0x19a),(0x399b250,0x316),(0x399b8a0,0x1ef),
                    (0x399bb90,0x200),(0x399cdb0,0x28a),
                    (0x22db6a0,0x4e9),(0x22ddb54,0x484),(0x22dc810,0x1ee)]:
        lines=[]
        for i in n.MD.disasm(n.rd(at,size),at):
            if i.mnemonic=='call' or (i.mnemonic in ('lea','mov','movss','movsd','movups') and any(x in i.op_str for x in ('[rsp','[r11','[r10','[rdx','[rbx'))):
                line=f'{i.address:x} {i.mnemonic} {i.op_str}'
                for op in i.operands:
                    if op.type==3 and op.mem.base and i.reg_name(op.mem.base)=='rip':
                        address=i.address+i.size+op.mem.disp
                        s=n.string(address)
                        if s:line+=' '+s
                lines.append(line)
        out[hex(at)]=lines
    for table,name in [(0x399d018,'notification_debug'),(0x399d07c,'unknown')]:
        out[name]=[hex(n.IB+v) for v in struct.unpack('<7I',n.rd(table,28))]
    p=Path(__file__).with_name('hunting_native_fields.json');p.write_text(json.dumps(out,indent=2),encoding='utf8')
if __name__=='__main__':main()
