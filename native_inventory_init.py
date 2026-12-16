"""Native 0x5FB initial-bag completion, recovered from this client.

Codec 3abf4c0: signed BE i32 count (0..2333), followed by
3abf2e0 records: U8 container, signed BE i16 position, generic item.
The empty packet completes native initialization without replacing any slot.
"""
import struct
from native_items import item_wire, response


def build_bag_init(items=()):
    records = list(items)
    if len(records) > 0x91d:
        raise ValueError('initial bag record bound is 2333')
    body = struct.pack('>i', len(records))
    for item in records:
        if not 0 <= item.container <= 255 or not 0 <= item.position <= 32767:
            raise ValueError('initial bag container/position out of range')
        body += struct.pack('>Bh', item.container, item.position) + item_wire(item)
    return response(0x5fb, body)


if __name__ == '__main__':
    from pathlib import Path
    packet = build_bag_init()
    assert packet.hex() == '00000010000005fb000005fb00000000'
    Path(__file__).with_name('bag_init_complete_candidate.5fb.bin').write_bytes(packet)
    print('Wrote native empty init completion; existing slots are preserved.')
