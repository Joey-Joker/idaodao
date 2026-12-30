"""Static original ShenBing/JiaZi protocol codecs; no gameplay side effects.

Resource requirements, costs, transactions and stat effects belong to the
authoritative caller. A success response must never substitute for those checks.
"""
from dataclasses import dataclass
import struct
from native_items import response

SHENBING_ACTIVATE_REQ=0x76c1
SHENBING_ACTIVATE_RSP=0x76c2
ZHILIAO_ACTIVATE_REQ=0x76c3
ZHILIAO_ACTIVATE_RSP=0x76c4
SHENBING_LEVELUP_REQ=0x76c5
SHENBING_LEVELUP_RSP=0x76c6
ZHILIAO_LEVELUP_REQ=0x76c7
ZHILIAO_LEVELUP_RSP=0x76c8
ACTOR_SHENBING_DATA_NOTI=0x76c9
QLS_RESURRECTION_TOGGLE_REQ=0x76ca
QLS_RESURRECTION_TOGGLE_RSP=0x76cb
ZHUHUN_ENABLE_REQ=0x76cc
ZHUHUN_ENABLE_RSP=0x76cd
SHENBING_UNION_ENCODER=0x3ca94c0
SHENBING_UNION_DECODER=0x3ca95c0
SHENBING_DATA_ENCODER=0x3ac5950
SHENBING_DATA_DECODER=0x3ac5a30
SHENBING_NATIVE_DATA_SIZE=0x452d
SHENBING_NATIVE_ROW_SIZE=0xb1
MAX_SHENBING=100
MAX_ZHILIAO=10


@dataclass(frozen=True)
class ZhiliaoState:
    zhiliao_id:int
    level:int
    zhanli_add:int=0
    levelup_timestamp:int=0


@dataclass(frozen=True)
class ShenbingState:
    shenbing_id:int
    level:int
    zhiliao:tuple=()
    zhanli_add:int=0
    zhuhun_enabled:int=0


def _i32(value):
    if type(value) is not int or not -2**31<=value<2**31:raise ValueError('signed i32 field')
    return value


def _nonnegative(value):
    if _i32(value)<0:raise ValueError('nonnegative field')
    return value


def _id(value):
    if _i32(value)<=0:raise ValueError('positive resource ID')
    return value


def _flag(value):
    if type(value) is not int or value not in (0,1):raise ValueError('boolean byte')
    return value


def _actor(value):
    if type(value) is not int or not 0<value<2**64 or (value>>48)&15!=1:
        raise ValueError('player actor RID')
    return value


def _rows(rows):
    rows=tuple(rows)
    if len(rows)>MAX_SHENBING:raise ValueError('Shenbing count')
    seen=set()
    for row in rows:
        if not isinstance(row,ShenbingState):raise ValueError('Shenbing row')
        _id(row.shenbing_id);_nonnegative(row.level);_nonnegative(row.zhanli_add);_flag(row.zhuhun_enabled)
        if row.shenbing_id in seen:raise ValueError('duplicate Shenbing ID')
        seen.add(row.shenbing_id)
        if len(row.zhiliao)>MAX_ZHILIAO:raise ValueError('Zhiliao count')
        zseen=set()
        for child in row.zhiliao:
            if not isinstance(child,ZhiliaoState):raise ValueError('Zhiliao row')
            _id(child.zhiliao_id);_nonnegative(child.level);_nonnegative(child.zhanli_add);_nonnegative(child.levelup_timestamp)
            if child.zhiliao_id in zseen:raise ValueError('duplicate Zhiliao ID')
            zseen.add(child.zhiliao_id)
    return rows


def build_shenbing_data(actor,rows=(),*,qls_enabled=0,last_toggle_time=0):
    """76C9 absolute actor snapshot, including all owned items explicitly supplied.

    Native 3AC5950/3AC5A30 encode dynamic counts; do not send native fixed arrays
    as wire. An empty snapshot clears/initializes local owned data legitimately.
    This function supplies no automatic activation, prestige or stat benefits.
    """
    _actor(actor);rows=_rows(rows);_flag(qls_enabled);_nonnegative(last_toggle_time)
    chunks=[struct.pack('>Qi',actor,len(rows))]
    for row in rows:
        chunks.append(struct.pack('>iii',row.shenbing_id,row.level,len(row.zhiliao)))
        for child in row.zhiliao:
            chunks.append(struct.pack('>iiii',child.zhiliao_id,child.level,child.zhanli_add,child.levelup_timestamp))
        chunks.append(struct.pack('>iB',row.zhanli_add,row.zhuhun_enabled))
    chunks.append(struct.pack('>Bi',qls_enabled,last_toggle_time))
    return response(ACTOR_SHENBING_DATA_NOTI,b''.join(chunks))


