"""依据原生字段布局检查限购与成就增量包。"""
from pathlib import Path
import struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fitting_lottery_shop_protocol import decode_limit_request,build_personal_limits,build_achievement_complete

actor=281475032260659
# 真实兑换成功后原客户端发出的33B请求；5086是iReserved，不是数组计数。
query=bytes.fromhex('00000021000037de00000000000063da00010000034fa033000037de07000013de')
assert decode_limit_request(query,actor)==dict(reserved=5086)
for reserved in(0,-1,2**31-1,-2**31):
    body=struct.pack('>Bi',7,reserved)
    request=struct.pack('>IIIIQI',28+len(body),0x37de,0,0,actor,0x37de)+body
    assert decode_limit_request(request,actor)==dict(reserved=reserved)
rows=[dict(shelf_id=42875,bought=1,refresh=0,last_refresh=0,stock=1),
      dict(shelf_id=42188,bought=1,refresh=4,last_refresh=1793462460,stock=2)]
packet=build_personal_limits(rows)
assert struct.unpack_from('>III',packet)==(57,0x37dd,0x37dd)
assert packet[12:17]==struct.pack('>Bi',7,2)
assert list(struct.iter_unpack('>iIiii',packet[17:]))==[(42875,1,0,0,1),(42188,1,4,1793462460,2)]
assert len(build_personal_limits([]))==17
old_body=struct.pack('>BiIii',7,1,4444,2,1793491200)
old_query=struct.pack('>IIIIQI',28+len(old_body),0x37de,0,0,actor,0x37de)+old_body
extra=struct.pack('>I',34)+query[4:]+b'\0'
wrong_action=query[:28]+b'\x06'+query[29:]
for change in (query[:-1],old_query,extra,wrong_action):
    try:decode_limit_request(change,actor)
    except ValueError:pass
    else:raise AssertionError('Malformed native query accepted')
try:decode_limit_request(query,actor+1)
except ValueError:pass
else:raise AssertionError('Other actor query accepted')
done=build_achievement_complete(38331,1794396000,total_points=0,total_score=0)
assert struct.unpack_from('>III',done)==(36,0x1d6e,0x1d6e)
assert struct.unpack_from('>IiIIIi',done,12)==(38331,0,1794396000,0,0,0)
preserved=build_achievement_complete(38331,1794396000,total_points=123,total_score=456)
assert struct.unpack_from('>II',preserved,24)==(123,456)
print('Shop limit and achievement incremental protocol checks passed')
