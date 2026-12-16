"""Saved-original city opcode/schema/resource audit; never target execution."""
from pathlib import Path
import sys,json,struct,bisect,re,io,contextlib,hashlib,xml.etree.ElementTree as E
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    funcs=list(struct.iter_unpack('<III',n.PE.get_data(n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3].VirtualAddress,n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3].Size)))
    starts=[n.IB+r[0]for r in funcs]
    def bounds(a):
        i=bisect.bisect_right(starts,a)-1
        return (starts[i],n.IB+funcs[i][1])if i>=0 and a<n.IB+funcs[i][1]else(a,a+1024)
    def block(a):
        out=[]
        for ins in n.MD.disasm(n.rd(a,250),a):
            out.append(ins)
            if ins.mnemonic in('ret','jmp'):break
        return out
    def calls(a):return [i.operands[0].imm for i in block(a)if i.mnemonic=='call'and i.operands[0].type==2]
    def labels(a):
        lo,hi=bounds(a);out=[]
        for ins in n.MD.disasm(n.rd(lo,min(hi-lo,32000)),lo):
            for op in ins.operands:
                if op.type==3 and op.mem.base and ins.reg_name(op.mem.base)=='rip':
                    value=n.string(ins.address+ins.size+op.mem.disp)
                    if value and value.startswith('['):out.append(value)
        return out
    result=[];capture=io.StringIO();saved=set()
    def save(a):
        lo,hi=bounds(a)
        if lo in saved:return
        saved.add(lo)
        with contextlib.redirect_stdout(capture):n.dis(lo,min(hi-lo,32000))
    for mid in list(range(0x8ad5,0x8afa))+list(range(0x8b39,0x8b4f)):
        idx=mid-0x8ad5;di=n.rd(0x3cdbdd4+idx,1)[0];gi=n.rd(0x3cdd1f8+idx,1)[0]
        dec=n.IB+struct.unpack('<I',n.rd(0x3cdbcf8+di*4,4))[0]
        dbg=n.IB+struct.unpack('<I',n.rd(0x3cdd108+gi*4,4))[0]
        dc=calls(dec);gc=calls(dbg);leaf=gc[-1]if gc else None
        result.append(dict(opcode=hex(mid),mid=mid,decode_case=hex(dec),debug_case=hex(dbg),
            decoders=list(map(hex,dc)),debuggers=list(map(hex,gc)),fields=labels(leaf)if leaf else[]))
        for a in(dec,dbg,*dc,*gc):save(a)
    for a in(0x3cdd2b0,):save(a)
    (HERE/'city_codec_map.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    (HERE/'city_codec_native.txt').write_text(capture.getvalue(),encoding='utf8')
    doc=json.loads((HERE/'assassination_discovery.json').read_text('utf8'));tables=[]
    for r in doc['resources']:
        if '.ShiJing.'not in r['name']:continue
        raw=(HERE/'assassination_resources'/r['file']).read_bytes()
        row=dict(name=r['name'],file=r['file'],sha256=hashlib.sha256(raw).hexdigest())
        try:
            tree=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw))
            row['rows']=[dict(attributes=dict(e.attrib),arrays={ch.tag:[x.attrib for x in ch]for ch in e})
                for e in tree.iter()if e.tag in('m_Items','m_items')and e.attrib and 'IsStaticArray'not in e.attrib]
        except E.ParseError as error:row['parse_error']=str(error)
        tables.append(row)
    (HERE/'city_sources.json').write_text(json.dumps(dict(schema='original-shijing-saved-table-sources-v1',tables=tables),ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps([r for r in result if r['mid']in(0x8ad5,0x8ad6,0x8ad9,0x8ada,0x8af8,0x8af9,0x8b39,0x8b3a,0x8b3b,0x8b3c,0x8b3d,0x8b3e,0x8b3f,0x8b40)],indent=2))
    for row in tables:
        if row['name'].rsplit('.',1)[-1]in('ShiJingBasicTable','ShiJingJubenCosplayTable','ShiJingJubenAttrTable','ShiJingNpcWorkEventTable','ShiJingNpcWorkHandsOffTable'):
            print(row['name'],row.get('rows',[])[:3])
if __name__=='__main__':main()
