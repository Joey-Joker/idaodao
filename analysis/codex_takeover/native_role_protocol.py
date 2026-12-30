"""Current native login/create/delete/select codecs for bounded local role records.

2EF3964660 calls ActorInfo3962570 once per role (count<=10);3033965030
uses the same ActorInfo. Existing encode_info supplies empty optional fields.
Role support/balance/persistence policy belongs to the caller, not this codec.
"""
from types import SimpleNamespace
import struct
from build_create_role_probe import Reader,cs,encode_info,validate_info
from role_appearance_protocol import read_avatar,decode_avatar,actor_avatar_span,EMPTY_AVATAR

DELETE_ROLE, RESTORE_ROLE = 0x30c, 0x311
DELETE_RESULT, DELAY_DELETE_RESULT, RESTORE_RESULT = 0x317, 0x318, 0x31b
RENAME_PRELOCK, RENAME_PRELOCK_RESULT = 0x31c, 0x31d
RENAME_CONFIRM, RENAME_CONFIRM_RESULT = 0x31e, 0x31f
SERVER_ID_INFO = 0x679D
OFFLINE_REALM = 2801


def build_server_identity():
    idc, world = divmod(OFFLINE_REALM, 100)
    body = struct.pack('>iBiiii', idc, 0, world, idc, world, 0)
    return struct.pack('>III', 12 + len(body), SERVER_ID_INFO, SERVER_ID_INFO) + body


def _int(value,low,high,label):
    if type(value) is not int or not low<=value<=high:raise ValueError('Invalid '+label)
    return value

def _name(value):
    if type(value) is not bytes or not 1<=len(value)<=31 or b'\0' in value:
        raise ValueError('Role name must contain1..31 non-NUL bytes')
    return value

def _tail(value):
    if type(value) is not bytes or len(value)!=8:raise ValueError('Login group tail must be8bytes')
    return value

def _request(inner,mid):
    if type(inner) is not bytes or len(inner)<28 or struct.unpack_from('>II',inner)!=(len(inner),mid):
        raise ValueError('Invalid request envelope')
    if struct.unpack_from('>I',inner,24)[0]!=mid:raise ValueError('Wrong request selector')
    return Reader(inner[28:])

def _response(mid,body,tail):
    return struct.pack('>III',20+len(body),mid,mid)+body+_tail(tail)

def decode_create_request(inner):
    r=_request(inner,0x2f8)
    uid=r.number('I');name=_name(r.string());model,count=r.model()
    equipment,career=r.number('i'),r.number('i');tail=r.take(8);r.end()
    return dict(uid=uid,name=name,model=model,model_count=count,equipment=equipment,career=career,tail=tail)

def decode_enter_request(inner):
    r=_request(inner,0x320)
    uid,actor=r.number('I'),r.number('Q');name=r.string();tail=r.take(8);r.end()
    return dict(uid=uid,actor_id=actor,name=name,tail=tail)

def decode_delete_request(mid,inner):
    if mid not in (DELETE_ROLE,RESTORE_ROLE):raise ValueError('Invalid role deletion selector')
    r=_request(inner,mid)
    # Returning to selection leaves the previous character in the header.
    uid,actor=r.number('I'),r.number('Q')
    if mid==DELETE_ROLE and r.take(32)!=bytes(32):raise ValueError('Unsupported offline deletion fields')
    tail=r.take(8);r.end()
    return dict(uid=uid,actor_id=actor,tail=tail)

def build_delete_response(mid,actor,tail,*,result=0,deadline=0):
    body=struct.pack('>iQ',result,actor)
    if mid in (DELAY_DELETE_RESULT,RESTORE_RESULT):body+=struct.pack('>i',deadline)
    elif mid!=DELETE_RESULT or deadline:raise ValueError('Invalid role deletion response')
    return _response(mid,body,tail)

def decode_logout_request(inner):
    r=_request(inner,0x2dd)
    uid,reason=r.number('I'),r.number('I')
    tail=r.take(8);r.end()
    if tail!=bytes(8) or reason not in (2,4):raise ValueError('Invalid native logout fields')
    return dict(uid=uid,reason=reason,actor_id=struct.unpack_from('>Q',inner,16)[0])

