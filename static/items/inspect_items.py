from pathlib import Path
import sys, json, re, mmap, struct
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'movement'))
import audit as a
s=a.s
if sys.argv[1]=='refs':
    for arg in sys.argv[2:]:
        target=int(arg,0)
        print('TARGET',hex(target))
        a.xrefs(target)
elif sys.argv[1]=='tables':
    source=HERE.parents[3]/'server_build/out/tablebin_decomp.bin'
    # Resolve explicit known workspace source, not a recursively searched blob.
    source=Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin')
    with source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        for match in re.finditer(rb'ObjName="([^"\r\n]{1,180})"',m):
            name=match.group(1).decode('utf-8',errors='replace')
            if re.search(sys.argv[2],name,re.I): print(hex(match.start()),name)
elif sys.argv[1]=='dis': s.dis(int(sys.argv[2],0),int(sys.argv[3],0))
elif sys.argv[1]=='stringrange':
    base=int(sys.argv[2],0); data=s.rd(base,int(sys.argv[3],0))
    for m in re.finditer(rb'[\x20-\x7e]{3,180}\x00',data): print(hex(base+m.start()),m.group()[:-1].decode())
elif sys.argv[1]=='func': a.func(int(sys.argv[2],0))
elif sys.argv[1]=='imm':
    targets=[int(x,0) for x in sys.argv[2:]]
    for target in targets:
        print('IMMEDIATE',hex(target))
        for region in s.MAP['regions']:
            data=s.DUMP[region['off']:region['off']+region['size']]
            for m in re.finditer(re.escape(struct.pack('<I',target)),data):
                va=region['va']+m.start()
                print(hex(va),s.rd(va-6,18).hex())
elif sys.argv[1]=='extract':
    source=Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin')
    with source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        at=int(sys.argv[2],0)
        start=max(m.rfind(b'<NewObj',max(0,at-2000),at+1),m.rfind(b'<[NewObj]',max(0,at-2000),at+1))
        end=m.find(b'</NewObj>',at,min(len(m),at+80_000_000))
        if start<0 or end<0: raise ValueError((start,end))
        data=m[start:end+9]
        (HERE/sys.argv[3]).write_bytes(data)
        print(len(data),data[:1500].decode('utf-8',errors='replace'))
elif sys.argv[1]=='find':
    source=Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin')
    with source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
        term=sys.argv[2].encode('utf-8'); at=0
        for i in range(8):
            at=m.find(term,at)
            if at<0: break
            print(hex(at),m[max(0,at-180):at+600].decode('utf-8',errors='replace'))
            at+=len(term)
