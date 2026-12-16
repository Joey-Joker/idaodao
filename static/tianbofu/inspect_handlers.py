"""在已有客户端代码快照中定位天波府 UI 消费者。"""
import bisect,contextlib,struct,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native

directory=native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
functions=[(native.IB+a,native.IB+b)for a,b,_ in struct.iter_unpack('<III',native.rd(native.IB+directory.VirtualAddress,directory.Size))if a and b>a]
selected=[(a,b)for a,b in functions if 0x356c090<=a<0x356c340 or 0x356dd00<=a<0x3573e00]
with (HERE/'client_handlers_native.txt').open('w',encoding='utf8')as stream,contextlib.redirect_stdout(stream):
    for a,b in selected:native.dis(a,b-a)
for line in (HERE/'client_handlers_native.txt').read_text('utf8').splitlines():
    if any(term in line.lower()for term in ('tower','round','reward','result','7feb','7fe6','7ff2','success','fail')):print(line)
starts=[a for a,b in functions];hits=set()
for region in native.MAP['regions']:
    data=native.DUMP[region['off']:region['off']+region['size']]
    for mid in (0x7fe6,0x7fea,0x7feb,0x7ff2):
        pos=0
        while (pos:=data.find(struct.pack('<I',mid),pos))>=0:
            va=region['va']+pos;pos+=4
            i=bisect.bisect_right(starts,va)-1
            if i>=0 and va<functions[i][1]:hits.add(functions[i])
print('message consumers',[(hex(a),hex(b))for a,b in sorted(hits)])
with (HERE/'dispatch_native.txt').open('w',encoding='utf8')as stream,contextlib.redirect_stdout(stream):
    for a,b in sorted(hits):native.dis(a,b-a)
