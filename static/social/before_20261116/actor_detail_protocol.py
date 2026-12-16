"""Native 0BE6/0BE7 own-actor detail for original panel initialization.

0BE7 decoder 3ACDEE0 -> type3: 3ACA450 basic + 3ACC160 extended.
Empty optional templates were derived offline from those exact decoders, with
all mandatory NUL strings retained. Role identity and full model are replaced.
This does not execute Lua, UI code or any native function.
"""
from pathlib import Path
import struct
from native_items import response
from build_create_role_probe import Reader,cs

_ASSETS=Path(__file__).resolve().parent/'static/mall/empty_actor_codec'
_BASIC=(_ASSETS/'basic.bin').read_bytes()
_EXTENDED=(_ASSETS/'extended.bin').read_bytes()
if len(_BASIC)!=794 or len(_EXTENDED)!=781:raise ValueError('Actor detail template build mismatch')

def decode_request(inner,actor):
    if type(inner) is not bytes or len(inner)<40 or struct.unpack_from('>II',inner)!=(len(inner),0xBE6):raise ValueError('Actor detail envelope')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=0xBE6:raise ValueError('Actor detail identity')
    kind,count=struct.unpack_from('>ii',inner,28)
    if kind!=3 or not 1<=count<=8 or len(inner)!=40+count*8:raise ValueError('Unsupported actor detail request')
    actors=struct.unpack_from('>'+str(count)+'Q',inner,36)
    flag=struct.unpack_from('>i',inner,36+count*8)[0]
    if actors!=(actor,) or flag!=1:raise ValueError('Only original own-actor panel detail is implemented')
    return {'type':kind,'actors':actors,'panel_detail':flag}

def _profile(role):
    name=role['name'];name=name.encode('utf8') if isinstance(name,str) else name
    model=role['model'];model=bytes.fromhex(model) if isinstance(model,str) else model
    if not isinstance(name,bytes) or not name or len(name)>31 or b'\0' in name:raise ValueError('Actor detail name')
    if not isinstance(model,bytes):raise ValueError('Actor detail model')
    r=Reader(model);r.model();r.end()
    level,career=role['level'],role['career']
    if type(level) is not int or not 1<=level<=255 or type(career) is not int or not 0<=career<=127:raise ValueError('Actor detail level/career')
    return name,model,level,career

def build_actor_row(role):
    name,model,level,career=_profile(role)
    # Original basic fields: bLevel, szActor_name, stActor_base_model, chCareer,
    # stUsed_name(empty history + init name), chAlive, then optional groups.
    basic=(bytes([level])+cs(name)+model[:48]+bytes([career])+
           _BASIC[55:63]+cs(name)+_BASIC[68:72]+b'\x01'+_BASIC[73:])
    # Extended first field is puppet gender flag, followed by the complete
    # Actor_shape model codec shared with native role creation/login.
    extended=_EXTENDED[:1]+model[48:]+_EXTENDED[217:]
    return basic+extended

def build(actor,role):
    if type(actor) is not int or not 0<actor<2**64 or role.get('actor_id',actor)!=actor:raise ValueError('Actor detail ownership')
    body=struct.pack('>iiQ',3,1,actor)+build_actor_row(role)+struct.pack('>i',1)
    return response(0xBE7,body)
