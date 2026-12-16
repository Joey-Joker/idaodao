"""Retained native shop quota message/name/consumer audit only."""
import sys,re,struct,io,contextlib
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    d=n.EXE_PATH.read_bytes();targets={}
    for name in ('SHOP_ITEM_PERSONAL_LIMIT_INFO','SHOP_ITEMS_SERVER_DATA_SYNC','SHOP_MSGID_SHOP_PERIOD_LIMIT_RSP'):
        off=d.find(name.encode()+b'\0')
        if off>=0:targets[n.IB+n.PE.get_rva_from_offset(off)]=name
    out=io.StringIO();pattern=re.compile(rb'[\x48\x4c][\x8d][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for r in n.MAP['regions']:
        b=n.DUMP[r['off']:r['off']+r['size']]
        for m in pattern.finditer(b):
            at=r['va']+m.start();target=at+7+struct.unpack_from('<i',b,m.start()+3)[0]
            if target not in targets:continue
            with contextlib.redirect_stdout(out):print(targets[target]);n.dis(at,180)
    (HERE/'supplies_quota_message_native.txt').write_text(out.getvalue(),encoding='utf8');print('written',len(out.getvalue()))
if __name__=='__main__':main()