def decode_rename_request(mid,inner):
    r=_request(inner,mid)
    if mid==RENAME_PRELOCK:
        result=dict(uid=r.number('I'),actor=r.number('Q'),name=_name(r.string()).decode('utf-8'))
    elif mid==RENAME_CONFIRM:
        result=dict(item=r.number('i'),commit=r.number('i'))
        if result['commit'] not in (0,1):raise ValueError('Invalid role rename confirmation')
    else:raise ValueError('Invalid role rename selector')
    result['tail']=r.take(8);r.end()
    return result

def role_used_name(role):
    name=role['name']
    name=name.encode('utf-8') if type(name)is str else name
    history=role.get('name_history')
    if history:
        return history['last'],tuple(n.encode('utf-8') for n in history['previous']),history['initial'].encode('utf-8')
    return role.get('used_name',(0,(),name))

def used_name_wire(history):
    last,previous,initial=history
    return struct.pack('>ii',last,len(previous))+b''.join(cs(name) for name in (*previous,initial))+bytes(4)

def build_rename_prelock(actor,name,result,tail):
    return _response(RENAME_PRELOCK_RESULT,struct.pack('>Q',actor)+cs(name)+struct.pack('>i',result),tail)

def build_rename_confirm(name,history,result,commit,tail):
    return _response(RENAME_CONFIRM_RESULT,struct.pack('>ii',result,commit)+cs(name)+used_name_wire(history),tail)

def build_actor_info(role):
    name=_name(role['name']);model=role['model']
    if type(model) is not bytes:raise ValueError('Model must be bytes')
    r=Reader(model);_,count=r.model();r.end()
    career=_int(role['career'],0,0x7fffffff,'career')
    fields={key:_int(role[key],1 if key in ('actor_id','level') else -0x80000000,
                    2**64-1 if key=='actor_id' else 0x7fffffff,key)
            for key in ('actor_id','level','map_id','map_x','map_y','create_time')}
    fields['newbie_flag']=_int(role.get('newbie_flag',0),-0x80000000,0x7fffffff,'newbie flag')
    capture=dict(name=name,model=model,model_count=count,career=career)
    args=SimpleNamespace(**fields)
    info,offsets=encode_info(capture,args);validate_info(info,capture,args)
    positions={row['field']:row['offset'] for row in offsets}
    if 'delete_at' in role:
        pos=positions['iExpire_time']
        info=info[:pos]+struct.pack('>i',_int(role['delete_at'],1,0x7fffffff,'deletion time'))+info[pos+4:]
    if role.get('last_login'):
        pos=positions['ulLastlogin/ullFamily_rid/block_start/block_end/delete_protect']
        info=info[:pos]+struct.pack('>I',_int(role['last_login'],1,0xffffffff,'last login'))+info[pos+4:]
    if 'delete_protect_until' in role:
        pos=positions['ulLastlogin/ullFamily_rid/block_start/block_end/delete_protect']+20
        info=info[:pos]+struct.pack('>i',_int(role['delete_protect_until'],1,0x7fffffff,'deletion protection'))+info[pos+4:]
    family=_int(role.get('family_id',0),0,2**64-1,'family ID')
    alliance=_int(role.get('alliance_id',0),0,6,'alliance ID')
    family_name=role.get('family_name',b'');leader_name=role.get('family_leader_name',b'')
    for value in (family_name,leader_name):
        if type(value) is not bytes or len(value)>31 or b'\0' in value:
            raise ValueError('Invalid family name field')
    if not family and (family_name or leader_name):raise ValueError('Names require a family ID')
    if family or alliance:
        family_pos=positions['ulLastlogin/ullFamily_rid/block_start/block_end/delete_protect']+4
        info=info[:family_pos]+struct.pack('>Q',family)+info[family_pos+8:]
        info=info[:positions['szFamily_name']]+cs(family_name)+cs(leader_name)+bytes([alliance])
    info=info[:positions['stUsed_name']]+used_name_wire(role_used_name(role))+info[positions['bPuppet_gender_changed']:]
    avatar=role.get('avatar')
    if avatar is not None:
        decode_avatar(avatar)
        start,end=actor_avatar_span(info)
        info=info[:start]+avatar+info[end:]
    return info

