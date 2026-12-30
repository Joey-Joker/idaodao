"""Record exact saved-text sender/handler evidence; no live process access."""
from pathlib import Path
import sys,re,struct,json,io,contextlib,bisect
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    directory=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    functions=list(struct.iter_unpack('<III',n.PE.get_data(directory.VirtualAddress,directory.Size)))
    starts=[n.IB+r[0] for r in functions]
    mids=list(range(0x48e5,0x48ec))+list(range(0x4fa7,0x4fb6))+list(range(0x4a30,0x4a3f))
    out=io.StringIO();results=[];printed=set()
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']]
        for mid in mids:
            for match in re.finditer(b'\xba'+struct.pack('<I',mid),data):
                va=region['va']+match.start();calls=[]
                for ins in n.MD.disasm(n.rd(va,130),va):
                    if ins.mnemonic=='call' and len(ins.operands)==1 and ins.operands[0].type==2:
                        if ins.operands[0].imm in (0x1d4f150,0x1d507e0):calls.append(hex(ins.operands[0].imm))
                    if ins.mnemonic=='ret':break
                if not calls:continue
                index=bisect.bisect_right(starts,va)-1;start=starts[index];end=n.IB+functions[index][1]
                row={'mid':mid,'opcode':hex(mid),'at':hex(va),'function':hex(start),'end':hex(end),'calls':calls}
                prev=n.rd(va-7,7)
                if prev[:3]==b'\x4c\x8d\x05':row['handler']=hex(va+struct.unpack_from('<i',prev,3)[0])
                results.append(row)
                if start not in printed:
                    printed.add(start)
                    with contextlib.redirect_stdout(out):n.dis(start,min(end-start,48000))
    (HERE/'performance_hunting_senders.json').write_text(json.dumps(results,indent=2),encoding='utf8')
    (HERE/'performance_hunting_senders_native.txt').write_text(out.getvalue(),encoding='utf8')
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
