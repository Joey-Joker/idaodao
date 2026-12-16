"""从保存的原生消息名分发表恢复返场消息号，不按消息相邻关系猜测。"""
from pathlib import Path
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as m

rows = []
for index in range(0x63):
    selector = m.rd(0x3d2b7e4 + index, 1)[0]
    branch = struct.unpack('<I', m.rd(0x3d2b74c + selector * 4, 4))[0] + m.IB
    if 0x3d2016c <= branch <= 0x3d201a4:
        instruction = next(m.MD.disasm(m.rd(branch, 7), branch))
        name = m.string(branch + 7 + instruction.operands[1].mem.disp)
        rows.append(dict(id=0x1145 + index, opcode=hex(0x1145 + index), name=name, branch=hex(branch)))
document = dict(
    method='保存的原生分发表：输入消息号减0x1145，字节索引表选择分支，分支返回消息名',
    dispatch_va='0x3d200af', selector_table_va='0x3d2b7e4', branch_table_va='0x3d2b74c',
    sources={str(path.relative_to(m.ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in (m.EXE_PATH, m.DUMP_PATH, m.MAP_PATH)},
    messages=rows,
)
(HERE / 'message_ids.json').write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding='utf8')
print('\n'.join(f"{row['opcode']} {row['name']}" for row in rows))
