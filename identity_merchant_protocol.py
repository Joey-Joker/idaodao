"""Original ShangGu80EB..80F4 codecs, without market/payment policy.

Fixed three buy counts and fixed three sale sub-arrays are NOT nine goods.
Field names retain original decoder terminology where business meaning is open.
"""
import struct
from skill_protocol import request_body,response
REQUESTS=frozenset((0x80eb,0x80ed,0x80ef,0x80f1,0x80f3))
def _i(*v):
    if any(type(x)is not int or not -(2**31)<=x<2**31 for x in v):raise ValueError('merchant I32')
    return struct.pack('>'+'i'*len(v),*v)
def _l(v):
    if type(v)is not int or not -(2**63)<=v<2**63:raise ValueError('merchant I64')
    return struct.pack('>q',v)
def _q(v):
    if type(v)is not int or not 0<=v<2**64:raise ValueError('merchant U64')
    return struct.pack('>Q',v)
def _count(rows,max_count):
    if type(rows)not in(list,tuple)or len(rows)>max_count:raise ValueError('merchant original count')
    return _i(len(rows))

def _rank(row):
    # The original2D46DE9/2D46E75 consumers compare these fields directly
    # with0/1/2. They are not map IDs or one-based Flash icon frames.
    if any(type(row.get(k))is not int or row[k]not in range(3)for k in('item_type','city_id')):
        raise ValueError('merchant original zero-based commodity/city enum')
    return _i(row['item_type'],row['city_id'])
def sale_row(counts):return _count(counts,3)+_i(*counts)

def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('merchant owner')
    if mid==0x80eb:
        if len(body)!=12:raise ValueError('merchant fixed3 buy fields')
        return dict(mid=mid,action='merchant_buy',counts=list(struct.unpack('>3i',body)))
    if mid==0x80ed:
        rows=[];offset=0
        for _ in range(3):
            if len(body)<offset+4:raise ValueError('merchant sale count field')
            count=struct.unpack_from('>i',body,offset)[0];offset+=4
            if not 0<=count<=3 or len(body)<offset+count*4:raise ValueError('merchant native sale bound')
            rows.append(list(struct.unpack_from('>'+'i'*count,body,offset)));offset+=count*4
        if offset!=len(body):raise ValueError('merchant sale trailing')
        return dict(mid=mid,action='merchant_sell',rows=rows)
    if len(body)!=4:raise ValueError('merchant scalar request')
    value=struct.unpack('>i',body)[0]
    if mid==0x80f1:return dict(mid=mid,action='merchant_xiashang',plane_id=value)
    return dict(mid=mid,action='merchant_query'if mid==0x80ef else'merchant_current_prices',reserved=value)

def result(mid,error=0):
    if mid not in(0x80ec,0x80ee,0x80f2):raise ValueError('merchant result opcode')
    return response(mid,_i(error))

def basic_info(row):
    items=row['items']
    data=_i(row['has_xing_xia_count'],row['latest_xing_xia_time'])+_l(row['sys_buy_money_cost'])
    data+=_i(row['latest_sys_buy_time'],row['avg_gongli'],row['avg_gongli_status'],row['latest_update_avg_gongli_time'])
    data+=_count(items,3)
    for r in items:data+=_i(r['count'],r['expire_time'])
    return data+_i(row['cached_sys_practice_count'],row['cached_sys_practice_time'])

def trade_info(actor,row,settlement):
    data=_q(actor)+_i(row['avg_gongli_status'])+_l(row['total_cost_money'])+_count(row['cities'],3)
    for counts in row['cities']:data+=sale_row(counts)
    data+=_i(row['update_time'])
    return data+_l(settlement['sell_total_money'])+_i(settlement['extra_reward_count'],settlement['time'])

def snapshot(actor,*,extra_item_price,last_ranks,basic,trade,settlement):
    data=_l(extra_item_price)+_count(last_ranks,9)
    for r in last_ranks:data+=_rank(r)
    data+=basic_info(basic)+trade_info(actor,trade,settlement)
    return response(0x80f0,data)

def current_prices(rows,update_time,error=0):
    data=_i(error)+_count(rows,9)
    for r in rows:
        if type(r.get('place_count'))is not int or r['place_count']<0:raise ValueError('merchant negative placement count')
        data+=_rank(r)+_i(r['place_count'])
    return response(0x80f4,data+_i(update_time))

def failure(command,error):
    if type(error)is not int or error>=0:raise ValueError('merchant negative failure required')
    if command['mid']==0x80f3:return current_prices([],0,error)
    target={0x80eb:0x80ec,0x80ed:0x80ee,0x80f1:0x80f2}.get(command['mid'])
    if target is None:raise ValueError('merchant full-query has no error field')
    return result(target,error)
