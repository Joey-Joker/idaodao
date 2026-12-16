"""Bounded PET48DB..DD native consumers/codecs; retained files only."""
from pathlib import Path
import sys,struct,re,bisect,io,contextlib,json
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    q=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3];fs=list(struct.iter_unpack('<III',n.PE.get_data(q.VirtualAddress,q.Size)));starts=[n.IB+r[0]for r in fs]
    found=[];targets=set();out=io.StringIO()
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']]
        patterns=[b'\xba'+struct.pack('<I',i)for i in range(0x48db,0x48de)]+[b'\x48\x81\xc2'+struct.pack('<i',-0x48db),b'\x81\xea'+struct.pack('<I',0x48db)]
        for pattern in patterns:
            for m in re.finditer(re.escape(pattern),data):
                va=region['va']+m.start();ix=bisect.bisect_right(starts,va)-1;start=starts[ix];end=n.IB+fs[ix][1]
                if end-start>100000:continue
                near=list(n.MD.disasm(n.rd(va,100),va));calls=[i.operands[0].imm for i in near if i.mnemonic=='call'and i.operands[0].type==2]
                if pattern[:1]==b'\xba'and not any(a in(0x1d4f150,0x1d507e0)for a in calls):continue
                record=dict(at=hex(va),function=hex(start),end=hex(end),calls=list(map(hex,calls)))
                prev=n.rd(va-7,7)
                if prev[:3]==b'\x4c\x8d\x05':
                    handler=va+struct.unpack_from('<i',prev,3)[0];record['handler']=hex(handler);targets.add(handler)
                found.append(record);targets.add(start)
    for start in sorted(targets):
        ix=bisect.bisect_right(starts,start)-1;end=n.IB+fs[ix][1]
        with contextlib.redirect_stdout(out):n.dis(start,min(end-start,6000))
    (HERE/'hunting_pet_refs.json').write_text(json.dumps(found,indent=2),encoding='utf8')
    (HERE/'hunting_pet_native.txt').write_text(out.getvalue(),encoding='utf8')
    print(json.dumps(found,indent=2))
if __name__=='__main__':main()
