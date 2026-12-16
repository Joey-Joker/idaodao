"""琅纹高级原消息；仅纯codec，不访问客户端或存档。

原435A/C及8AC3/5/7/9 decoder，证据位于static/equipment_growth。
435C复用9B结构的第二个i32在目标行表示目标琅纹ID，材料行表示数量。
"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset((0x435a,0x435c,0x8ac3,0x8ac5,0x8ac7,0x8ac9))


def decode_request(mid,raw,actor):
    if mid not in REQUESTS:return None
    if len(raw)<28 or int.from_bytes(raw[16:24],'big')!=actor:raise ValueError('Foreign Langwen request')
    body=request_body(mid,raw);cursor=0
    def take(fmt):
        nonlocal cursor
        size=struct.calcsize('>'+fmt)
        if len(body)-cursor<size:raise ValueError('Truncated advanced Langwen request')
        values=struct.unpack_from('>'+fmt,body,cursor);cursor+=size;return values
    def string():
        nonlocal cursor
        length,=take('I')
        if not 1<=length<=64 or len(body)-cursor<length:raise ValueError('Langwen scheme name length')
        value=body[cursor:cursor+length];cursor+=length
        if value[-1]!=0 or b'\0'in value[:-1]:raise ValueError('Langwen scheme name terminator')
        return value[:-1].decode('utf8')
    def costs(maximum):
        count,=take('i')
        if not 0<=count<=maximum:raise ValueError('Langwen advanced material count')
        return [dict(zip(('position','count','in_bag'),take('iiB')))for _ in range(count)]
    if mid==0x435a:command=dict(action='langwen_smelt',costs=costs(32))
    elif mid==0x435c:
        kind,=take('i');position,target_id,in_bag=take('iiB')
        command=dict(action='langwen_swap',type=kind,target=dict(position=position,id=target_id,in_bag=in_bag),costs=costs(16))
    elif mid in(0x8ac3,0x8ac7):
        index,=take('i');command=dict(action='langwen_scheme_switch'if mid==0x8ac3 else'langwen_scheme_delete',index=index)
    elif mid==0x8ac5:
        name=string();copy_from,=take('i');command=dict(action='langwen_scheme_create',name=name,copy_from=copy_from)
    else:
        index,=take('i');command=dict(action='langwen_scheme_rename',index=index,name=string())
    if cursor!=len(body):raise ValueError('Trailing advanced Langwen request')
    return command


def scheme_response(action,*,index=0,name='',ret=0):
    if action=='langwen_scheme_switch':return response(0x8ac4,struct.pack('>ii',ret,index))
    if action=='langwen_scheme_delete':return response(0x8ac8,struct.pack('>i',ret))
    text=name.encode('utf8')+b'\0'
    # Original shared reply leaf3B59350 has32B field, unlike64B request/data.
    if len(text)>32 or b'\0'in text[:-1]:raise ValueError('Langwen scheme reply name length')
    mid={'langwen_scheme_create':0x8ac6,'langwen_scheme_rename':0x8aca}[action]
    return response(mid,struct.pack('>iiI',ret,index,len(text))+text)


def swap_response(kind,target,target_id,source_id,ret=0):
    return response(0x435d,struct.pack('>iiiiBii',ret,kind,target['position'],target_id,target['in_bag'],target_id,source_id))


def smelt_response(ret=0):
    # Original3B78970→3B1C3A0 empty reward view is34B. Actual item delivery and
    # wallet synchronization remain the same owning Store transaction.
    return response(0x435b,struct.pack('>i',ret)+bytes(34))
