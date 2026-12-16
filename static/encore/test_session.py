"""通过真实角色会话分派验证返场查询与神池限购并存，仅使用临时存档。"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
from test_career_session_integration import CareerSessionTests

case = CareerSessionTests()
case.setUp()
try:
    role = case.create(5)
    case.select(case.session, role)
    actor = role['actor_id']
    def request(mid, body):
        return struct.pack('>IIIIQI', 28+len(body), mid, 0, 123, actor, mid) + body
    result = case.session.handle_request(0x1159, request(0x1159, b'\0'))
    assert [int.from_bytes(packet[4:8], 'big') for packet in result] == [0x3fa, 0x115a]
    assert struct.unpack_from('>i', result[-1], 16)[0] == 33
    result = case.session.handle_request(0x37de, request(0x37de, b'\x07' + struct.pack('>i', 5086)))
    assert len(result) == 2
    rows = [struct.unpack_from('>i', packet, 13)[0] for packet in result]
    assert rows == [60, 211], rows
    assert case.session.fashion_encore.mall.store is case.session.fitting_lottery.mall.store
    print('真实角色会话分派通过：返场初始化、共享原子存档、返场/神池两组限购均保留')
finally:
    case.tearDown()
