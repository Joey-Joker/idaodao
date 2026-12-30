"""原神池商店个人限购 action7；与全局库存 action1 分开。"""
import struct
from skill_protocol import request_body,response
from achievement_protocol import build_achievement_complete

def decode_limit_request(inner,actor):
    body=request_body(0x37de,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('Shop limit actor mismatch')
    # C2S stLimit_info ->38F2540 prints one [iReserved], not the S2C array.
    if len(body)!=5 or body[0]!=7:raise ValueError('Shop limit request action/length')
    return dict(reserved=struct.unpack_from('>i',body,1)[0])

def build_personal_limits(rows):
    """完整替换个人限购表：shelf_id, bought, refresh, last_refresh, stock。"""
    rows=list(rows)
    if len(rows)>5000:raise ValueError('Shop personal limit row count')
    if len({r['shelf_id']for r in rows})!=len(rows):raise ValueError('Duplicate shop personal limit shelf')
    body=bytearray(struct.pack('>Bi',7,len(rows)))
    for row in rows:
        sid=row['shelf_id'];bought=row['bought'];refresh=row['refresh'];last=row['last_refresh'];stock=row['stock']
        if type(sid)is not int or not 0<sid<2**31 or type(bought)is not int or not 0<=bought<2**32:
            raise ValueError('Shop personal limit identity/count')
        if any(type(v)is not int or not -2**31<=v<2**31 for v in(refresh,last,stock)):
            raise ValueError('Shop personal limit signed field')
        body+=struct.pack('>iIiii',sid,bought,refresh,last,stock)
    return response(0x37dd,bytes(body))

