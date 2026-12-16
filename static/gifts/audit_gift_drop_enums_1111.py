"""历史客户端代码快照的礼包枚举注册点；不执行客户端。"""
from pathlib import Path
import hashlib,json,re,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m

targets={}
for sec in m.PE.sections:
    if not sec.Characteristics&0x40000000 or sec.Characteristics&0x20000000:continue
    for hit in re.finditer(rb'GIFT_DROP_[A-Z_0-9]+\x00',sec.get_data()):
        targets[m.IB+sec.VirtualAddress+hit.start()]=hit[0][:-1].decode()
print('Historical dump SHA256',hashlib.sha256(m.DUMP).hexdigest())
for region in m.MAP['regions']:
    code=m.DUMP[region['off']:region['off']+region['size']]
    for hit in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',code,re.S):
        va=region['va']+hit.start();target=va+7+struct.unpack('<i',hit[1])[0]
        if target not in targets:continue
        print('\nENUM_REF',targets[target],hex(va),'prefix',m.rd(va-16,16).hex())
        m.dis(va,64)
