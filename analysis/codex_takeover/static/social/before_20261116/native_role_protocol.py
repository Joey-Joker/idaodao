"""Current native login/create/select codecs for bounded local role records.

2EF3964660 calls ActorInfo3962570 once per role (count<=10);3033965030
uses the same ActorInfo. Existing encode_info supplies empty optional fields.
Role support/balance/persistence policy belongs to the caller, not this codec.
"""
from types import SimpleNamespace
import struct
from build_create_role_probe import Reader,cs,encode_info,validate_info
from role_appearance_protocol import read_avatar,decode_avatar,actor_avatar_span,EMPTY_AVATAR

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

def decode_logout_request(inner):
    r=_request(inner,0x2dd)
    uid,reason=r.number('I'),r.number('I')
    tail=r.take(8);r.end()
    if tail!=bytes(8) or reason not in (2,4):raise ValueError('Invalid native logout fields')
    return dict(uid=uid,reason=reason,actor_id=struct.unpack_from('>Q',inner,16)[0])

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
    info,_=encode_info(capture,args);validate_info(info,capture,args)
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
    if expire!=0 or alive!=1:raise ValueError('Unsupported offline actor state')
    avatar=read_avatar(r)
    if r.take(4+8+4+4+4+1)!=bytes(25):raise ValueError('Nonempty account optional fields')
    if r.take(8)!=bytes(8) or r.string()!=name or r.number('i')!=0:raise ValueError('Unsupported name history')
    if r.number('B')!=0:raise ValueError('Unsupported puppet flag')
    created=r.number('i');sister,sister_count=r.model()
    if sister_count!=0 or sister!=model[:136]+bytes(4)+model[-124:]:raise ValueError('Unsupported sister model profile')
    if r.take(204+4+2+4)!=bytes(214):raise ValueError('Unsupported career optional fields')
    if r.string()!=b'' or r.string()!=b'' or r.number('B')!=0:raise ValueError('Unsupported guild fields')
    role=dict(actor_id=actor,name=name,model=model,career=career,level=level,map_id=map_id,map_x=map_x,map_y=map_y,
              create_time=created,newbie_flag=newbie)
    if avatar['wire']!=EMPTY_AVATAR:role['avatar']=avatar['wire']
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
