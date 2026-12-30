"""Original type2 targetPosition layout, retained original consumer evidence.

See static/identity/fishing_target_refresh_evidence.json. Encoded-Z remains
opaque: its provider-dependent divisor cannot be inferred from a request.
This decoder grants no actor, cast, terrain, range or lifecycle authority.
"""
import struct


def decode(request):
    raw=bytes.fromhex(request['target_raw'])
    if request['target_type']!=2 or len(raw)!=16:
        raise ValueError('Original explicit targetPosition type2 required')
    layer,x,y,encoded_z=struct.unpack('>4i',raw)
    if layer not in range(8):raise ValueError('Original targetPosition terrain layer invalid')
    return dict(terrain_layer=layer,x=x,y=y,encoded_z=encoded_z,
        physical_z_verified=False,wire='>4i',source='396CA7D..396CAF3 and 1A76915..1A76942')
