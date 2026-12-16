"""Original per-cast attacker behavior/strike overrides in15F events59/58.

371A6A0 processes these before3718C10 constructs a behavior. This is not
event35 (ChangeHurtBehavior), nor a global SkillData/decorator mutation.
Callers remain responsible for original PreCast conditions and cast authority.
"""
import struct

BEHAVIOR_ID=59
STRIKE_TYPE=58

def with_behavior(packet,behavior_id,*,strike_type=0):
    """Append to a minimal 15F with zero or one target and direction events.

    Preserve the complete target list and direction events before the two
    overrides. The audited template uses the original color-deco0 tail.
    """
    if type(behavior_id)is not int or not 1<=behavior_id<2**31:raise ValueError('Original positive int32 behavior ID required')
    if type(strike_type)is not int or not 0<=strike_type<=6:raise ValueError('Original strike enum0..6 required')
    if type(packet)is not bytes or len(packet)<46 or struct.unpack_from('>III',packet)!=(len(packet),0x15f,0x15f):raise ValueError('Exact native15F envelope required')
    targets=packet[32]
    count_at=37+8*targets
    if targets>1 or len(packet)<count_at+9 or packet[-8:-4]!=bytes(4):
        raise ValueError('Only known zero/one-target color-deco0 template supported')
    count=packet[count_at];events=packet[count_at+1:-8]
    if count>2 or len(events)!=7*count or any(events[i*7]!=36 for i in range(count)):raise ValueError('Only audited existing direction events supported')
    extra=bytes([BEHAVIOR_ID])+struct.pack('>i',behavior_id)+bytes([STRIKE_TYPE,strike_type])
    result=bytearray(packet[:-8]+extra+packet[-8:]);result[count_at]=count+2
    struct.pack_into('>I',result,0,len(result));return bytes(result)
