"""Audited PET ownership notifications only; no adoption/default stat policy.

Original record encode399F640/decode399F8D0/debug399FE80. All life, skill and
vitality values are mandatory caller inputs, never fabricated pet defaults.
"""
import struct
from native_items import response
from skill_protocol import request_body

FIELDS={'rid','type_id','name','gender','propagate_count','birth_time','life_state','status_mask',
        'max_common_skills','common_skills','max_special_skills','special_skills','vitality',
        'frozen_time','purity_value','quick_grow_count'}
VITALITY=('current','maximum','next_restore','last_update','restore_sec','restore_count')
SHOW_SKILLS = frozenset((90001, 90002))

def _i(v):
    if type(v)is not int or not -(2**31)<=v<2**31:raise ValueError('pet I32')
    return struct.pack('>i',v)
def _u(v,bits):
    if type(v)is not int or not 0<=v<2**bits:raise ValueError('pet unsigned')
    return v

def encode_record(row):
    if type(row)is not dict or set(row)!=FIELDS:raise ValueError('complete original pet record required')
    name=row['name']
    if type(name)is not str or '\0'in name:raise ValueError('pet name')
    name=name.encode('utf8')+b'\0'
    if not 1<=len(name)<=32:raise ValueError('native pet name32 limit')
    if row['gender']not in(0,1)or type(row['gender'])is not int:raise ValueError('native PET_GENDER male0/female1')
    out=struct.pack('>QiI',_u(row['rid'],64),row['type_id'],len(name))+name+struct.pack('>H',row['gender'])
    out+=b''.join(_i(row[k])for k in('propagate_count','birth_time','life_state'))
    out+=struct.pack('>I',_u(row['status_mask'],32))
    for maximum,entries,limit in(('max_common_skills','common_skills',8),('max_special_skills','special_skills',2)):
        items=row[entries]
        if type(items)is not list or len(items)>limit:raise ValueError('native pet skill count')
        out+=_i(row[maximum])+_i(len(items))
        for item in items:
            if type(item)is not dict or set(item)!={'skill_id','max_level'}:raise ValueError('pet skill entry')
            out+=_i(item['skill_id'])+_i(item['max_level'])
    v=row['vitality']
    if type(v)is not dict or set(v)!=set(VITALITY):raise ValueError('complete original pet vitality required')
    out+=_i(v['current'])+_i(v['maximum'])+struct.pack('>II',_u(v['next_restore'],32),_u(v['last_update'],32))+_i(v['restore_sec'])+_i(v['restore_count'])
    return out+b''.join(_i(row[k])for k in('frozen_time','purity_value','quick_grow_count'))

def pet_born(row):return response(0x48dd,b'\x03'+encode_record(row))
def pet_bag(rows):
    rows=list(rows)
    if len(rows)>200 or len({r['rid']for r in rows})!=len(rows):raise ValueError('native pet bag200/unique owner IDs')
    return response(0x48dd,b'\x01'+_i(len(rows))+b''.join(map(encode_record,rows)))

def pet_bag_reply(rows,*,error=0):
    packet=pet_bag(rows)
    return response(0x48dc,_i(error)+packet[12:])

def skill_reply(rid,skill_id,target,*,error=0):
    #39A05E0 encoder/39A0640 decoder; scalar target selector0 is QWORD.
    return response(0x48dc,_i(error)+b'\x04'+struct.pack('>QiiQ',_u(rid,64),skill_id,0,_u(target,64)))

def show_reply(rid, skill_id, position, *, error=0):
    # 399DCA0 decodes the four signed ground-target entries for union case 1.
    return response(0x48dc, struct.pack('>iBQii4i', error, 4, _u(rid,64), skill_id, 1, *position))


def show_notice(actor, pet, skill_id, position):
    # 39A1290: actor, template array, name array, skill and ground union1.
    name = pet['name'].encode('utf8') + bytes(1)
    if '\0' in pet['name'] or not 1 <= len(name) <= 32:
        raise ValueError('native pet show name32 limit')
    return response(0x48dd, b'\x06' + struct.pack('>Qi', _u(actor,64), 1)
                    + _i(pet['type_id']) + struct.pack('>I', len(name)) + name
                    + _i(skill_id) + _i(1) + b''.join(_i(value) for value in position))


