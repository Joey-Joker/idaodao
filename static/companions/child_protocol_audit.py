"""按历史解密代码的消息名跳表恢复 Child 师妹养成消息编号。"""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as native

BASE_ID = 0x7b0e
BYTE_TABLE = 0x3d33558
JUMP_TABLE = 0x3d3334c


def main():
    rows = []
    for index in range(0x105):
        case = native.rd(BYTE_TABLE + index, 1)[0]
        target = native.IB + struct.unpack('<i', native.rd(JUMP_TABLE + case * 4, 4))[0]
        instruction = native.rd(target, 8)
        if instruction[:3] != b'\x48\x8d\x05' or instruction[7] != 0xc3:
            continue
        name_va = target + 7 + struct.unpack_from('<i', instruction, 3)[0]
        name = native.string(name_va)
        if name and 'CHILD' in name:
            rows.append(dict(id=hex(BASE_ID + index), name=name, case_va=hex(target),
                             name_va=hex(name_va)))
    adopt = dict(id='0x7b0d', name='CS_CHILD_MSGID_ADOPT_REQ', case_va='0x3d291d1',
                 name_va='0x58220e8')
    rows.insert(0, adopt)
    evidence = dict(kind='historical static decoded name switch; no live execution',
                    name_dispatch='0x3d291d9', byte_table=hex(BYTE_TABLE),
                    jump_table=hex(JUMP_TABLE), messages=rows)
    (HERE / 'child_protocol_audit.json').write_text(
        json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
    for row in rows:
        print(row['id'], row['name'])


if __name__ == '__main__':
    main()
