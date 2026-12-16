"""Bounded native life-ratio callers; no game execution."""
from pathlib import Path
import sys,re,struct,bisect,contextlib,io,json
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    q=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3];fs=list(struct.iter_unpack('<III',n.PE.get_data(q.VirtualAddress,q.Size)));starts=[n.IB+r[0]for r in fs]
    found=[];out=io.StringIO();seen=set()
    for region in n.MAP['regions']:
        chunk=n.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(b'\xe8',chunk):
            if m.start()+5>len(chunk):continue
            va=region['va']+m.start();dest=va+5+struct.unpack_from('<i',chunk,m.start()+1)[0]
            if dest!=0x18e9fa0:continue
            ix=bisect.bisect_right(starts,va)-1;start=starts[ix];end=n.IB+fs[ix][1]
            found.append(dict(at=hex(va),function=hex(start),size=end-start))
            if start in seen:continue
            seen.add(start)
            with contextlib.redirect_stdout(out):n.dis(start,min(end-start,6000))
    (HERE/'hunting_pet_life_native.txt').write_text(out.getvalue(),encoding='utf8')
    print(json.dumps(found,indent=2))
if __name__=='__main__':main()
