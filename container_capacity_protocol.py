"""Native 0x6F5 container capacities; codec3adf170, handler1d3a860.

Arrays are indexed by container type, 55 BE signed dwords each.
Ordinary bag is index2. Explicit offline policy, not official defaults.
"""
import struct
from native_items import response

def build_capacities(current,maximum):
    if len(current)!=55 or len(maximum)!=55:
        raise ValueError('native arrays must contain exactly55 entries each')
    if any(not isinstance(v,int) or not 0<=v<=0x7fffffff for v in [*current,*maximum]):
        raise ValueError('nonnegative signed native capacities required')
    return response(0x6f5,struct.pack('>110i',*current,*maximum))

def bag_fixture(slots=32):
    """Fresh empty offline character only; other containers remain zero.
    Not for an existing character with inventory in other containers.
    """
    if not 1<=slots<=300:raise ValueError('ordinary bag fixture1..300')
    current=[0]*55;maximum=[0]*55
    current[2]=maximum[2]=slots
    return build_capacities(current,maximum)

if __name__=='__main__':
    from pathlib import Path
    packet=bag_fixture()
    assert len(packet)==452
    assert struct.unpack_from('>i',packet,20)[0]==32
    assert struct.unpack_from('>i',packet,240)[0]==32
    Path(__file__).with_name('bag_capacity_candidate.6f5.bin').write_bytes(packet)
    print('452B capacity fixture generated; current[2]=max[2]=32, other containers0; live acceptance pending')
