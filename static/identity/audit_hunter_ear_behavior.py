"""Read-only retained PE/RTTI and exact buff source audit. No process access."""
from pathlib import Path
import sys,struct,re,json,bisect,io,contextlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT/'static'))
import current_listen_static as n
from capstone.x86 import X86_OP_IMM

def main():
    data=n.EXE_PATH.read_bytes();result={};name=b'.?AVCBuffAsnDetectBehavior@@';at=data.find(name)
    if at>=0:
        td=n.PE.get_rva_from_offset(at-16);cols=[];tables=[]
        for m in re.finditer(re.escape(struct.pack('<I',td)),data):
            off=m.start()-12
            if off<0:continue
            fields=struct.unpack_from('<6I',data,off);rva=n.PE.get_rva_from_offset(off)
            if fields[0]==1 and fields[3]==td and fields[5]==rva:
                col=n.IB+rva;cols.append(hex(col))
                for v in re.finditer(re.escape(struct.pack('<Q',col)),data):tables.append(n.IB+n.PE.get_rva_from_offset(v.start())+8)
        result['rtti']=dict(name=name.decode(),type_descriptor=hex(n.IB+td),locators=cols,vtables=[dict(va=hex(t),functions=[hex(x)for x in struct.unpack('<12Q',n.rd(t,96))])for t in tables])
    n.PE.parse_data_directories(directories=[3])
    funcs=[(n.IB+e.struct.BeginAddress,n.IB+e.struct.EndAddress)for e in n.PE.DIRECTORY_ENTRY_EXCEPTION];starts=[x[0]for x in funcs];ranges=set()
    for r in n.MAP['regions']:
        block=n.DUMP[r['off']:r['off']+r['size']]
        for m in re.finditer(re.escape(struct.pack('<I',1113)),block):
            va=r['va']+m.start();i=bisect.bisect_right(starts,va)-1
            if i>=0 and funcs[i][0]<=va<funcs[i][1]and funcs[i][1]-funcs[i][0]<=0x20000:ranges.add(funcs[i])
    hits=[];text=io.StringIO()
    for start,end in sorted(ranges):
        instructions=list(n.MD.disasm(n.rd(start,end-start),start))
        found=[x for x in instructions if any(o.type==X86_OP_IMM and o.imm==1113 for o in x.operands)]
        if found:
            hits.extend(dict(function=hex(start),va=hex(x.address),instruction=x.mnemonic+' '+x.op_str)for x in found)
            with contextlib.redirect_stdout(text):n.dis(start,min(end-start,0x1800))
    result['immediate1113_native']=hits
    (HERE/'hunter_ear_behavior_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    (HERE/'hunter_ear_behavior_native.txt').write_text(text.getvalue(),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
