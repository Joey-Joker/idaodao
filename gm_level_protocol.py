"""Original 551 authoritative level sync, verified by saved native CPU code.

3ACF040 decodes the44-byte body. 1D19700 calls visual1A23AD0, which
updatesCategory1's real level and publishesplayer.level.change. A live visual
is required; this protocol follows a committed level change on an entered actor.
All XP values are explicit: this module neither resets nor invents experience.
"""
import struct
from skill_protocol import response

def _integer(value,lo,hi,label):
    if type(value)is not int or not lo<=value<=hi:
        raise ValueError('Invalid '+label)
    return value

def level_body(actor_id,target_level,now_level,*,left_exp,next_level_exp,max_exp):
    """Encode success only after the caller commits the actual level change.

    Both level values are original response fields. The consumer uses
    iTarget_level for the actual setter; iNow_level must be supplied by the
    caller's authoritative transition, not inferred from an untrusted request.
    The local character resource rows currently support levels1..200.
    """
    _integer(actor_id,1,2**64-1,'actor RID')
    _integer(target_level,1,200,'target level')
    _integer(now_level,1,200,'current level')
    for label,value in (('remaining XP',left_exp),('next-level XP',next_level_exp),('maximum XP',max_exp)):
        _integer(value,0,2**64-1,label)
    return struct.pack('>iQiiQQQ',0,actor_id,target_level,now_level,left_exp,next_level_exp,max_exp)

def build_level_sync(actor_id,target_level,now_level,*,left_exp,next_level_exp,max_exp):
    """Full existing server response envelope; does not send a player552 request."""
    return response(0x551,level_body(actor_id,target_level,now_level,
        left_exp=left_exp,next_level_exp=next_level_exp,max_exp=max_exp))
