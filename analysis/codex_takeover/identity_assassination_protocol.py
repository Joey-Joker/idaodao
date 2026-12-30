"""Exact original ASN4846..485E wire helpers, without gameplay acceptance.

3CE90C0 ->3C3F980 ->3C3EFD0; decoder table3C3F1A8/debug3C3F8E0.
4856 has three fixed position slots even when its reported count is zero.
"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset(range(0x4846,0x484C))
MAX_FILTERS=4
MAX_PAGE=10
MAX_ACCEPTED=3

def _i(n):
    if type(n)is not int or not -(1<<31)<=n<(1<<31):raise ValueError('ASN I32')
    return n
def _q(n):
    if type(n)is not int or not 0<=n<(1<<64):raise ValueError('ASN U64')
    return n
def _b(n):
    if type(n)is not int or not 0<=n<=255:raise ValueError('ASN U8')
    return n
def _s(text,maximum):
    if type(text)is not str:raise ValueError('ASN string')
    raw=text.encode('utf-8')
    if b'\0'in raw or len(raw)+1>maximum:raise ValueError('ASN bounded C string')
    return struct.pack('>I',len(raw)+1)+raw+b'\0'

def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('ASN owner mismatch')
    if mid==0x4846:
        if len(body)<17:raise ValueError('ASN short list request')
        start,size,count=struct.unpack_from('>iii',body)
        if not 0<=count<=MAX_FILTERS:raise ValueError('ASN filter count')
        rows=[];offset=12
        for _ in range(count):
            if len(body)<offset+4:raise ValueError('ASN short filter')
            kind=struct.unpack_from('>i',body,offset)[0];offset+=4;row={'type':kind}
            if kind==1:
                if len(body)<=offset:raise ValueError('ASN filter1 byte')
                row['value']=body[offset];offset+=1
            rows.append(row)
        if len(body)!=offset+5:raise ValueError('ASN list request trailing')
        order,desc=struct.unpack_from('>iB',body,offset)
        return dict(mid=mid,action='asn_list',start=start,size=size,filters=rows,order_key=order,descending=desc)
    if mid==0x4847:
        if len(body)<31:raise ValueError('ASN short post')
        rid,custom=struct.unpack_from('>QB',body);n=struct.unpack_from('>I',body,9)[0]
        if not 1<=n<=128 or len(body)!=30+n or body[13+n-1]!=0 or b'\0'in body[13:13+n-1]:raise ValueError('ASN post C string/trailing')
        reward,anonymous,npc=struct.unpack_from('>QBQ',body,13+n)
        return dict(mid=mid,action='asn_post',object_rid=rid,custom_info_id=custom,
            custom_info=body[13:13+n-1].decode('utf-8','strict'),reward_money=reward,anonymous=anonymous,npc_rid=npc)
    if mid==0x4848:
        if len(body)!=24:raise ValueError('ASN accept size')
        serial,fee,npc=struct.unpack('>QQQ',body)
        return dict(mid=mid,action='asn_accept',serial=serial,fee=fee,npc_rid=npc)
    if mid in(0x4849,0x484A):
        if len(body)!=8:raise ValueError('ASN single RID size')
        return dict(mid=mid,action='asn_begin'if mid==0x4849 else'asn_giveup',
            **{'target_rid'if mid==0x4849 else'serial':struct.unpack('>Q',body)[0]})
    if len(body)!=4:raise ValueError('ASN mine-list size')
    return dict(mid=mid,action='asn_mine_list',reserved=struct.unpack('>i',body)[0])

def result(mid,serial,error=0):
    if mid not in(0x4850,0x4851,0x4852,0x4853):raise ValueError('ASN result opcode')
    return response(mid,struct.pack('>Qi',_q(serial),_i(error)))

def list_row(row):
    prefix=struct.pack('>QQi',_q(row['serial']),_q(row['object_rid']),_i(row['object_level']))
    tail=struct.pack('>BiiQQiBBii',_b(row['online']),_i(row['object_map']),_i(row['failure_count']),
        _q(row['reward_money']),_q(row['fee']),_i(row['due_date']),_b(row['is_open']),_b(row['is_mine']),_i(row['status']),_i(row['next_accept']))
    return prefix+_s(row['object_name'],32)+tail

def reward_list(start,total,rows):
    rows=list(rows)
    if not 0<=len(rows)<=MAX_PAGE:raise ValueError('ASN page bound')
    return response(0x484F,struct.pack('>iii',_i(start),len(rows),_i(total))+b''.join(list_row(r)for r in rows))

def accepted_row(row):
    return struct.pack('>QQiiiiQiBQi',_q(row['serial']),_q(row['object_rid']),_i(row['object_map']),
        _i(row['map_x']),_i(row['map_y']),_i(row['map_index']),_q(row['object_map_rid']),
        _i(row['object_level']),_b(row['online']),_q(row['reward_money']),_i(row['left_secs']))

def accepted_sync(rows):
    rows=list(rows)
    if len(rows)>MAX_ACCEPTED:raise ValueError('ASN accepted count')
    return response(0x4859,struct.pack('>i',len(rows))+b''.join(accepted_row(r)for r in rows))

def accepted_add(row):return response(0x485A,accepted_row(row))
def removed(serial,reason):return response(0x485B,struct.pack('>Qi',_q(serial),_i(reason)))
def fight_finish(serial,result):return response(0x4855,struct.pack('>Qi',_q(serial),_i(result)))
def accept_cd(overdue_time):return response(0x485D,struct.pack('>Q',_q(overdue_time)))
def mine_list_empty():return response(0x4857,bytes(4))
def fight_begin_notify(assassin_rid):return response(0x4854,struct.pack('>Q',_q(assassin_rid)))

def target_positions(rows):
    rows=list(rows)
    if len(rows)>3:raise ValueError('ASN fixed3 positions')
    body=struct.pack('>i',len(rows))
    for row in rows:
        body+=struct.pack('>QQiiiB',_q(row['serial']),_q(row['target_rid']),*(_i(row[k])for k in('x','y','z')),_b(row['layer']))
    body+=bytes((3-len(rows))*29)
    return response(0x4856,body)

def failure(command,error):
    if _i(error)>=0:raise ValueError('ASN negative failure required')
    action=command['action']
    if action=='asn_post':return result(0x4850,0,error)
    if action=='asn_accept':return result(0x4851,command['serial'],error)
    if action=='asn_begin':return result(0x4853,command['target_rid'],error)
    if action=='asn_giveup':return result(0x4852,command['serial'],error)
    raise ValueError('ASN query has no scalar failure response')
