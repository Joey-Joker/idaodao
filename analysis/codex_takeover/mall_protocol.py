"""Current native STORE protocol, recovered from 3a5a*/3a60* codecs."""
import struct
from native_items import response

def build_account_info(balance,consume=0,error=0):
    if type(balance) is not int or not 0<=balance<=0xffffffff:raise ValueError('balance')
    if type(consume) is not int or not 0<=consume<2**64:raise ValueError('consume')
    return response(0x3a68,struct.pack('>iIQ',error,balance,consume))

def build_first_buy_info(consumed_ids):
    """3A71原64字节位图，无错误码前缀；343C190按ID低位在前读取。"""
    bits=bytearray(64)
    for first_id in consumed_ids:
        if type(first_id)is not int or not 0<=first_id<512:raise ValueError('first-buy id')
        bits[first_id//8]|=1<<(first_id%8)
    return response(0x3a71,bytes(bits))

def build_consume_info(consume=0,score_rate=1,error=0):
    """3A73: absolute cumulative consumption and native score exchange rate.

    3A5A430 names error/u64 consume/i32 rate; 19D8DC0 caches the latter two.
    Native StoreData constructor343BF60 initializes rate1.
    """
    if type(consume) is not int or not 0<=consume<2**64:raise ValueError('consume')
    if type(score_rate) is not int or not 1<=score_rate<2**31:raise ValueError('score rate')
    return response(0x3a73,struct.pack('>iQi',error,consume,score_rate))

def build_salegift_info(gift_id=0,gift_amount=0,amount=0,error=0):
    """3A75: no active sale gift is the valid 0/0/0 state.

    3A5E050 debug / 3A5DF70 decoder: error,i32 giftID,i64 giftAmount,i64 amount.
    3A74's four request bytes are unused/dummy; never echo them as giftID.
    """
    if type(gift_id) is not int or not 0<=gift_id<2**31:raise ValueError('gift id')
    if any(type(v) is not int or not 0<=v<2**63 for v in (gift_amount,amount)):raise ValueError('gift amounts')
    return response(0x3a75,struct.pack('>iiqq',error,gift_id,gift_amount,amount))

def build_empty_limit_info(error=0):
    return build_limit_info(error=error)

def build_limit_info(personal=(),server_remaining=(),accumulate_remaining=(),daojucheng=(),error=0):
    """Absolute STORE limit maps, keyed by commodity ID.

    3A5A930 wire order is server remaining, personal bought, accumulated
    remaining, Daojucheng personal bought. Bounds are 100/800/800/800.
    343BF90 caches these into StoreData+38/+10/+60, then adds Daojucheng
    counts into +10. Pass empty Daojucheng when its counts are already folded
    into personal; duplicate contributions would be added twice natively.
    """
    body=bytearray(struct.pack('>i',error))
    for rows,limit in ((server_remaining,100),(personal,800),(accumulate_remaining,800),(daojucheng,800)):
        rows=tuple(rows)
        if len(rows)>limit:raise ValueError('limit map row count')
        body.extend(struct.pack('>i',len(rows)))
        for row in rows:
            if len(row)!=2 or any(type(v) is not int or not -2**31<=v<2**31 for v in row):raise ValueError('limit map row')
            body.extend(struct.pack('>ii',*row))
    return response(0x3a6a,bytes(body))

def decode_empty_query(inner,mid,actor):
    if mid not in (0x3a67,0x3a69,0x3a72,0x3a74) or len(inner)!=32:raise ValueError('store query envelope')
    if struct.unpack_from('>II',inner)!=(32,mid) or int.from_bytes(inner[24:28],'big')!=mid or int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('store query identity')
    return struct.unpack_from('>i',inner,28)[0]

def _buy_rows(data,count,offset):
    if not 0<=count<=50 or offset+13*count>len(data):raise ValueError('commodity rows')
    return [dict(zip(('commodity_id','count','price','price_type'),struct.unpack_from('>iiiB',data,offset+13*i))) for i in range(count)]

def decode_buy_request(inner,actor):
    if len(inner)<46 or struct.unpack_from('>II',inner)!=(len(inner),0x3a6b) or int.from_bytes(inner[24:28],'big')!=0x3a6b or int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('buy envelope/identity')
    body=inner[28:];cart,count=struct.unpack_from('>Bi',body)
    rows=_buy_rows(body,count,5);offset=5+count*13
    if cart not in (0,1) or offset>=len(body):raise ValueError('buy cart/entry')
    entry=body[offset];offset+=1
    if entry not in (0,1):raise ValueError('unknown entry union')
    n=4 if entry==0 else 5
    if offset+n+8!=len(body):raise ValueError('buy trailing length')
    detail=body[offset:offset+n];offset+=n
    coupon_position,coupon_id=struct.unpack_from('>ii',body,offset)
    return dict(cart=cart,rows=rows,entry_type=entry,entry_detail=detail,
                coupon_position=coupon_position,coupon_id=coupon_id,
                client_tick=int.from_bytes(inner[12:16],'big'))

def build_buy_result(request,consume,error=0,limits=()):
    rows=request['rows'];limits=list(limits)
    if len(rows)>50 or len(limits)>50:raise ValueError('buy reply row bound')
    if not 0<=consume<2**64:raise ValueError('consume')
    entry=request['entry_type'];detail=request['entry_detail']
    if entry not in (0,1) or len(detail)!=(4 if entry==0 else 5):raise ValueError('reply entry union')
    body=struct.pack('>iBQi',error,request['cart'],consume,len(rows))
    for row in rows:body+=struct.pack('>iiiB',*(row[k] for k in ('commodity_id','count','price','price_type')))
    body+=struct.pack('>i',len(limits))+b''.join(struct.pack('>ii',*r) for r in limits)
    return response(0x3a6c,body+bytes([entry])+detail)
