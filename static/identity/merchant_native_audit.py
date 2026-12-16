"""Original retained ShangGu protocol/source discovery; no target execution."""
from pathlib import Path
import sys,struct,json,bisect,io,contextlib,re,xml.etree.ElementTree as E,hashlib
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    d=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3];fs=list(struct.iter_unpack('<III',n.PE.get_data(d.VirtualAddress,d.Size)));starts=[n.IB+r[0]for r in fs]
    def bounds(a):
        i=bisect.bisect_right(starts,a)-1
        return(starts[i],n.IB+fs[i][1])if i>=0 and a<n.IB+fs[i][1]else(a,a+1000)
    def calls(a):
        out=[]
        for i in n.MD.disasm(n.rd(a,220),a):
            if i.mnemonic=='call'and i.operands[0].type==2:out.append(i.operands[0].imm)
            if i.mnemonic in('ret','jmp'):break
        return out
    def labels(a):
        lo,hi=bounds(a);out=[]
        for i in n.MD.disasm(n.rd(lo,min(hi-lo,32000)),lo):
            for op in i.operands:
                if op.type==3 and op.mem.base and i.reg_name(op.mem.base)=='rip':
                    s=n.string(i.address+i.size+op.mem.disp)
                    if s and s.startswith('['):out.append(s)
        return out
    rows=[];capture=io.StringIO();saved=set()
    def save(a):
        lo,hi=bounds(a)
        if lo in saved:return
        saved.add(lo)
        with contextlib.redirect_stdout(capture):n.dis(lo,min(hi-lo,32000))
    for idx in range(10):
        mid=0x80eb+idx;dec=n.IB+struct.unpack('<I',n.rd(0x3cc8be4+idx*4,4))[0];dbg=n.IB+struct.unpack('<I',n.rd(0x3cc8f70+idx*4,4))[0]
        dc=calls(dec);gc=calls(dbg)
        rows.append(dict(mid=mid,opcode=hex(mid),decode_case=hex(dec),debug_case=hex(dbg),decoders=list(map(hex,dc)),
            debuggers=list(map(hex,gc)),fields=labels(gc[-1])if gc else[]))
        for a in(dec,dbg,*dc,*gc):save(a)
    save(0x3cc8fd0)
    (HERE/'merchant_codec_map.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
    (HERE/'merchant_codec_native.txt').write_text(capture.getvalue(),encoding='utf8')
    basic=[]
    for path in(HERE/'assassination_resources').glob('Data.Table.ShangGu.*.xml'):
        raw=path.read_bytes();root=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw))
        basic.append(dict(file=str(path.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest(),rows=[dict(e.attrib)for e in root.iter('m_items')if e.get('id')]))
    (HERE/'merchant_basic_sources.json').write_text(json.dumps(basic,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(rows,indent=2));print('basic duplicates equal',basic[0]['rows']==basic[1]['rows'])
if __name__=='__main__':main()
