"""Native offline skill protocol helpers. No fabricated skill IDs or auto cast acknowledgements."""
import math,struct
from dataclasses import dataclass

@dataclass(frozen=True)
class SkillEntry:
    group_id:int
    level:int
    skill_id:int
    type:int=0

def _u(value,bits):
    if not isinstance(value,int) or not 0<=value<(1<<bits):raise ValueError(f'not uint{bits}: {value}')
    return value

def response(mid,body):
    return struct.pack('>III',12+len(body),_u(mid,32),mid)+body

def build_learn_all(actor_id,skills):
    """0x187, codec3be8d60, wrapper3bf31e0: no login trailer.
    Skills must be verified against the current loaded resource manager.
    type0 is an explicit minimal value; handler only consumes level and skill_id.
    """
    skills=list(skills)
    if len(skills)>0x51e:raise ValueError('native skill count bound')
    body=struct.pack('>QI',_u(actor_id,64),len(skills))
    for s in skills:
        body+=struct.pack('>IIII',*[_u(v,32) for v in (s.group_id,s.level,s.skill_id,s.type)])
    result=response(0x187,body)
    assert decode_learn_all(result)==(actor_id,skills)
    return result

def decode_learn_all(inner):
    if len(inner)<24:raise ValueError('short187')
    n,mid,selector,actor,count=struct.unpack_from('>IIIQI',inner)
    if n!=len(inner) or mid!=0x187 or selector!=mid or count>0x51e or len(inner)!=24+count*16:
        raise ValueError('bad187 envelope/count')
    return actor,[SkillEntry(*struct.unpack_from('>IIII',inner,24+i*16)) for i in range(count)]

def request_body(mid,inner):
    if len(inner)<28 or struct.unpack_from('>I',inner)[0]!=len(inner):raise ValueError('request length')
    if struct.unpack_from('>I',inner,4)[0]!=mid or struct.unpack_from('>I',inner,24)[0]!=mid:
        raise ValueError('request opcode/selector')
    return inner[28:]

def decode_skill_slots(inner):
    body=request_body(0x409,inner)
    if len(body)!=120:raise ValueError('409 must contain30u32 slots')
    return list(struct.unpack('>30I',body))

def decode_cast_request(inner):
    """0x172 REQ_SKILLSEQUENCE_CAST.
    Native target union 396ca10 has no data for selectors3/6; 0 has1B,
    1/5 have8B;2 has4u32;4 has8u32;7 has64B (396c470).
    No assumed meaning for vector words.
    """
    body=request_body(0x172,inner)
    if len(body)<11:raise ValueError('shortcast')
    sequence,spell,flow,target_type=struct.unpack_from('>IIHB',body)
    sizes={0:1,1:8,2:16,3:0,4:32,5:8,6:0,7:64}
    if target_type not in sizes:raise ValueError('unsupported target schema; no guess')
    ts=sizes[target_type];off=11+ts
    if len(body)<off+17:raise ValueError('shortcast tail')
    direction,level_direction,selected=struct.unpack_from('>ffQ',body,off);off+=16
    # WeGame 2026-12-23 sends IEEE-754 quiet NaN sentinel (0xfffffe00) in
    # caster_level_direction for non-targeted (target_type=3) and combo casts.
    if not math.isfinite(level_direction):level_direction=0.0
    if not math.isfinite(direction):direction=0.0
    count=body[off];off+=1
    if count>4 or len(body)!=off+count*4:raise ValueError('cast position count/length')
    positions=list(struct.unpack_from('>'+str(count)+'I',body,off))
    return dict(sequence_id=sequence,spell_id=spell,request_flow=flow,target_type=target_type,
                target_raw=body[11:11+ts].hex(),caster_direction=direction,
                caster_level_direction=level_direction,selected_target_id=selected,
                interact_positions=positions)

def build_cast_visual_probe(skill_id,actor_id,request_flow,*,routine,caster_direction=None,target=None,targets=()):
    """0x15f minimal native cast broadcast with an optional target vector.

    Only for a bounded visual probe after a real172 request for a loaded skill.
    Native3717d40 invokes3718c10 to construct resource-defined behavior even
    before processing state events. Routine is required, since its server
    policy is not yet recovered. No automatic request-handler is installed.
    """
    body=struct.pack('>IQQBHHBII',_u(skill_id,32),_u(actor_id,64),0,0,
                     _u(request_flow,16),_u(routine,16),0,0,0)
    # 3befef0: I,Q,Q,B,targets, H,H,B,events,3906170 deco selector+payload.
    # Decoration selector0 has oneu32 payload (3905f50), both explicitly0.
    packet=response(0x15f,body)
    if caster_direction is not None:
        from skill_direction_protocol import with_caster_direction
        packet=with_caster_direction(packet,caster_direction)
    if target is not None:
        if targets:raise ValueError('Provide a sole target or a target vector')
        targets=(target,)
    if targets:
        if len(targets)>64 or len(set(targets))!=len(targets):raise ValueError('15F target vector bound or duplicate')
        target_bytes=struct.pack(f'>{len(targets)}Q',*(_u(actor,64) for actor in targets))
        packet=response(0x15f,packet[12:32]+bytes([len(targets)])+target_bytes+packet[33:])
    return packet

if __name__=='__main__':
    # Synthetic values validate the schema only; no playable candidate is produced.
    a=0x10000034fa031;s=[SkillEntry(7,1,17,0)]
    assert decode_learn_all(build_learn_all(a,s))==(a,s)
    for count in [0,1,0x51e]:
        assert len(build_learn_all(a,[s[0]]*count))==24+16*count
    for invalid in [b'',build_learn_all(a,s)+b'\0']:
        try:decode_learn_all(invalid)
        except ValueError:pass
        else:raise AssertionError('invalid frame accepted')
    for target,size in {0:1,1:8,2:16,3:0,4:32,5:8,6:0,7:64}.items():
        body=struct.pack('>IIHB',17,18,9,target)+bytes(size)+struct.pack('>ffQB',1.5,0.5,a,0)
        inner=struct.pack('>II',28+len(body),0x172)+bytes(16)+struct.pack('>I',0x172)+body
        parsed=decode_cast_request(inner)
        assert parsed['spell_id']==18 and parsed['request_flow']==9 and parsed['selected_target_id']==a
    probe=build_cast_visual_probe(17,a,9,routine=0)
    assert len(probe)==46 and struct.unpack_from('>III',probe)==(46,0x15f,0x15f)
    assert struct.unpack_from('>IQQBHHBII',probe,12)==(17,a,0,0,9,0,0,0,0)
    print('skill187 schema roundtrips and bounds passed; no live IDs assumed')
