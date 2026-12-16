"""洞见容器/批注原协议435E..4370，原总解码器3C1EA60。

这里只编码已恢复的页与位置字段；真实实例、费用、心法组别由事务层核验。
"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset((0x435e,0x4360,0x4362,0x4364,0x4366,0x4368,0x436a,0x436c,0x436e))


def _i32(n):
    if type(n)is not int or not -2**31<=n<2**31:raise ValueError('洞见原生整数越界')
    return n


def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('洞见请求角色不匹配')
    if mid in(0x4368,0x436a):
        head=12 if mid==0x4368 else 8
        if len(body)<head:raise ValueError('洞见推敲请求长度无效')
        values=struct.unpack_from('>'+str(head//4)+'i',body);count=values[-1]
        if not 0<=count<=16 or len(body)!=head+8*count:raise ValueError('洞见推敲成本数量或长度无效')
        fields=dict(cont_pos=values[0],cost_items=[dict(position=position,count=number)for position,number in struct.iter_unpack('>ii',body[head:])])
        if mid==0x4368:fields['attr_pos']=values[1]
        return dict(mid=mid,**fields)
    if mid==0x436c:
        if len(body)<4:raise ValueError('洞见回收请求长度无效')
        count,=struct.unpack_from('>i',body)
        if not 0<=count<=16 or len(body)!=4+3*count:raise ValueError('洞见回收请求数量或长度无效')
        return dict(mid=mid,positions=[dict(container=container,position=position)for container,position in struct.iter_unpack('>BH',body[4:])])
    formats={0x435e:('>B',('reserved',)),0x4360:('>i',('bag_pos',)),
             0x4362:('>ii',('canpian_pos','cont_pos')),0x4364:('>i',('canpian_pos',)),
             0x4366:('>iQ',('cont_pos','xiuwei')),0x436e:('>ii',('source_pos','destination_pos'))}
    fmt,names=formats[mid]
    if len(body)!=struct.calcsize(fmt):raise ValueError('洞见请求长度无效')
    return dict(mid=mid,**dict(zip(names,struct.unpack(fmt,body))))


def _page(positions):
    if type(positions)is not list or len(positions)>10:raise ValueError('洞见页批注位置数量无效')
    return bytes((len(positions),))+struct.pack('>'+str(len(positions))+'i',*map(_i32,positions))


def actor_info(pages,fail_times=0):
    if type(pages)is not list or len(pages)>10:raise ValueError('洞见页数无效')
    body=bytes((len(pages),))+b''.join(_page(page)for page in pages)+struct.pack('>i',_i32(fail_times))
    return response(0x435f,body)


def page_sync(page_index,positions):
    if type(page_index)is not int or not 0<=page_index<10:raise ValueError('洞见页索引无效')
    return response(0x4370,bytes((page_index,))+_page(positions))


def swap_in_response(bag_pos,cont_pos,error=0):
    return response(0x4361,struct.pack('>iii',*map(_i32,(bag_pos,cont_pos,error))))


def mount_response(canpian_pos,cont_pos,error=0):
    return response(0x4363,struct.pack('>iii',*map(_i32,(canpian_pos,cont_pos,error))))


def unmount_response(canpian_pos,error=0):
    return response(0x4365,struct.pack('>ii',*map(_i32,(canpian_pos,error))))


def upgrade_response(cont_pos,error=0):
    return response(0x4367,struct.pack('>ii',*map(_i32,(cont_pos,error))))


def swap_response(source_pos,source_cont,destination_pos,destination_cont,error=0):
    return response(0x436f,struct.pack('>iiiii',*map(_i32,(source_pos,source_cont,destination_pos,destination_cont,error))))


def recycle_response(positions,error=0):
    if type(positions)is not list or len(positions)>16:raise ValueError('洞见回收回复数量无效')
    body=struct.pack('>i',len(positions))
    for row in positions:
        container=row['container'];position=row['position']
        if type(container)is not int or not 0<=container<=255 or type(position)is not int or not 0<=position<=65535:raise ValueError('洞见回收回复位置无效')
        body+=struct.pack('>BH',container,position)
    return response(0x436d,body+struct.pack('>i',_i32(error)))


def sub_reset_response(cont_pos,attr_pos,error=0):
    return response(0x4369,struct.pack('>iii',*map(_i32,(cont_pos,attr_pos,error))))


def teji_reset_response(cont_pos,error=0):
    return response(0x436b,struct.pack('>ii',*map(_i32,(cont_pos,error))))
