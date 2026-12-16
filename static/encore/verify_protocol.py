"""用保留的客户端解码指令验证返场响应，不连接或修改运行中的游戏。"""
from pathlib import Path
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from fashion_encore_protocol import (
    build_info, build_explore, build_wish, build_list, decode_request,
    INFO_REQ, EXPLORE_REQ, WISH_REQ, LIST_REQ, build_scores, build_claim,
)
from emulate_empty_actor import CPU, OUTPUT


def main():
    garments = [(101, 0x80000001, 17, 2), (202, 7, 9, 1)]
    packet = build_info(7, 31, garments, [101], [202, 303, 404], 6)
    cpu = CPU(packet[12:])
    assert cpu.run(0x3ae4a10) == (0, len(packet) - 12)
    assert [cpu.read(OUTPUT + i * 4, 4) for i in range(4)] == [0, 7, 31, 2]
    for index, row in enumerate(garments):
        assert [cpu.read(OUTPUT + 16 + index * 16 + i * 4, 4) for i in range(4)] == list(row)
    assert cpu.read(OUTPUT + 8 + 0x7d08, 4) == 1
    assert cpu.read(OUTPUT + 8 + 0x7d0c, 4) == 101
    assert cpu.read(OUTPUT + 8 + 0x7d18, 4) == 3
    assert [cpu.read(OUTPUT + 8 + 0x7d1c + i * 4, 4) for i in range(3)] == [202, 303, 404]
    assert cpu.read(OUTPUT + 8 + 0x7d28, 4) == 6
    for packet, decoder in (
        (build_info(7, 0, [], [], [], 6), 0x3ae4a10),
        (build_explore(101, 1, 10, 0x80000001, [(12345, 2), (67890, 3)], 18, 4), 0x3ae4f50),
        (build_explore(101, 0, 1, 0, [], 0, 0, error=-1), 0x3ae4f50),
        (build_wish(-1), 0x38f24d0),
        (build_list(garments), 0x3ae5510),
        (build_list([]), 0x3ae5510),
    ):
        cpu = CPU(packet[12:])
        assert cpu.run(decoder) == (0, len(packet) - 12), hex(decoder)
        if decoder == 0x3ae4f50 and cpu.read(OUTPUT, 4) == 0:
            assert [cpu.read(OUTPUT + i * 4, 4) for i in range(6)] == [0, 101, 1, 10, 0x80000001, 2]
            assert [cpu.read(OUTPUT + 24 + i * 4, 4) for i in range(4)] == [12345, 2, 67890, 3]
            assert cpu.read(OUTPUT + 0x68, 4) == 18
            assert cpu.read(OUTPUT + 0x6c, 4) == 4
        if decoder == 0x3ae5510 and garments and len(packet) > 20:
            assert cpu.read(OUTPUT + 8, 4) == 101
            assert cpu.read(OUTPUT + 12, 4) == 0x80000001

    # 此会话的真实查询/探索请求；角色零值的登录查询也按其真实 actor 解码。
    session = HERE.parents[1] / 'offline_sessions/85ed305dbef44330bf432d37c96f45cc.server.jsonl'
    observed = set()
    for line in session.read_text(encoding='utf8').splitlines():
        row = json.loads(line)
        if row.get('kind') != 'request' or row.get('mid') not in (INFO_REQ, EXPLORE_REQ, LIST_REQ):
            continue
        request = bytes.fromhex(row['hex'])
        actor = int.from_bytes(request[16:24], 'big')
        mid, fields = decode_request(request, actor)
        observed.add(mid)
        assert fields == ((0, 0, 1) if mid == EXPLORE_REQ else (0,))
        for invalid in (request[:-1], request + b'\0', request[:16] + struct.pack('>Q', actor + 1) + request[24:]):
            try:
                decode_request(invalid, actor)
            except ValueError:
                pass
            else:
                raise AssertionError('错误身份或长度的返场请求被接受')
    assert observed == {INFO_REQ, EXPLORE_REQ, LIST_REQ}
    actor = 281475032260659
    for ids in ((), (101,), (101, 202, 303)):
        body = struct.pack('>i', len(ids)) + b''.join(struct.pack('>i', value) for value in ids)
        request = struct.pack('>IIIIQI', 28 + len(body), WISH_REQ, 0, 0, actor, WISH_REQ) + body
        assert decode_request(request, actor) == (WISH_REQ, ids)
        cpu = CPU(body)
        assert cpu.run(0x3948c40) == (0, len(body))
    records = [(0, (), 0, 0) for _ in range(11)]
    records[10] = (77, (1, 2), 123, 456)
    packet = build_scores(records)
    cpu = CPU(packet[12:])
    assert cpu.run(0x3adb260) == (0, len(packet)-12)
    row = OUTPUT + 4 + 10*0xa8
    assert cpu.read(row, 8) == 77
    assert [cpu.read(row+offset, 4) for offset in (8, 12, 16, 0x9c)] == [2, 1, 2, 123]
    assert cpu.read(row+0xa0, 8) == 456
    packet = build_claim(3)
    cpu = CPU(packet[12:])
    assert cpu.run(0x38ff400) == (0, 12)
    assert [cpu.read(OUTPUT+i*4, 4) for i in range(3)] == [0, 10, 3]
    print('返场协议：6种原生响应解码、真实查询/探索请求、许愿解码及身份/长度检查通过')


if __name__ == '__main__':
    main()
