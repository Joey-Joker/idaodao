"""Bounded original city handlers/senders and nested data labels."""
from pathlib import Path
import sys,struct,re,bisect,json,io,contextlib
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    d=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3];functions=list(struct.iter_unpack('<III',n.PE.get_data(d.VirtualAddress,d.Size)));starts=[n.IB+r[0]for r in functions]
    def bounds(a):
        i=bisect.bisect_right(starts,a)-1
        return(starts[i],n.IB+functions[i][1])if i>=0 and a<n.IB+functions[i][1]else(a,a+700)
    mids=(0x8ad5,0x8ad6,0x8ad9,0x8ada,0x8ae7,0x8af2,0x8af8,0x8af9,*range(0x8b39,0x8b45));out=[];saved=set();capture=io.StringIO()
    def save(a,size=None):
        lo,hi=bounds(a)
        if lo in saved:return
        saved.add(lo)
        with contextlib.redirect_stdout(capture):n.dis(lo,min(size or hi-lo,32000))
    for mid in mids:
        pattern=re.compile(re.escape(struct.pack('<I',mid)))
        for region in n.MAP['regions']:
            raw=n.DUMP[region['off']:region['off']+region['size']]
            for hit in pattern.finditer(raw):
                at=region['va']+hit.start();lo,hi=bounds(at)
                ins=list(n.MD.disasm(n.rd(lo,min(hi-lo,32000)),lo));matches=[i for i in ins if any(op.type==2 and op.imm==mid for op in i.operands)]
                if not matches:continue
                if any(r['mid']==mid and r['function']==hex(lo)for r in out):continue
                out.append(dict(mid=mid,opcode=hex(mid),function=hex(lo),at=[hex(i.address)for i in matches]));save(lo)
    for va,size in((0x3b3c0d0,0x250),(0x3b3c320,0x270),(0x3b3b5a0,0x470),(0x3b396c0,0x680),
        (0x3b3be00,0x1b0),(0x3b3ba40,0x90),(0x3b3ad40,0x110)):
        save(va,size)
    (HERE/'city_handlers.json').write_text(json.dumps(out,indent=2),encoding='utf8')
    (HERE/'city_handlers_native.txt').write_text(capture.getvalue(),encoding='utf8')
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
