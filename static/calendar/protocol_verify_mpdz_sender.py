"""原导师NPC请求与Paozao个人数据同步的离线decoder验证。"""
from pathlib import Path
import struct
import sys
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT


def main():
    rid = (2 << 48) | 1098
    func_id = 10161001 * 100
    body = struct.pack('>QiIi', rid, func_id, 1, 1)
    assert len(body) == 20
    cpu = CPU(body)
    assert cpu.run(0x3bf3380) == (0, len(body))
    for offset, size, value in ((0, 8, rid), (8, 4, func_id), (12, 4, 1), (16, 4, 1)):
        assert cpu.read(OUTPUT + offset, size) == value
    response = struct.pack('>i', 0) + body
    cpu = CPU(response)
    assert cpu.run(0x3bf36a0) == (0, len(response))
    for offset, size, value in ((0, 4, 0), (4, 8, rid), (12, 4, func_id), (16, 4, 1), (20, 4, 1)):
        assert cpu.read(OUTPUT + offset, size) == value
    body = struct.pack('>iBHIH', 1, 0, 12, 1760000000, 50)
    cpu = CPU(struct.pack('>I', 0xcb2) + body)
    assert cpu.run(0x3c3c6f0) == (0, len(body) + 4)
    # output含outer mid；personal_data count在+4、首row在+8。
    for offset, size, value in ((0, 4, 0xcb2), (4, 4, 1), (8, 1, 0),
                                (9, 2, 12), (11, 4, 1760000000), (15, 2, 50)):
        assert cpu.read(OUTPUT + offset, size) == value
    for count, error in ((-1, 0xfffffffa), (3, 0xfffffff9)):
        cpu = CPU(struct.pack('>i', count))
        assert cpu.run(0x3adfc50)[0] == error
    print('导师type83原151A请求20字节、1519响应24字节、CB2 Paozao行3字段与count0..2边界验证通过')


if __name__ == '__main__':
    main()