def read_actor_info(r):
    """Decode the bounded offline ActorInfo profile, including saved appearance."""
    start=r.pos;actor=r.number('Q');expire=r.number('i');name=_name(r.string());newbie=r.number('i')
    model,count=r.model();career,level,map_id,map_x,map_y=[r.number('i') for _ in range(5)]
    alive=r.number('B')
    if alive!=1:raise ValueError('Unsupported offline actor state')
    avatar=read_avatar(r)
    last_login=r.number('I')
    family=r.number('Q')
    if r.take(8)!=bytes(8):raise ValueError('Nonempty block fields')
    protect=r.number('i')
    if r.number('B')!=0:raise ValueError('Nonempty account optional fields')
    last,count=r.number('i'),r.number('i')
    if last<0 or not 0<=count<=2:raise ValueError('Invalid role name history')
    previous=tuple(_name(r.string()) for _ in range(count));initial=_name(r.string())
    if r.number('i')!=0 or (not last and (previous or initial!=name)):raise ValueError('Unsupported name history')
    if r.number('B')!=0:raise ValueError('Unsupported puppet flag')
    created=r.number('i');sister,sister_count=r.model()
    if sister_count!=0 or sister!=model[:136]+bytes(4)+model[-124:]:raise ValueError('Unsupported sister model profile')
    if r.take(204+4+2+4)!=bytes(214):raise ValueError('Unsupported career optional fields')
    family_name,leader_name,alliance=r.string(),r.string(),r.number('B')
    role=dict(actor_id=actor,name=name,model=model,career=career,level=level,map_id=map_id,map_x=map_x,map_y=map_y,
              create_time=created,newbie_flag=newbie)
    if expire:role['delete_at']=expire
    if last_login:role['last_login']=last_login
    if protect:role['delete_protect_until']=protect
    if last:role['used_name']=(last,previous,initial)
    if avatar['wire']!=EMPTY_AVATAR:role['avatar']=avatar['wire']
    if family:role.update(family_id=family,family_name=family_name,family_leader_name=leader_name)
    elif family_name or leader_name:raise ValueError('Names require a family ID')
    if alliance:role['alliance_id']=alliance
    if build_actor_info(role)!=r.data[start:r.pos]:raise ValueError('ActorInfo noncanonical profile')
    return role

def build_login_response(uid,roles,server_time,tail=bytes(8)):
    uid=_int(uid,0,0x7fffffff,'login UID');roles=list(roles)
    if len(roles)>10:raise ValueError('Native actor count limit10')
    if len({role['actor_id'] for role in roles})!=len(roles):raise ValueError('Duplicate actor IDs')
    body=struct.pack('>iii',0,uid,len(roles))+b''.join(build_actor_info(role) for role in roles)
    body+=struct.pack('>iiBiiB',_int(server_time,0,0x7fffffff,'server time'),0,0,0,0,0)
    return _response(0x2ef,body,tail)

def decode_login_response(inner):
    if len(inner)<50 or struct.unpack_from('>III',inner)!=(len(inner),0x2ef,0x2ef):raise ValueError('Invalid2EF envelope')
    r=Reader(inner[12:]);ret,uid,count=r.number('i'),r.number('i'),r.number('i')
    if ret!=0 or not 0<=count<=10:raise ValueError('Unsupported login status/count')
    roles=[read_actor_info(r) for _ in range(count)]
    server_time,flag=r.number('i'),r.number('i');extra=r.number('B')
    prereg,launch=r.number('i'),r.number('i');whitelist=r.number('B');tail=r.take(8);r.end()
    return dict(uid=uid,roles=roles,server_time=server_time,flag=flag,extra=extra,prereg=prereg,
                launch=launch,whitelist=whitelist,tail=tail)

def build_create_response(role,tail):
    return _response(0x303,struct.pack('>i',0)+build_actor_info(role),tail)

def build_enter_response(uid,actor_id,tail,ret=0):
    return _response(0x32b,struct.pack('>IQi',_int(uid,0,2**32-1,'UID'),
                     _int(actor_id,1,2**64-1,'actor'),_int(ret,-2**31,2**31-1,'return code')),tail)
