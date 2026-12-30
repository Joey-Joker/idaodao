"""Pure native BC_MOVE_SYNC absolute position candidate, not a skill event.

The original local-controller reason13 path calls the actual XYZ setter.
Coordinates here are physical world integers, not SPosition's half-height Z.
Unsigned24 bounds come from the native unpack's zero-extension; negative Z
is deliberately rejected until a signed alternative is independently proven.
Runtime landing/available-controller confirmation belongs to the owner.
"""
import struct
from .travel_protocol import response,_integer

def build_physical_correction(actor,x,y,physical_z,layer=0):
    actor=_integer(actor,1,2**64-1)
    position=b''.join(_integer(v,0,0xffffff).to_bytes(3,'big') for v in (x,y,physical_z))
    body=struct.pack('>Q',actor)+position+bytes([_integer(layer,0,127),3,13])
    return response(0xf,body)
