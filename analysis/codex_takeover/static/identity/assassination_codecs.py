"""Resolve exact retained ASN decoder/debug jump tables; no native execution."""
import sys,struct,json,bisect,io,contextlib
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    d=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    functions=list(struct.iter_unpack('<III',n.PE.get_data(d.VirtualAddress,d.Size)));starts=[n.IB+r[0]for r in functions]
    def bounds(a):
        i=bisect.bisect_right(starts,a)-1
        return(starts[i],n.IB+functions[i][1])if i>=0 and a<n.IB+functions[i][1]else(a,a+900)
    def block(a):
        result=[]
        for ins in n.MD.disasm(n.rd(a,150),a):
            result.append(ins)
            if ins.mnemonic in('jmp','ret'):break
        return result
    def calls(a):return[i.operands[0].imm for i in block(a)if i.mnemonic=='call'and i.operands[0].type==2]
    def labels(a):
        if not a:return[]
        lo,hi=bounds(a);result=[]
        for ins in n.MD.disasm(n.rd(lo,min(hi-lo,24000)),lo):
            for op in ins.operands:
                if op.type==3 and op.mem.base and ins.reg_name(op.mem.base)=='rip':
                    text=n.string(ins.address+ins.size+op.mem.disp)
                    if text and text.startswith('['):result.append(text)
        return result
    saved=set();out=io.StringIO();rows=[]
    def record(a):
        lo,hi=bounds(a)
        if lo in saved:return
        saved.add(lo)
        with contextlib.redirect_stdout(out):n.dis(lo,min(hi-lo,24000))
    for index in range(25):
        mid=0x4846+index
        dec=n.IB+struct.unpack('<I',n.rd(0x3c3f1a8+index*4,4))[0]
        dbg=n.IB+struct.unpack('<I',n.rd(0x3c3f8e0+index*4,4))[0]
        dc=calls(dec);gc=calls(dbg);leaf=gc[-1]if gc else None
        rows.append(dict(mid=mid,opcode=hex(mid),decode_case=hex(dec),debug_case=hex(dbg),
            decoder=hex(dc[0])if dc else None,debugger=hex(leaf)if leaf else None,fields=labels(leaf)))
        for a in [dec,dbg,*dc,*gc]:record(a)
    for a in(0x3c3f980,0x24f6c70):record(a)
    (HERE/'assassination_codec_map.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    (HERE/'assassination_codecs_native.txt').write_text(out.getvalue(),encoding='utf-8')
    print(json.dumps(rows,indent=2))

if __name__=='__main__':main()
