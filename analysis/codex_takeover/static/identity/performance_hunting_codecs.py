"""Resolve saved native jump-table cases and bounded nested field labels."""
from pathlib import Path
import sys,io,contextlib,struct,json,bisect
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def block(start,size=140):
    output=[]
    for ins in n.MD.disasm(n.rd(start,size),start):
        output.append(ins)
        if ins.mnemonic in ('ret','jmp'):break
    return output

def main():
    directory=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    funcs=list(struct.iter_unpack('<III',n.PE.get_data(directory.VirtualAddress,directory.Size)))
    starts=[n.IB+x[0] for x in funcs]
    def bounds(at):
        i=bisect.bisect_right(starts,at)-1
        return (starts[i],n.IB+funcs[i][1]) if i>=0 and at<n.IB+funcs[i][1] else (at,at+900)
    tables=[('music',0x4fa7,15,0x3bfda0c,0x3bfdf40),('hunting',0x48e5,7,0x399d854,0x399dae0)]
    output=io.StringIO();rows=[];seen=set()
    def record(at,cap=12000):
        start,end=bounds(at)
        if start in seen:return
        seen.add(start)
        with contextlib.redirect_stdout(output):n.dis(start,min(end-start,cap))
    def fields(at):
        start,end=bounds(at);out=[]
        for ins in n.MD.disasm(n.rd(start,min(end-start,12000)),start):
            for op in ins.operands:
                if op.type==3 and op.mem.base and ins.reg_name(op.mem.base)=='rip':
                    target=ins.address+ins.size+op.mem.disp;text=n.string(target)
                    if text and text.startswith('['):out.append(text)
        return out
    for family,first,count,decode_table,debug_table in tables:
        for index in range(count):
            dc=n.IB+struct.unpack('<I',n.rd(decode_table+index*4,4))[0]
            gc=n.IB+struct.unpack('<I',n.rd(debug_table+index*4,4))[0]
            calls=lambda at:[i.operands[0].imm for i in block(at) if i.mnemonic=='call' and i.operands[0].type==2]
            dec=calls(dc);dbg=calls(gc);leaf=dbg[-1] if dbg else None
            row={'family':family,'opcode':hex(first+index),'decode_case':hex(dc),'decode_calls':[hex(x) for x in dec],'debug_case':hex(gc),'debug_calls':[hex(x) for x in dbg],'fields':fields(leaf) if leaf else []}
            rows.append(row)
            for at in [dc,gc]+dec+dbg:record(at)
    for row in json.loads((HERE/'performance_hunting_senders.json').read_text()):
        if 'handler' in row:record(int(row['handler'],16))
    (HERE/'performance_hunting_codec_map.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
    (HERE/'performance_hunting_codecs_native.txt').write_text(output.getvalue(),encoding='utf8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
