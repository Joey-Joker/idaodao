"""Exact retained PET union debug/codec tables, no target access."""
from pathlib import Path
import sys,struct,io,contextlib,json
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    out=io.StringIO();rows=[]
    for label,table,count in [('request_debug',0x399f57c,13),('notification_debug',0x39a35bc,14),('notification_handler',0x1ef5fac,14)]:
        for index,target in enumerate(struct.unpack('<'+'I'*count,n.rd(table,count*4)),1):
            va=n.IB+target
            rows.append(dict(kind=label,type=index,case=hex(va)))
            with contextlib.redirect_stdout(out):
                print(label,index,hex(va));n.dis(va,145)
    (HERE/'hunting_pet_union_native.txt').write_text(out.getvalue(),encoding='utf8')
    (HERE/'hunting_pet_union_cases.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
