"""保留特殊探索查询的原调用约定、位面判定与函数前缀。"""
from contextlib import redirect_stdout
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as native

guards = [dict(va=hex(va), bytes=native.rd(va, 16).hex())
          for va in (0x19d58f0, 0x1f76b90, 0x1f78e00)]
with (HERE / 'exploration_area_checks.txt').open('w', encoding='utf8') as output:
    with redirect_stdout(output):
        print('历史 DX12 text SHA256:', hashlib.sha256(native.DUMP).hexdigest())
        print('2459371..2459384: PlayerXY截断为i32，area_id在r8，x在r9，y在栈。')
        print('1F76B90: 已加载AreaManager的只读AreaID查找；未找到返回false。')
        print('1F78E00: 原AlignedLayer/cache/bypass和XY几何；不以位置数组第四项代替位面。')
        for va, size in ((0x2459349, 0x50), (0x19d58f0, 0x6b),
                         (0x1f76b90, 0x92), (0x1f78e00, 0x1a0)):
            native.dis(va, size)
path = HERE.parent / 'identity/identity_context_native_guards.json'
document = json.loads(path.read_bytes())
document['area_guards'] = guards
path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
print(guards)