def build_shenbing_native_image(actor,rows=(),*,qls_enabled=0,last_toggle_time=0):
    """Expected pure union-decoder output body (no selector), not a wire packet."""
    _actor(actor);rows=_rows(rows);_flag(qls_enabled);_nonnegative(last_toggle_time)
    image=bytearray(8+SHENBING_NATIVE_DATA_SIZE)
    struct.pack_into('<Qi',image,0,actor,len(rows))
    for index,row in enumerate(rows):
        offset=8+4+index*SHENBING_NATIVE_ROW_SIZE
        struct.pack_into('<iii',image,offset,row.shenbing_id,row.level,len(row.zhiliao))
        for zindex,child in enumerate(row.zhiliao):
            struct.pack_into('<iiii',image,offset+12+zindex*16,child.zhiliao_id,child.level,child.zhanli_add,child.levelup_timestamp)
        struct.pack_into('<iB',image,offset+0xac,row.zhanli_add,row.zhuhun_enabled)
    struct.pack_into('<Bi',image,8+0x4528,qls_enabled,last_toggle_time)
    return bytes(image)


def decode_shenbing_request(inner,actor):
    """Strict request envelope plus one i32 ID (or enabled flag for 76CA).

    Original request structure is exactly 4B; no client-provided level, cost,
    reward or transaction ID is trusted. Caller owns resource and session checks.
    """
    _actor(actor)
    if not isinstance(inner,(bytes,bytearray)) or len(inner)!=32:raise ValueError('Shenbing request size')
    length,mid=struct.unpack_from('>II',inner)
    actions={SHENBING_ACTIVATE_REQ:'activate_shenbing',ZHILIAO_ACTIVATE_REQ:'activate_zhiliao',SHENBING_LEVELUP_REQ:'levelup_shenbing',ZHILIAO_LEVELUP_REQ:'levelup_zhiliao',QLS_RESURRECTION_TOGGLE_REQ:'toggle_qls',ZHUHUN_ENABLE_REQ:'enable_zhuhun'}
    if length!=32 or mid not in actions:raise ValueError('Shenbing request opcode')
    if struct.unpack_from('>Q',inner,16)[0]!=actor or struct.unpack_from('>I',inner,24)[0]!=mid:
        raise ValueError('Shenbing request identity')
    value=struct.unpack_from('>i',inner,28)[0]
    if mid==QLS_RESURRECTION_TOGGLE_REQ:_flag(value)
    else:_id(value)
    return dict(mid=mid,action=actions[mid],value=value)


def build_activate_response(resource_id,*,error,zhiliao=False):
    _id(resource_id);_i32(error)
    return response(ZHILIAO_ACTIVATE_RSP if zhiliao else SHENBING_ACTIVATE_RSP,struct.pack('>ii',error,resource_id))


def build_shenbing_levelup_response(shenbing_id,dst_level,*,error):
    _id(shenbing_id);_nonnegative(dst_level);_i32(error)
    return response(SHENBING_LEVELUP_RSP,struct.pack('>iii',error,dst_level,shenbing_id))


def build_zhiliao_levelup_response(zhiliao_id,dst_level,levelup_timestamp,*,error):
    _id(zhiliao_id);_nonnegative(dst_level);_nonnegative(levelup_timestamp);_i32(error)
    return response(ZHILIAO_LEVELUP_RSP,struct.pack('>iiii',error,dst_level,zhiliao_id,levelup_timestamp))


def build_qls_toggle_response(enabled,timestamp,*,error):
    _flag(enabled);_nonnegative(timestamp);_i32(error)
    return response(QLS_RESURRECTION_TOGGLE_RSP,struct.pack('>iii',error,enabled,timestamp))


def build_zhuhun_response(enabled,*,error):
    _flag(enabled);_i32(error)
    return response(ZHUHUN_ENABLE_RSP,struct.pack('>iB',error,enabled))
