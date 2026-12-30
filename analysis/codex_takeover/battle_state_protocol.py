"""Native BF5 battle request to DA3 type27 absolute battle-state sync.

Recovered from this client's native codecs and consumers; no memory writes.
DA3 union decoder3adcbf0 type27 ->3adcfad ->38f24d0 (BEi32).
Consumer1d15dd0 jump-table1d17b58 index26 ->1d1775e ->vtable320,
ManPlayer54aee18+320 ->1a65690 writes unit+eb0, then native stance refresh.
"""
import struct
from native_items import response


def _actor(actor_id):
    if isinstance(actor_id, bool) or not isinstance(actor_id, int) or not 0 < actor_id <= 0xffffffffffffffff:
        raise ValueError('invalid actor RID')


def decode_battle_request(packet, actor_id):
    """Return state from one own-actor BF5 request, rejecting malformed/foreign data.

    Native1a4c67c..1a4c6b2 emits count1,RID,state; observed live BF5 is44B.
    Request transport envelope has owner RID at16, union opcode at24.
    """
    _actor(actor_id)
    if len(packet) != 44:
        raise ValueError('BF5 requires exactly one16-byte request body')
    size, opcode = struct.unpack_from('>II', packet)
    owner, union = struct.unpack_from('>QI', packet, 16)
    count, target, state = struct.unpack_from('>IQi', packet, 28)
    if size != len(packet) or opcode != 0xbf5 or union != 0xbf5:
        raise ValueError('invalid BF5 envelope')
    if count != 1 or owner != actor_id or target != actor_id:
        raise ValueError('BF5 must address exactly the authenticated own actor')
    if state not in (0, 1):
        raise ValueError('BF5 accepts only sheathe/draw requests')
    return state


def build_battle_state_sync(actor_id, state):
    """Native DA3: RID,u8 count1,u8 app0,u8 type27,BEi32 absolute state."""
    _actor(actor_id)
    if type(state) is not int or state not in (0, 1, 2):
        raise ValueError('expected sheathed, drawn, or in combat')
    return response(0xda3, struct.pack('>QBBBi', actor_id, 1, 0, 27, state))


def sync_owned_combat(entry, active, sample):
    """Send one transition after settlement. A previous state 2 can echo back in the next sample."""
    sent = entry._battle_sync_state
    observed = sample.get('actor_state') if sample.get('known') is True else None
    if active is True:
        if sent == 2:
            return []
        if observed in (0, 1) and entry._battle_rest_state is None:
            entry._battle_rest_state = observed
        state = 2
    elif sent == 2:
        state = entry._battle_rest_state if entry._battle_rest_state is not None else 0
    else:
        if sent is not None and observed is not None and observed != 2:
            entry._battle_sync_state = None
        return []
    entry._battle_sync_state = state
    return [build_battle_state_sync(entry.actor, state)]


if __name__ == '__main__':
    observed = bytes.fromhex('0000002c00000bf5000000000001b8df00010000034fa03100000bf50000000100010000034fa03100000001')
    actor = 0x00010000034fa031
    assert decode_battle_request(observed, actor) == 1
    idle = bytearray(observed); idle[-4:] = bytes(4)
    assert decode_battle_request(idle, actor) == 0
    for state in (0,1):
        reply = build_battle_state_sync(actor,state)
        assert len(reply)==27
        assert struct.unpack_from('>III',reply)==(27,0xda3,0xda3)
        assert struct.unpack_from('>QBBBi',reply,12)==(actor,1,0,27,state)
    bad = [observed[:-1], observed+bytes(1)]
    for offset, value in [(0,43),(4,0xbf4),(24,0xbf4),(28,2),(40,2),(40,0xffffffff)]:
        p=bytearray(observed);struct.pack_into('>I',p,offset,value);bad.append(p)
    for offset in (16,32):
        p=bytearray(observed);struct.pack_into('>Q',p,offset,actor+1);bad.append(p)
    for packet in bad:
        try: decode_battle_request(packet,actor)
        except ValueError: pass
        else: raise AssertionError('accepted malformed or foreign BF5')
    assert struct.unpack_from('>QBBBi',build_battle_state_sync(actor,2),12)==(actor,1,0,27,2)
    for state in (-1,3,True):
        try: build_battle_state_sync(actor,state)
        except ValueError: pass
        else: raise AssertionError('accepted invalid state')
    print('BF5 real capture, ownership, bounds, malformed rejection and DA3 wire decode passed')
