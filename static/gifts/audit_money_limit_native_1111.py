"""历史原生MoneyLimit字段/所有权引用，限定字符串目标的只读反汇编。"""
from pathlib import Path
import hashlib,re,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
targets={0x54ff0b0:'world_money_limit',0x526d490:'MoneyLimitCfg',0x526d4a8:'MoneyLimitInfo',
         0x526d708:'nMoney_1_Max',0x526d718:'nMoney_2_Max',0x54f40e0:'MoneyLimit_load_path'}
print('Historical code SHA256',hashlib.sha256(m.DUMP).hexdigest())
for region in m.MAP['regions']:
    code=m.DUMP[region['off']:region['off']+region['size']]
    for hit in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',code,re.S):
        va=region['va']+hit.start();target=va+7+struct.unpack('<i',hit[1])[0]
        if target not in targets:continue
        print('\nFIELD_REF',targets[target],hex(va));m.dis(va-32,144)
