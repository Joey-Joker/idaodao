"""神池问影原生 SSR 协议；布局证据见 static/fitting_lottery。"""
import struct
from native_items import response

INFO_REQ,INFO_RSP=0x68b0,0x68b1
DRAW_REQ,DRAW_RSP=0x68b2,0x68b3
REWARD_REQ,REWARD_RSP=0x68b4,0x68b5


def decode_request(inner,actor):
    if len(inner)<28:raise ValueError('SSR request envelope')
    size,mid=struct.unpack_from('>II',inner)
    fields={INFO_REQ:1,DRAW_REQ:3,REWARD_REQ:1}
    if (mid not in fields or size!=len(inner) or len(inner)!=28+4*fields[mid]
        or int.from_bytes(inner[16:24],'big')!=actor
        or int.from_bytes(inner[24:28],'big')!=mid):
        raise ValueError('SSR request identity or length')
    return mid,struct.unpack_from('>'+fields[mid]*'i',inner,28)


def build_info(pools=(),draw_records=(),lucky_records=(),error=0):
    """pool: id,op_cnt,qmax,guarantee[5],groups,group_records,special,extra。

    group_records 为 (group_id,op_cnt,get_num)；draw_records 为
    (id,last_update,daily,weekly,monthly,free_num)；lucky_records 为
    (lucky_draw_id,reward_draw_count)。
    """
    if len(pools)>32 or len(draw_records)>256 or len(lucky_records)>32:
        raise ValueError('SSR info native count limit')
    body=bytearray(struct.pack('>ii',error,len(pools)))
    for pool_id,op_cnt,qmax,guarantee,groups,records,special,extra in pools:
        if len(guarantee)!=5 or len(groups)>128 or len(records)>128:
            raise ValueError('SSR pool native array limit')
        body.extend(struct.pack('>8i',pool_id,op_cnt,qmax,*guarantee))
        body.extend(struct.pack('>i',len(groups)))
        for group in groups:body.extend(struct.pack('>i',group))
        body.extend(struct.pack('>i',len(records)))
        for record in records:body.extend(struct.pack('>iii',*record))
        body.extend(struct.pack('>ii',special,extra))
    body.extend(struct.pack('>i',len(draw_records)))
    for record in draw_records:body.extend(struct.pack('>IIHHHi',*record))
    body.extend(struct.pack('>i',len(lucky_records)))
    for record in lucky_records:body.extend(struct.pack('>ii',*record))
    return response(INFO_RSP,bytes(body))


def build_draw(lucky_id,ssr_id,draw_num,outputs=(),error=0):
    """output: reward_id,index,first_get,group_id,quality,pool_count,type,data。

    type 0 的 data 为背包物品 GUID，type 4 为 (color1,color2)，其他类型为 None。
    """
    if len(outputs)>200:raise ValueError('SSR output native count limit')
    body=bytearray(struct.pack('>5i',error,lucky_id,ssr_id,draw_num,len(outputs)))
    for reward_id,index,first_get,group_id,quality,pool_count,kind,data in outputs:
        body.extend(struct.pack('>7i',reward_id,index,first_get,group_id,quality,pool_count,kind))
        if kind==0:body.extend(struct.pack('>Q',data))
        elif kind==4:body.extend(struct.pack('>ii',*data))
        elif data is not None:raise ValueError('SSR reward has no native union payload')
    return response(DRAW_RSP,bytes(body))


def build_reward(lucky_id,reward_draw_count,error=0):
    return response(REWARD_RSP,struct.pack('>iii',error,lucky_id,reward_draw_count))


