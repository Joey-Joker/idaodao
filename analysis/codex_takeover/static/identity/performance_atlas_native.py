"""Original ATLAS45C5..9 codecs, handlers and native UI event xrefs."""
from pathlib import Path
import sys,re,json,struct,io,contextlib,bisect
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    dd=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    fun=list(struct.iter_unpack('<III',n.PE.get_data(dd.VirtualAddress,dd.Size)));starts=[n.IB+r[0] for r in fun]
    rows=[];output=io.StringIO();seen=set()
    def record(at,size=None):
        if at in seen:return
        seen.add(at)
        i=bisect.bisect_right(starts,at)-1
        if size is None:size=min(n.IB+fun[i][1]-at,16000) if i>=0 and at<n.IB+fun[i][1] else 1000
        with contextlib.redirect_stdout(output):n.dis(at,size)
    for mid in range(0x45c5,0x45ca):
        row={'opcode':hex(mid)}
        for typ,base in (('decode',0x3981630),('debug',0x39824c0)):
            case=n.IB+struct.unpack('<I',n.rd(base+(mid-0x45bb)*4,4))[0];record(case,110)
            calls=[]
            for ins in n.MD.disasm(n.rd(case,100),case):
                if ins.mnemonic=='call' and ins.operands[0].type==2:calls.append(ins.operands[0].imm)
                if ins.mnemonic in ('jmp','ret'):break
            row[typ]={'case':hex(case),'calls':[hex(x) for x in calls]}
            for at in calls:record(at)
        rows.append(row)
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']]
        for mid in range(0x45c5,0x45ca):
            for match in re.finditer(b'\xba'+struct.pack('<I',mid),data):
                at=region['va']+match.start();direct=False
                for ins in n.MD.disasm(n.rd(at,90),at):
                    if ins.mnemonic=='call' and ins.operands[0].type==2 and ins.operands[0].imm in (0x1d4f150,0x1d507e0):direct=True
                    if ins.mnemonic=='ret':break
                if not direct:continue
                prev=n.rd(at-7,7);handler=None
                if prev[:3]==b'\x4c\x8d\x05':handler=at+struct.unpack_from('<i',prev,3)[0];record(handler)
                else:
                    index=bisect.bisect_right(starts,at)-1;record(starts[index])
                rows.append({'opcode':hex(mid),'sender_or_registration':hex(at),'handler':hex(handler) if handler else None})
    # Exact related UI event addresses found as original ASCII strings.
    wanted={0x5557618:'OPEN_ATLAS_CREATE_PANEL',0x5557580:'ATLAS_CREATE_STATE_CHANGED',0x55575f8:'SYNC_CURR_ATLAS_TYPE_DATA',0x56c43b8:'CREATE_ATLAS'}
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']]
        for match in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d][\s\S]{4}',data):
            at=region['va']+match.start();target=at+7+struct.unpack_from('<i',data,match.start()+3)[0]
            if target not in wanted:continue
            index=bisect.bisect_right(starts,at)-1;record(starts[index])
            rows.append({'event':wanted[target],'xref':hex(at),'function':hex(starts[index])})
    (HERE/'performance_atlas_native.txt').write_text(output.getvalue(),encoding='utf8')
    (HERE/'performance_atlas_map.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