def learn_reply(rid, skill_id, *, error=0):
    return response(0x48dc, struct.pack('>iBQi', error, 3, _u(rid, 64), skill_id))

def status_reply(rid,status_type,flag,*,error=0):
    if type(flag)is not bool:raise ValueError('pet status flag')
    return response(0x48dc,_i(error)+b'\x09'+struct.pack('>QiB',_u(rid,64),status_type,int(flag)))


def prop_reply(*,error=0):
    #39A36A0→39A0950 case6 writes a one-byte null union after error/tag.
    #39A39B0→39A0AA0 requires it; a five-byte body is truncated.
    return response(0x48dc,_i(error)+b'\x06\x00')


def prop_outputs(outputs):
    #39A23C0 /39A2450: original stPropagate_output, cage items, not pets.
    if type(outputs)not in(list,tuple)or not 0<=len(outputs)<=2:raise ValueError('original pet propagation output count')
    body=b'\x08'+_i(len(outputs))
    for row in outputs:
        if type(row)is not dict or set(row)!={'item_id','purity_value'}:raise ValueError('original pet propagation output fields')
        if not 0<row['item_id']<2**31 or not 0<=row['purity_value']<2**31:raise ValueError('pet propagation output bounds')
        body+=_i(row['item_id'])+_i(row['purity_value'])
    return response(0x48dd,body)

def vitality_notify(rid,v):
    body=struct.pack('>Q',_u(rid,64))+_i(v['current'])+_i(v['maximum'])+struct.pack('>II',_u(v['next_restore'],32),_u(v['last_update'],32))+_i(v['restore_sec'])+_i(v['restore_count'])
    return response(0x48dd,b'\x0c'+body)

def decode_request(inner,owner):
    body=request_body(0x48db,inner)
    if int.from_bytes(inner[16:24],'big')!=owner:raise ValueError('pet owner')
    if not body:raise ValueError('pet union tag missing')
    if body[0]==1:
        if len(body)!=5:raise ValueError('pet getbag request length')
        return dict(action='get_pet_bag',reserved=struct.unpack_from('>i',body,1)[0])
    if body[0] == 3:
        if len(body) != 13:
            raise ValueError('original pet skill learn request length')
        rid, skill = struct.unpack_from('>Qi', body, 1)
        return dict(action='learn_skill', rid=rid, skill_id=skill)
    if body[0]==9:
        if len(body)!=14:raise ValueError('pet status request length')
        rid,status,flag=struct.unpack_from('>QiB',body,1)
        if flag not in(0,1):raise ValueError('pet status boolean')
        return dict(action='set_pet_status',rid=rid,status_type=status,set_flag=flag)
    if body[0]==6:
        if len(body)!=17:raise ValueError('original self pet propagation request length')
        male,female=struct.unpack_from('>QQ',body,1)
        return dict(action='propagate_pets',male_rid=male,female_rid=female)
    if body[0]==4:
        if len(body)<13:raise ValueError('pet skill request prefix')
        count=struct.unpack_from('>i',body,1)[0]
        if count!=1:raise ValueError('offline pet follow requires exactly one pet')
        if len(body)<25:raise ValueError('pet skill request body')
        rid,fashion,skill,target_type=struct.unpack_from('>Qiii',body,5)
        if skill in SHOW_SKILLS and target_type==1:
            if len(body)!=41:raise ValueError('original pet show ground target length')
            return dict(action='show_pet',rid=rid,skill_id=skill,
                        position=list(struct.unpack_from('>4i',body,25)))
        if fashion!=0 or target_type!=0 or len(body)!=33:raise ValueError('offline pet follow requires no fashion/actor target union0')
        return dict(action='use_pet_skill',rid=rid,skill_id=skill,target=int.from_bytes(body[25:33],'big'))
    raise ValueError('pet action not audited for offline ownership subset')
