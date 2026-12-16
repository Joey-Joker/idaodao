"""Retained native single-player treasure codecs (no process or persistence IO).

Bodies follow 3999A90 selectors. See static/identity/treasure_*native.txt.
SINGLE_REQUEST为背包位置和bMult_num，倍率由玩法302的会员选项提供。
"""
import struct
from skill_protocol import request_body, response

SINGLE_REQUEST = 0x4807
MAX_DISTRICTS = 64
MAX_POSITIONS = MAX_POINTS = 5


def _n(value, bits=32, signed=True):
    low = -(1 << (bits-1)) if signed else 0
    high = (1 << (bits-1 if signed else bits))-1
    if type(value) is not int or not low <= value <= high:
        raise ValueError('Treasure native scalar bounds')
    return value


def _i(*values):
    return struct.pack('>'+'i'*len(values), *[_n(v) for v in values])


def _map(map_id, instance_id):
    return struct.pack('>iQ', _n(map_id), _n(instance_id,64,False))


def decode_request(mid, inner, actor):
    if mid != SINGLE_REQUEST:
        return None
    body = request_body(mid, inner)
    if len(body) != 5 or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('Treasure request size/actor')
    slot, count = struct.unpack('>iB', body)
    # Wire accepts the byte; gameplay must additionally validate positive count.
    return dict(mid=mid, action='single', bag_slot=slot, count=count)


def single_result(error=0):
    return response(0x4808, _i(error))


def counter_body(row):
    return struct.pack('>IIHHHi',
        _n(row.get('id',0),32,False), _n(row.get('last_update',0),32,False),
        *[_n(row.get(k,0),16,False) for k in ('daily','weekly','monthly')],
        _n(row.get('free_num',0)))


def counter(row):
    return response(0x47FC, counter_body(row))


def brief_body(districts=(), timestamp=0, expires=0):
    rows = list(districts)
    if len(rows) > MAX_DISTRICTS:
        raise ValueError('Treasure district cap64')
    return (struct.pack('>H',len(rows)) +
        b''.join(_i(r['district_id'],r['count']) for r in rows) +
        struct.pack('>II',_n(timestamp,32,False),_n(expires,32,False)))


def point_body(row):
    return struct.pack('>iiII',_n(row['x']),_n(row['y']),
        _n(row['return_time'],32,False),_n(row['expires'],32,False))


def search_body(row):
    error = _n(row.get('error',0))
    out = _i(error)
    if error == 0:
        out += _i(row['x'],row['y'],row['distance'])
    elif -0x2039f <= error <= -0x2039f+999:
        out += _i(row['range'],row['direction'])
    # Native discriminated union has no payload outside this error range.
    return out + struct.pack('>II',_n(row['timestamp'],32,False),_n(row['expires'],32,False))


def finding(map_id, instance_id, return_time):
    return response(0x47E1,_map(map_id,instance_id)+struct.pack('>I',_n(return_time,32,False)))


def map_result(map_id, instance_id, districts=(), timestamp=0, expires=0):
    return response(0x47E2,_map(map_id,instance_id)+brief_body(districts,timestamp,expires))


def position_result(map_id, instance_id, row):
    return response(0x47E3,_map(map_id,instance_id)+search_body(row))


def point_found(map_id, instance_id, row):
    return response(0x47E7,_map(map_id,instance_id)+point_body(row))


def vanish(map_id, instance_id, x, y):
    return response(0x47E6,_map(map_id,instance_id)+_i(x,y))


def dig_result(map_id, instance_id, x, y, error=0):
    return response(0x47E5,_i(error)+_map(map_id,instance_id)+_i(x,y))


def actor_info(map_id, instance_id, *, brief=None, group_brief=None,
               positions=(), points=(), group_count=None, normal_count=None):
    positions,points = list(positions),list(points)
    if len(positions)>MAX_POSITIONS or len(points)>MAX_POINTS:
        raise ValueError('Treasure actor position/point cap5')
    body = _map(map_id,instance_id)
    for row in (brief or {},group_brief or {}):
        body += brief_body(row.get('districts',()),row.get('timestamp',0),row.get('expires',0))
    body += struct.pack('>h',len(positions))+b''.join(search_body(r) for r in positions)
    body += _i(len(points))+b''.join(point_body(r) for r in points)
    body += counter_body(group_count or {})+counter_body(normal_count or {})
    return response(0x47E4,body)
