"""原45DB升级成本列表、装配请求及45E2部位快照；397D/397E/397F编解码。"""
import struct
from native_items import response

REQUESTS=frozenset((0x4342,0x4344,0x4346,0x4377,0x4379,0x437b,0x45db,0x45dd,0x45e1,0x45e3))


def decode_request(inner,actor):
    if len(inner)<28:raise ValueError('Affix request header')
    size,mid=struct.unpack_from('>II',inner)
    if mid not in REQUESTS:return None
    if size!=len(inner)or int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=mid:
        raise ValueError('Affix request identity or length')
    body=inner[28:]
    if mid in(0x4377,0x4379):return decode_repeated_request(mid,body)
    if mid==0x4342:
        if len(body)!=3:raise ValueError('Affix refine length')
        bag,position=struct.unpack('>BH',body)
        return dict(action='refine',bag=bag,position=position)
    if mid==0x4344:
        if len(body)!=4 or body[3]not in(0,1):raise ValueError('Affix confirm length or operation')
        bag,position,operation=struct.unpack('>BHB',body)
        return dict(action='confirm_refine',bag=bag,position=position,replace=bool(operation))
    if mid in(0x4346,0x437b):
        if len(body)!=4:raise ValueError('Affix luck query length')
        return dict(action='query_luck'if mid==0x4346 else'query_repeated',reserved=struct.unpack('>i',body)[0])
    if mid==0x45e1:
        if len(body)!=1:raise ValueError('Affix query length')
        return dict(action='query',reserved=body[0])
    if mid==0x45db:
        if len(body)<12:raise ValueError('Affix upgrade header')
        bag,position,count=struct.unpack_from('>iii',body)
        if not 0<=count<=20 or len(body)!=12+8*count:raise ValueError('Affix upgrade donor count or length')
        donors=[dict(position=slot,count=amount)for slot,amount in struct.iter_unpack('>ii',body[12:])]
        if len({r['position']for r in donors})!=count or any(not 1<=r['count']<=65535 for r in donors):
            raise ValueError('Affix upgrade duplicate donor or quantity')
        return dict(action='upgrade',bag=bag,position=position,donors=donors)
    if mid==0x45dd:
        if len(body)!=16:raise ValueError('Affix load length')
        bag,position,equip,slot=struct.unpack('>iiii',body)
        return dict(action='load',bag=bag,position=position,equip=equip,slot=slot)
    if len(body)!=8:raise ValueError('Affix unload length')
    equip,slot=struct.unpack('>ii',body)
    return dict(action='unload',equip=equip,slot=slot)


def info(rows,*,error=0,reset_reward=False,is_clear=False):
    if not 0<=len(rows)<=51:raise ValueError('Affix equipment count')
    body=struct.pack('>ii',error,len(rows));positions=set()
    for equip,items in rows:
        if type(equip)is not int or not 0<=equip<=50 or equip in positions or not 0<=len(items)<=3:
            raise ValueError('Affix equipment position or slot count')
        if any(type(tid)is not int or not 0<=tid<2**31 for tid in items):raise ValueError('Affix item template')
        positions.add(equip);body+=struct.pack('>ii',equip,len(items))+struct.pack('>'+'i'*len(items),*items)
    return response(0x45e2,body+bytes((int(reset_reward),int(is_clear))))


def result(action,error=0):
    return response({'load':0x45de,'unload':0x45e4}[action],struct.pack('>i',error))


def upgrade_result(bag,position,error=0):return response(0x45dc,struct.pack('>iii',bag,position,error))


def luck_wire(luck):
    values=[0]*100
    for key,value in luck.items():
        priority,level=map(int,key.split(':'));index=priority*20+level
        if not 0<=priority<5 or not 0<=level<20 or type(value)is not int or not 0<=value<2**31:
            raise ValueError('Original five-by-twenty affix luck array bounds')
        values[index]=value
    return struct.pack('>100i',*values)


def luck_result(luck):return response(0x4347,luck_wire(luck))
def refine_result(target,guid,luck,*,error=0):return response(0x4343,struct.pack('>iiQ',error,target,guid)+luck_wire(luck))
def confirm_result(replace,error=0):return response(0x4345,struct.pack('>iB',error,int(replace)))


def empty_repeated_result():
    #3C15350: count0 means both10-entry arrays have zero wire elements.
    #3C16450 then writes sourceGUID and target(u8 container,u16 position).
    return repeated_saved_result([],0,0,0)


def decode_repeated_request(mid,body):
    if mid==0x4377:
        if len(body)!=15:raise ValueError('Affix repeated refine length')
        bag,position,guid,count=struct.unpack('>BHQi',body)
        if not 1<=count<=10:raise ValueError('Affix repeated refine count')
        return dict(action='repeated_refine',bag=bag,position=position,guid=guid,count=count)
    if mid==0x4379:
        if len(body)!=16 or body[-1]not in(0,1):raise ValueError('Affix repeated operation length or flag')
        bag,position,guid,index,operation=struct.unpack('>BHQiB',body)
        return dict(action='confirm_repeated',bag=bag,position=position,guid=guid,index=index,replace=bool(operation))
    raise ValueError('Affix repeated request message')


def repeated_rows_wire(rows):
    #3C15350/3C15520: parallel count-limited arrays attr_id and item_tid.
    if not 0<=len(rows)<=10:raise ValueError('Affix repeated result count')
    values=[r['attribute_id']for r in rows]+[r['template_id']for r in rows]
    if any(type(v)is not int or not 0<=v<2**31 for v in values):raise ValueError('Affix repeated result identifiers')
    return struct.pack('>i',len(rows))+struct.pack('>'+'i'*len(values),*values)


def repeated_refine_result(rows,guid,bag,position,luck,*,error=0):
    return response(0x4378,struct.pack('>iBHQ',error,bag,position,guid)+repeated_rows_wire(rows)+luck_wire(luck))


def repeated_operation_result(rows,guid,bag,position,replace,attribute_id=0,template_id=0,*,error=0):
    return response(0x437a,struct.pack('>iBHQBIi',error,bag,position,guid,int(replace),attribute_id,template_id)+repeated_rows_wire(rows))


def repeated_saved_result(rows,guid,bag,position):
    return response(0x437c,repeated_rows_wire(rows)+struct.pack('>QBH',guid,bag,position))
