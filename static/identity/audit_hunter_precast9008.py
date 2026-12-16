"""Offline exact native/literal audit; no target process, hook or file mutation."""
from pathlib import Path
import sys,struct,re,bisect,io,contextlib,json
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
from capstone.x86 import X86_OP_IMM

def main():
    q=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3];funcs=[(n.IB+a,n.IB+b)for a,b,_ in struct.iter_unpack('<III',n.PE.get_data(q.VirtualAddress,q.Size))];starts=[a for a,b in funcs]
    literals={9008,910033};wanted={0x54c3aa8:'ErrorMsg',0x540f1b0:'ErrorMsg is :',0x540f1c0:'ErrorMsg is :'}
    hits=[];ranges={};lea=re.compile(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']]
        refs=[]
        for value in literals:
            refs.extend((m.start(),dict(literal=value))for m in re.finditer(re.escape(struct.pack('<I',value)),data))
        for m in lea.finditer(data):
            at=region['va']+m.start();target=at+7+struct.unpack_from('<i',data,m.start()+3)[0]
            if target in wanted:refs.append((m.start(),dict(string=wanted[target],target=hex(target))))
        for offset,meta in refs:
            at=region['va']+offset;idx=bisect.bisect_right(starts,at)-1
            if idx<0 or not funcs[idx][0]<=at<funcs[idx][1]:continue
            start,end=funcs[idx]
            if end-start>0x20000:continue
            instructions=ranges.setdefault((start,end),list(n.MD.disasm(n.rd(start,end-start),start)))
            containing=next((x for x in instructions if x.address<=at<x.address+x.size),None)
            if containing is None:continue
            if'literal'in meta and not any(o.type==X86_OP_IMM and o.imm==meta['literal']for o in containing.operands):continue
            hits.append(dict(at=hex(at),function=hex(start),end=hex(end),instruction=containing.mnemonic+' '+containing.op_str,**meta))
    text=io.StringIO()
    with contextlib.redirect_stdout(text):
        for h in hits:
            print(h);start,end=int(h['function'],16),int(h['end'],16);n.dis(start,min(end-start,0x2400))
    (HERE/'hunter_precast9008_native.txt').write_text(text.getvalue(),encoding='utf8')
    (HERE/'hunter_precast9008_native.json').write_text(json.dumps(hits,indent=2),encoding='utf8');print(json.dumps(hits,indent=2))
if __name__=='__main__':main()
