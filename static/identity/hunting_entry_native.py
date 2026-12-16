"""Literal910035/910034 retained native entry audit; no client execution."""
from pathlib import Path
import sys,re,struct,bisect,io,contextlib,json
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    q=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3];fs=list(struct.iter_unpack('<III',n.PE.get_data(q.VirtualAddress,q.Size)));starts=[n.IB+r[0]for r in fs]
    found=[];output=io.StringIO()
    for region in n.MAP['regions']:
        data=n.DUMP[region['off']:region['off']+region['size']]
        for skill in(910035,910034):
            for m in re.finditer(re.escape(struct.pack('<I',skill)),data):
                va=region['va']+m.start();ix=bisect.bisect_right(starts,va)-1;start=starts[ix];end=n.IB+fs[ix][1]
                if not start<=va<end:continue
                found.append(dict(skill=skill,at=hex(va),function=hex(start),end=hex(end)))
                with contextlib.redirect_stdout(output):n.dis(max(start,va-32),min(300,end-max(start,va-32)))
    (HERE/'hunting_entry_refs.json').write_text(json.dumps(found,indent=2),encoding='utf8')
    (HERE/'hunting_entry_native.txt').write_text(output.getvalue(),encoding='utf8')
    print(json.dumps(found,indent=2))
if __name__=='__main__':main()
