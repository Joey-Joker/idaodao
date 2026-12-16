"""Minimal native empty wardrobe dye synchronization for offline fresh actors.

This initializes GeFashionInfoData through its native notification handler.
It does not unlock cosmetics or fabricate an operation response. The native
handler appends received records; a zero-count chunk preserves existing lists.
"""
import struct
from native_items import response


def build_empty_wardrobe_dye_info():
    """48D/3afac60: signed dye count, records, signed tie-dye count, records.

    Zero counts are explicitly accepted by both decoder branches. Native
    handler2a2c850 calls376ba20 before appending the lists, creating category10
    GeFashionInfoData when missing. Equipment appearance requires this object.
    """
    return response(0x48d,struct.pack('>ii',0,0))


if __name__=='__main__':
    from pathlib import Path
    p=build_empty_wardrobe_dye_info()
    assert len(p)==20
    assert struct.unpack('>IIIii',p)==(20,0x48d,0x48d,0,0)
    Path(__file__).with_name('fashion_empty_candidate.48d.bin').write_bytes(p)
    print('20B native empty wardrobe dye info; live acceptance pending')
