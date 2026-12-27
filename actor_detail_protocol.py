"""Native 0BE6/0BE7 own-actor detail for original panel initialization.

0BE7 decoder 3ACDEE0 -> type3: 3ACA450 basic + 3ACC160 extended.
Empty optional templates were derived offline from those exact decoders, with
all mandatory NUL strings retained. Role identity and full model are replaced.
This does not execute Lua, UI code or any native function.
"""
from dataclasses import dataclass
from pathlib import Path
import struct
from native_items import response
from build_create_role_probe import Reader,cs
from native_role_protocol import role_used_name,used_name_wire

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

@dataclass(frozen=True)
class SocialFields:
    family: bytes
    alliance: bytes
    union: bytes
    badge_display: int

    def update(self, actor):
        # Install the union and faction before selector 4 refreshes the actor's badge.
        body = struct.pack('>QBB', actor, 3, 0) + b'\x25' + self.union + b'\x1f' + self.alliance + b'\x04' + self.family
        return response(0xDA3, body)


def social_fields(role):
    family_name=role.get('family_name',b'');family_word=role.get('family_word',b'')
    if isinstance(family_name,str):family_name=family_name.encode('utf8')
    if isinstance(family_word,str):family_word=family_word.encode('utf8')
    if len(family_word)>6:raise ValueError('Actor detail family logo word')
    display = role.get('badge_display', 0)
    family=(struct.pack('>Q',role.get('family_id',0))+cs(family_name)+
            struct.pack('>ii',role.get('family_duty',0),role.get('family_logo',0))+cs(family_word)+
            _BASIC[703:718]+bytes((role.get('family_salary_claimed',0),))+struct.pack('>i', display)+_BASIC[723:729])
    alliance=bytes((role.get('alliance_id',0),role.get('alliance_duty',0)))+_BASIC[762:776]
    union_name, union_word = role.get('union_name', ''), role.get('union_word', '')
    union = (struct.pack('>Q', role.get('union_id', 0)) + cs(union_name.encode('utf-8'))
             + struct.pack('>ii', role.get('union_duty', 0), 0) + cs(b'') + cs(union_word.encode('utf-8')))
    return SocialFields(family, alliance, union, display)

def build_actor_row(role,*,island_profit=(0,0,0),island_investment=()):
    name,model,level,career=_profile(role)
    fields=social_fields(role)
    # Original basic fields: bLevel, szActor_name, stActor_base_model, chCareer,
    # stUsed_name, chAlive, then optional groups.
    basic=(bytes([level])+cs(name)+model[:48]+bytes([career])+
           used_name_wire(role_used_name(role))+b'\x01'+_BASIC[73:677]+
           fields.family+fields.union+fields.alliance+_BASIC[776:])
    # Extended first field is puppet gender flag, followed by the complete
    # Actor_shape model codec; both groups carry the same social identity.
    # Original 3ACC47C -> 3AA12F0: investment pool, PopReward, count, rows, then profit.
    pool = sum(amount for _, amount in island_investment)
    investments = struct.pack('>Q8xi', pool, len(island_investment))
    investments += b''.join(struct.pack('>iQii', identity, amount, 0, 0)
                            for identity, amount in island_investment)
    # WeGame 2026-12-23 extended codec additions:
    # 1) stTeji_info (0x13f7320) gained stSkill_switch (0x13f7010: u8 + u16 = 3 zero bytes when empty),
    #    which sits inside the all-zero span between stPet_info (offset 453) and stClan_info (offset 648).
    # 2) extended tail (0x13fbe5c) gained bSkill_skin_num (u8 = 0) after stHeal_info.
    ext_mid = _EXTENDED[429:550] + b'\x00\x00\x00' + _EXTENDED[550:670]
    extended=(_EXTENDED[:1]+model[48:]+_EXTENDED[217:239]+fields.family+fields.union+
              _EXTENDED[322:413]+fields.alliance+ext_mid+investments+
              struct.pack('>qqi',*island_profit)+_EXTENDED[710:]+b'\x00')
    return basic+extended

def build(actor,role,*,island_profit=(0,0,0),island_investment=()):
    if type(actor) is not int or not 0<actor<2**64 or role.get('actor_id',actor)!=actor:raise ValueError('Actor detail ownership')
    body=struct.pack('>iiQ',3,1,actor)+build_actor_row(role,island_profit=island_profit,
                                                      island_investment=island_investment)+struct.pack('>i',1)
    return response(0xBE7,body)

def build_social_state(actor,role):
    """原 DA3 同步帮派、联盟及盟会身份，供入场或变更后恢复。"""
    if type(actor) is not int or not 0<actor<2**64 or role.get('actor_id',actor)!=actor:raise ValueError('Social state ownership')
    return social_fields(role).update(actor)
