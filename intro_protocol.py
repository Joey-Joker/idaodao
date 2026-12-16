"""Original native intro codecs; pure builders, never sends or changes actors.

0x475 expression path is the same engine as qs.PlayEmotionAnimation. It does
not establish that an animation exists on a particular NPC skeleton. Callers
must select a group proved by that actor's original resources. No arbitrary
emotion-stop packet is offered: group 0/-1 is just an unsuccessful lookup.
"""
import math
import struct
from skill_protocol import response


def _int(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(label)
    return value


def build_generic_event(logic_type, logic_id, event_type, parameters=(0, 0, 0, 0)):
    """138D / 3A2C290 -> 2A0C050 -> original Lua GenericEvent.

    Only an existing full original event instance dispatches EventFunc[event].
    Parameters are native unsigned 64-bit slots, not inferred Lua semantics.
    """
    if len(parameters) != 4:
        raise ValueError('exactly four original event parameter slots')
    ints = [_int(v, -(1 << 31), (1 << 31)-1, 'signed event field')
            for v in (logic_type, logic_id, event_type)]
    params = [_int(v, 0, (1 << 64)-1, 'event parameter') for v in parameters]
    return response(0x138D, struct.pack('>iii4Q', *ints, *params))


def build_camera_stop(milliseconds=500):
    """13A1 / 38FF400 -> 1D20410: two log-only words and stop duration.

    First two fields are explicitly0 because this complete handler only logs
    them. Their original semantic names are unknown. The last signed word is
    consumed at1D2042B. IMPORTANT: positive values are INTEGER-divided by1000
    before conversion to float;500 therefore calls Off(0.0),1000 calls Off(1.0).
    A negative value (e.g.-1) selects the original0.5-second default. Exactly0
    only clears flags and skips Off; use -1 for the normal smooth cleanup.
    """
    milliseconds=_int(milliseconds,-(1<<31),(1<<31)-1,'signed camera duration')
    return response(0x13A1,struct.pack('>iii',0,0,milliseconds))


def camera_stop_native_seconds(milliseconds):
    """Document the complete1D2042B..1D20459 duration branch;None means no Off."""
    milliseconds=_int(milliseconds,-(1<<31),(1<<31)-1,'signed camera duration')
    return float(milliseconds//1000) if milliseconds>0 else .5 if milliseconds<0 else None


def build_npc_emotion(actor_id, group_id, *, npc_template=0):
    """475 / 3925840. SourceType bit 4 bypasses normal dialogue UI.

    Handler 1D13324 resolves SourceID and 1D1333F calls 1A2CB60(groupID).
    Strings are empty native C strings with BE32 length including terminator.
    Finite resource fPlayTime expires in 1A27660; no completion uplink proved.
    """
    actor_id = _int(actor_id, 1, (1 << 64)-1, 'actor RID')
    group_id = _int(group_id, 1, (1 << 31)-1, 'positive original group ID')
    npc_template = _int(npc_template, 0, (1 << 31)-1, 'NPC template')
    empty = struct.pack('>I', 1) + b'\0'
    body = struct.pack('>iii', 0, 0, 4) + empty
    body += struct.pack('>Qi', actor_id, 0) + empty
    body += struct.pack('>Qii', 0, 0, 0) + empty
    body += struct.pack('>iiii', 0, 0, npc_template, group_id)
    assert len(body) == 71
    return response(0x475, body)


def finite_emotion_duration(row, *, maximum=30.):
    """Resource safety check only; says nothing about model compatibility."""
    total = float(row['play_time'])
    if not math.isfinite(total) or not 0 < total <= maximum:
        raise ValueError('unbounded or excessively long original emotion')
    if not row['sequence']:
        raise ValueError('empty original emotion')
    for item in row['sequence']:
        delay, loop = float(item['delay']), float(item['loop_time'])
        if not math.isfinite(delay) or not 0 <= delay <= total:
            raise ValueError('emotion delay outside finite lifetime')
        if not math.isfinite(loop) or loop < 0:
            raise ValueError('invalid emotion loop duration')
        if item.get('loop') and not 0 < loop <= total-delay:
            raise ValueError('loop has no finite exit inside emotion lifetime')
    return total


def build_birth_visual(actor_id, skill_row, request_flow=0, *, direction=None):
    """Pure 15F behavior playback for a captured direct original Born skill.

    This executes neither server SkillData Logic, MP/CD, buffs nor damage.
    Parent behavior-zero entries and child-selection inference fail closed.
    Nonzero Logic is deliberately rejected by this direct-only convenience
    function even though 15F itself is a presentation path.
    """
    from skill_protocol import build_cast_visual_probe
    from skill_cast_routines import START, DEFAULT
    skill_id = _int(skill_row['id'],1,(1 << 31)-1,'original skill ID')
    _int(actor_id,1,(1 << 64)-1,'actor RID')
    if not skill_row.get('behaviorID') or int(str(skill_row.get('logicFunction','0')),0):
        raise ValueError('requires captured direct behavior with no unresolved Logic')
    return build_cast_visual_probe(skill_id,actor_id,request_flow,
                                   routine=START|DEFAULT,caster_direction=direction)
