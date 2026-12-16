"""琅纹原生4356/4358请求与回复；共享槽状态由1998完整同步。

证据：static/equipment_growth/langwen_{structs,operation_rows,ui}_native.txt。
4358的五字段操作和9字节材料行均来自原decoder及专属打印器；
原decoder被多个消息复用，不能采用相邻消息的打印器字段名。
"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset((0x4356,0x4358,0x8ac1))
OP_FIELDS=('type','slot','position','id','source_id')


def decode_request(mid,raw,actor):
    if mid not in REQUESTS:return None
    if len(raw)<28 or int.from_bytes(raw[16:24],'big')!=actor:
        raise ValueError('Foreign Langwen request')
    body=request_body(mid,raw)
    if mid==0x8ac1:
        if len(body)!=4:raise ValueError('Langwen data request length')
        value,=struct.unpack('>i',body)
        return dict(action='langwen_info',value=value)
    if mid==0x4356:
        if len(body)!=8:raise ValueError('Langwen unlock request length')
        slot,position=struct.unpack('>ii',body)
        return dict(action='langwen_unlock',slot=slot,position=position)
    cursor=0
    def take(fmt):
        nonlocal cursor
        size=struct.calcsize('>'+fmt)
        if len(body)-cursor<size:raise ValueError('Truncated Langwen operation')
        row=struct.unpack_from('>'+fmt,body,cursor);cursor+=size
        return row
    count,=take('i')
    if not 0<=count<=8:raise ValueError('Langwen operation count')
    operations=[dict(zip(OP_FIELDS,take('iiiii')))for _ in range(count)]
    count,=take('i')
    if not 0<=count<=16:raise ValueError('Langwen cost count')
    costs=[]
    for _ in range(count):
        position,amount,in_bag=take('iiB')
        costs.append(dict(position=position,count=amount,in_bag=in_bag))
    if cursor!=len(body):raise ValueError('Trailing Langwen operation data')
    return dict(action='langwen_operation',operations=operations,costs=costs)


def unlock_response(slot,position,ret=0):
    return response(0x4357,struct.pack('>iii',ret,slot,position))


def operation_response(operations,ret=0):
    if not 0<=len(operations)<=8:raise ValueError('Langwen reply operation count')
    body=struct.pack('>ii',ret,len(operations))
    body+=b''.join(struct.pack('>iiiii',*[row[k]for k in OP_FIELDS])for row in operations)
    return response(0x4359,body)


def data(bag,schemes,selected):
    """8AC2原完整管理库存和最多五套方案，无iRet前缀。

    原union3CD5DC0→3B37F00；方案3B37B00，逐槽39197A0。
    名称线长包含末尾NUL，最大64B；每方案最多13槽，每槽最多8对。
    """
    if len(bag)>256 or not 0<=len(schemes)<=5:raise ValueError('Langwen data count')
    body=struct.pack('>i',len(bag))
    body+=b''.join(struct.pack('>ii',item,count)for item,count in bag)
    body+=struct.pack('>i',len(schemes))
    for scheme in schemes:
        name=scheme['name'].encode('utf8')+b'\0'
        if len(name)>64 or b'\0'in name[:-1]:raise ValueError('Langwen scheme name')
        rows=scheme['slots']
        if len(rows)>13:raise ValueError('Langwen scheme slot count')
        body+=struct.pack('>i',len(name))+name+struct.pack('>i',len(rows))
        for row in rows:
            if len(row)>8:raise ValueError('Langwen scheme socket count')
            body+=bytes([len(row)])+b''.join(struct.pack('>ii',position,tid)for position,tid in row)
    return response(0x8ac2,body+struct.pack('>i',selected))
