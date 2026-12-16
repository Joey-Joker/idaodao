"""Original PRACTICE7A45..48 codecs; distinct from C3C talent exp/7DCD cookbook."""
import struct
from skill_protocol import response,request_body

TYPE_COUNT=12
FIELDS=('practice_value','practice_level','daily_basic','daily_total','last_update')
REQUESTS=frozenset((0x7a45,))


def _i32(value):
    if type(value) is not int or not -2**31<=value<2**31:raise ValueError('practice i32 bounds')
    return value


def initial(rows):
    rows=list(rows)
    if len(rows)!=TYPE_COUNT:raise ValueError('practice fixed12 records')
    return response(0x7a47,b''.join(struct.pack('>5i',*(_i32(row[k]) for k in FIELDS)) for row in rows))


def update(play_type,row,delta):
    if type(play_type) is not int or not 0<=play_type<TYPE_COUNT:raise ValueError('practice type index')
    return response(0x7a48,struct.pack('>7i',play_type,_i32(row['practice_value']),_i32(delta),
        _i32(row['practice_level']),_i32(row['daily_basic']),_i32(row['daily_total']),_i32(row['last_update'])))


def exchange_money(error=0):return response(0x7a46,struct.pack('>i',_i32(error)))


def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if len(body)!=4 or struct.unpack_from('>Q',inner,16)[0]!=actor:raise ValueError('practice request length/actor')
    return {'mid':mid,'action':'practice_exchange_money','value':struct.unpack('>i',body)[0]}


def decode_snapshot(packet):
    if len(packet)<12:raise ValueError('practice envelope')
    size,mid,selector=struct.unpack_from('>III',packet)
    if size!=len(packet) or mid!=selector:raise ValueError('practice envelope')
    body=packet[12:]
    if mid==0x7a47:
        if len(body)!=240:raise ValueError('practice fixed12x5i32')
        return {'rows':[dict(zip(FIELDS,row)) for row in struct.iter_unpack('>5i',body)]}
    if mid==0x7a48:
        if len(body)!=28:raise ValueError('practice update7i32')
        typ,value,delta,level,basic,total,last=struct.unpack('>7i',body)
        if not 0<=typ<TYPE_COUNT:raise ValueError('practice type index')
        return {'play_type':typ,'delta':delta,'row':dict(zip(FIELDS,(value,level,basic,total,last)))}
    raise ValueError('not original practice snapshot')
