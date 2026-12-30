"""Read-only retained PE/shop group protocol evidence, no client execution."""
from pathlib import Path
import contextlib,sys,struct
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[0]))
import current_listen_static as s
with (HERE/'group_protocol_native_evidence.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    print('Historical current DX12 mapped regions; no live target attached.')
    for label,start,size in [
        ('request Open_group decoder',0x3a62550,0xbf),
        ('response Open_group encoder',0x3a64490,0xa1),
        ('response Open_group decoder',0x3a64540,0x12b),
        ('response Open_group debug',0x3a64680,0x11c),
        ('response action9 consumer',0x1d6de7a,0x5f),
        ('group sync/callback',0x32e7670,0x188),
        ('group stock consumer',0x32e7860,0x1de),
        ('group request sender',0x32e7198,0x5f),
        ('group buy sender',0x2ff1962,0x3f)]:
        print('\nLABEL',label);s.dis(start,size)
    for label,table in [('request',0x3a63048),('response debug',0x3a65ffc),('response handler',0x1d70288)]:
        print('switch',label,[(i+1,hex(v+0x400000)) for i,v in enumerate(struct.unpack('<11I',s.rd(table,44)))])
print(HERE/'group_protocol_native_evidence.txt')
