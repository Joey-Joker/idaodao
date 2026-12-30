"""Pure native combat feedback fixtures; no damage/battle balance simulation.

Validated shapes only. Caller owns cast acceptance, range, target membership,
damage policy, HP, death/loot state and packet ordering. These helpers do not
convert a visual cast into an authoritative hit by themselves.
"""
import struct
from native_items import response

def _unit(actor):
    if type(actor) is not int or not 0<actor<2**64 or ((actor>>48)&15) not in (1,2):
        raise ValueError('Player or ordinary NPC RID required')
    return actor

def build_unit_dead(actor,*,timestamp):
    """533/38F5FD0: signed timestamp, unit RID; consumer1D14E80 sets dying6."""
    _unit(actor)
    if type(timestamp) is not int or not -2**31<=timestamp<2**31:raise ValueError('Death timestamp')
    return response(0x533,struct.pack('>iQ',timestamp,actor))

def append_hit_feedback(packet,hits):
    """Append 15F tag10(stEffectDamage), targetRID/iHitType/iCriticalHit.

    Requires existing current minimal or caster/cooperator-direction packet.
    hits is sequence of (RID,hit_type,critical). No default invented HitType.
    State event10 only describes the hit result, NOT the HP amount; caller must
    pair accepted damage with native DA3/type26 absolute power synchronization.
    """
    if type(packet) is not bytes or len(packet) not in (46,53,60):raise ValueError('Unsupported15F packet shape')
    if struct.unpack_from('>III',packet)!=(len(packet),0x15f,0x15f) or packet[32]!=0:
        raise ValueError('Unsupported15F envelope/targets')
    count=(len(packet)-46)//7
    if packet[37]!=count:raise ValueError('Unexpected15F events')
    for i in range(count):
        if packet[38+7*i:40+7*i]!=bytes((36,i)):raise ValueError('Unknown existing15F event')
    hits=list(hits)
    if not 1<=len(hits)<=64:raise ValueError('Hit result count')
    body=bytearray()
    for actor,hit_type,critical in hits:
        _unit(actor)
        if type(hit_type) is not int or not -2**31<=hit_type<2**31:raise ValueError('HitType must be explicit native i32')
        if type(critical) is not int or not -2**31<=critical<2**31:raise ValueError('CriticalHit native i32')
        body+=struct.pack('>BQii',10,actor,hit_type,critical)
    result=bytearray(packet[:-8]+body+packet[-8:]);result[37]=count+len(hits)
    struct.pack_into('>I',result,0,len(result))
    return bytes(result)

def append_hp_damage_feedback(packet,damages):
    """Append real15F targets and event37 absoluteHP+damage feedback.

    damages=(targetRID,positive_damage,new_current_hp,critical0or1). Native
    descriptor always reserves caster index0 and cooperator index1, including
    a zero cooperator, then copies explicit targets atindex2. Each37 contains
    one HP(power0) entry. No guessed HitType enum is required for this event.
    MaxHP must already be established by spawn/DA3. Caller decides accepted
    damage, exact timing and death; this function does not simulate combat.
    """
    if type(packet) is not bytes or len(packet) not in (46,53,60):raise ValueError('Unsupported15F packet shape')
    if struct.unpack_from('>III',packet)!=(len(packet),0x15f,0x15f) or packet[32]!=0:
        raise ValueError('Unsupported15F envelope/targets')
    count=(len(packet)-46)//7
    if packet[37]!=count:raise ValueError('Unexpected15F events')
    for i in range(count):
        if packet[38+7*i:40+7*i]!=bytes((36,i)):raise ValueError('Unknown existing15F event')
    damages=list(damages)
    if not 1<=len(damages)<=64:raise ValueError('Damage target count')
    targets=[];events=[]
    for i,(actor,damage,current,critical) in enumerate(damages):
        _unit(actor)
        if actor in targets:raise ValueError('Duplicate damage target')
        if type(damage) is not int or not 0<damage<2**31:raise ValueError('Positive damage required')
        if type(current) is not int or not 0<=current<2**31:raise ValueError('Absolute currentHP required')
        if type(critical) is not int or critical not in (0,1):raise ValueError('Critical flag')
        targets.append(actor)
        events.append(struct.pack('>BBBBiiiBi',37,2+i,1,0,damage,0,0,critical,current))
    result=bytearray(packet[:32]+bytes([len(targets)])+b''.join(struct.pack('>Q',t) for t in targets)+
                     packet[33:-8]+b''.join(events)+packet[-8:])
    result[37+8*len(targets)]=count+len(targets)
    struct.pack_into('>I',result,0,len(result))
    return bytes(result)
