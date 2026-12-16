"""天心铸原生叶协议；只编码已由原指令证实的字段。"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset((0x434e,0x4350,0x4352))

def decode_request(mid,raw,actor):
    if mid not in REQUESTS:return None
    if len(raw)<28 or int.from_bytes(raw[16:24],'big')!=actor:raise ValueError('Foreign Fumo request')
    body=request_body(mid,raw)
    if mid==0x4352:
        if len(body)!=8:raise ValueError('Fumo learning request length')
        container,position=struct.unpack('>ii',body)
        if not 0<=container<=255 or not 0<=position<=65535:raise ValueError('Fumo book position')
        return dict(action='fumo_learn',container=container,position=position)
    if len(body)!=(4 if mid==0x434e else 6):raise ValueError('Fumo operation request length')
    container,position,subposition=struct.unpack('>BHB',body[:4])
    if subposition not in (0,1):raise ValueError('Fumo subposition')
    command=dict(action='fumo_reset'if mid==0x434e else'fumo_confirm',container=container,position=position,subposition=subposition)
    if mid==0x4350:
        operation,plan=struct.unpack('>BB',body[4:])
        if operation not in (0,1)or plan>=10:raise ValueError('Fumo replacement operation or plan')
        command.update(operation=operation,plan=plan)
    return command

def operation_response(command,ret=0):
    target=struct.pack('>BHB',command['container'],command['position'],command['subposition'])
    if command['action']=='fumo_reset':return response(0x434f,target+struct.pack('>i',ret))
    if command['action']=='fumo_confirm':return response(0x4351,target+struct.pack('>Bi',command['operation'],ret))
    raise ValueError('Unknown Fumo response operation')

def _learned(rows):
    if type(rows)is not list or len(rows)>64:raise ValueError('Fumo learned row count')
    body=struct.pack('>i',len(rows));seen=set()
    for row in rows:
        if not isinstance(row,(list,tuple))or len(row)!=3 or any(type(v)is not int for v in row):raise ValueError('Fumo learned integer row')
        slot,equip_type,level=row
        if not 0<=slot<13 or equip_type not in (1,2)or not 1<=level<=3:raise ValueError('Fumo learned row')
        if (slot,equip_type)in seen:raise ValueError('Duplicate Fumo learned row')
        seen.add((slot,equip_type));body+=struct.pack('>iBi',slot,equip_type,level)
    return body

def learned_notification(rows):return response(0x4355,_learned(rows))

def full_info(rows,applied_id=0,acc_effect_id=0):
    # 原3AD7130：学会行 + iAcc_effect_id + bApplied_id + bSpare_num。
    # 本模块尚未实现方案命名；0个名字是原codec允许的真实空集合。
    if not 0<=applied_id<10:raise ValueError('Fumo applied plan')
    return response(0x4354,_learned(rows)+struct.pack('>iBB',acc_effect_id,applied_id,0))

def full_info_pod(rows,applied_id=0,acc_effect_id=0):
    """原3AD7130解码后的0x38A字节POD，供同进程既有桥使用，不执行写入。"""
    full_info(rows,applied_id,acc_effect_id)
    out=bytearray(0x38a);struct.pack_into('<i',out,0,len(rows))
    for index,row in enumerate(rows):struct.pack_into('<iBi',out,4+index*9,*row)
    struct.pack_into('<iBB',out,0x244,acc_effect_id,applied_id,0)
    return bytes(out)

def fumo_pod(plans):
    """原39194B0解码后的0x487字节POD；所有未使用数组字节为0。"""
    from longzhu_protocol import fumo
    fumo(plans)
    out=bytearray(0x487);out[0]=len(plans)
    for domain,plan in enumerate(plans):
        base=1+domain*0x243;out[base]=len(plan)
        for subposition,sub in enumerate(plan):
            offset=base+1+subposition*0x121;sets=sub.get('sets',[]);spares=sub.get('spares',[])
            struct.pack_into('<ii',out,offset,sub.get('level',0),len(sets))
            for index,row in enumerate(sets):struct.pack_into('<5i',out,offset+8+20*index,*row)
            out[offset+0xd0]=len(spares)
            for index,row in enumerate(spares):struct.pack_into('<2i',out,offset+0xd1+8*index,*row)
    return bytes(out)

def slot_array_pod(slots):
    """原1C4D490接收的count+13个Fumo leaf，不是1998的4DC slot数组。"""
    if type(slots)is not list or len(slots)!=13:raise ValueError('Fumo UI requires thirteen shared slots')
    return b'\x0d'+b''.join(fumo_pod(row.get('fumo',[]))for row in slots)
