from pathlib import Path
import contextlib,json,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    targets={}
    for tag in (10,13,37,67):
        slot=n.rd(0x2cc5180+tag-1,1)[0]
        target=0x400000+struct.unpack('<I',n.rd(0x2cc50f0+4*slot,4))[0]
        targets[str(tag)]=hex(target)
    with (HERE/'hit_consumer_native.txt').open('w',encoding='utf-8') as stream,contextlib.redirect_stdout(stream):
        for target in targets.values():n.dis(int(target,16),0x260)
        n.dis(0x2571380,0x1120)
    print(targets)
if __name__=='__main__':main()
