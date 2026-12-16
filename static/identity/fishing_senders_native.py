"""Exact original fishing sender/registration immediates in retained native text."""
from pathlib import Path
import bisect,contextlib,io,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native
def main():
    native.PE.parse_data_directories([3]);entries=native.PE.DIRECTORY_ENTRY_EXCEPTION
    starts=[native.IB+e.struct.BeginAddress for e in entries]
    rows=[];text=io.StringIO();printed=set()
    for region in native.MAP['regions']:
        code=native.DUMP[region['off']:region['off']+region['size']]
        for mid in range(0x6401,0x641d):
            for m in re.finditer(b'\xba'+struct.pack('<I',mid),code):
                va=region['va']+m.start();before=native.rd(va-7,7);after=native.rd(va+5,100)
                calls=[]
                for n,b in enumerate(after[:-4]):
                    if b==0xe8:
                        target=va+5+n+5+struct.unpack_from('<i',after,n+1)[0]
                        if target in (0x1d4f150,0x1d507e0):calls.append({'at':hex(va+5+n),'target':hex(target)})
                if not calls:continue
                i=bisect.bisect_right(starts,va)-1;start=starts[i];end=native.IB+entries[i].struct.EndAddress
                row={'mid':mid,'opcode':hex(mid),'at':hex(va),'begin':hex(start),'end':hex(end),'calls':calls}
                if before[:3]==b'\x4c\x8d\x05':row['registered_handler']=hex(va+struct.unpack_from('<i',before,3)[0])
                rows.append(row)
                if start not in printed:
                    printed.add(start)
                    with contextlib.redirect_stdout(text):native.dis(start,min(end-start,24000))
    (HERE/'fishing_native_senders.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    (HERE/'fishing_native_senders.txt').write_text(text.getvalue(),encoding='utf-8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
