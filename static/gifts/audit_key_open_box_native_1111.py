"""保存的历史客户端中KeyOpenBox资源布局与绑定枚举；不执行客户端。"""
from pathlib import Path
import hashlib,re,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m

targets={0x52a2548:'KeyOpenBoxTable',0x52a25a0:'KeyOpenBoxCfg',0x5503218:'world_key_open_box',
         0x52a2558:'ENUM_OBBT_LIKE_KEY',0x52a25c0:'nKeyTidArray',0x52a25d0:'nBoxTid'}
print('Historical code SHA256',hashlib.sha256(m.DUMP).hexdigest())
for region in m.MAP['regions']:
    code=m.DUMP[region['off']:region['off']+region['size']]
    for hit in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',code,re.S):
        va=region['va']+hit.start();target=va+7+struct.unpack('<i',hit[1])[0]
        if target not in targets:continue
        print('\nFIELD_REF',targets[target],hex(va));m.dis(va-24,136)
