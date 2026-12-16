"""Original45BB..45D8 manufacturing codecs, independent of gameplay rules.

Retained decoder routes: 3CE90C0 ->39825D0 ->39811B0. Never load native code.
Unknown primitive aliases retain neutral field names until their owner is audited.
"""
import struct
from skill_protocol import request_body,response
REQUESTS=frozenset((0x45BB,0x45CF,0x45D7))
MAX_MATERIALS=32
MAX_SKILLS=24
MAX_RECIPES=1600

def _integer(n,lo=-2**31,hi=2**31-1):
    if type(n)is not int or not lo<=n<=hi:raise ValueError('Craft native scalar bounds')
    return n
def _pack(fmt,*values):
    for n in values:_integer(n)
    return struct.pack('>'+fmt,*values)
def _material(row):
    return _pack('iii',*(row[k] for k in ('bag_type','bag_slot','item_num')))

def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('Craft actor mismatch')
    if mid==0x45D7:
        if len(body)!=5:raise ValueError('Craft exchange request size')
        vitality,skill=struct.unpack('>iB',body)
        return dict(action='vitality_exchange',mid=mid,vitality=vitality,skill_type=skill)
    prefix=16 if mid==0x45BB else 8
    if len(body)<prefix:raise ValueError('Short craft request')
    if mid==0x45BB:
        npc,recipe,count=struct.unpack_from('>Qii',body)
    else:
        recipe,count=struct.unpack_from('>ii',body);npc=0
    tail=0 if mid==0x45BB else 8
    if not 0<=count<=MAX_MATERIALS or len(body)!=prefix+count*12+tail:raise ValueError('Craft material bounds/trailing bytes')
    rows=[dict(zip(('bag_type','bag_slot','item_num'),struct.unpack_from('>iii',body,prefix+i*12))) for i in range(count)]
    out=dict(action='craft' if mid==0x45BB else 'manufacture',mid=mid,recipe_id=recipe,npc=npc,materials=rows)
    if tail:out.update(zip(('catalyst_type','use_bound'),struct.unpack_from('>ii',body,len(body)-8)))
    return out

def craft_result(recipe_id,item_id,error=0):return response(0x45BC,_pack('iii',recipe_id,item_id,error))
def manufacture_result(recipe_id,error=0):return response(0x45D0,_pack('ii',recipe_id,error))
def exchange_result(error=0):return response(0x45D8,_pack('i',error))

def skill_book(rows):
    rows=list(rows)
    if len(rows)>MAX_SKILLS:raise ValueError('Craft book skill count')
    body=_pack('i',len(rows))
    for row in rows:
        ids=list(row['recipes'])
        if len(ids)>MAX_RECIPES:raise ValueError('Craft recipe count')
        for rid in ids:_integer(rid,0,65535)
        body+=_pack('iiii',row['skill_type'],row['level'],row['exp'],len(ids))+struct.pack('>'+str(len(ids))+'H',*ids)
    return response(0x45BD,body)

def proficiency(rows):
    rows=list(rows)
    if len(rows)>20:raise ValueError('Manufacturing proficiency count')
    return response(0x45D1,_pack('i',len(rows))+b''.join(_pack('iiii',*(r[k] for k in ('skill_type','level','exp','next_exp'))) for r in rows))
def luck(rows):
    rows=list(rows)
    if len(rows)>20:raise ValueError('Manufacturing luck count')
    return response(0x45D2,_pack('i',len(rows))+b''.join(_pack('ii',r['level'],r['value']) for r in rows))
def create_points(first,second):
    """3935220 has twoI32; consumer field meaning still audited separately."""
    return response(0x45D4,_pack('ii',first,second))

def failure(command,error):
    if not _integer(error):raise ValueError('Craft nonzero error required')
    if command['mid']==0x45BB:return craft_result(command['recipe_id'],0,error)
    if command['mid']==0x45CF:return manufacture_result(command['recipe_id'],error)
    if command['mid']==0x45D7:return exchange_result(error)
    raise ValueError('Unknown craft operation')
