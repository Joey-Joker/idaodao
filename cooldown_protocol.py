"""Native CD wire codecs. These do not infer CD IDs, type meanings or units."""
import struct
from dataclasses import dataclass
from skill_protocol import response, _u

@dataclass(frozen=True)
class CooldownRow:
    type: int
    id: int
    left: int
    total: int

def _rows_body(rows):
    rows=list(rows)
    if len(rows)>128: raise ValueError('native CD row count bound')
    out=struct.pack('>i',len(rows))
    for row in rows:
        if not -(1<<31)<=row.type<(1<<31) or not -(1<<31)<=row.id<(1<<31):
            raise ValueError('native signed CD type/id')
        out+=struct.pack('>iiII',row.type,row.id,_u(row.left,32),_u(row.total,32))
    return out

def build_cooldown_instance(rows):
    """4269 codec3be7fb0: count and rows; updates without clearing all CDs."""
    return response(0x4269,_rows_body(rows))

def build_cooldown_all(actor_id,rows):
    """4268 codec3be7cc0: count, rows, actorID. Replaces the complete CD state."""
    return response(0x4268,_rows_body(rows)+struct.pack('>Q',_u(actor_id,64)))

def decode_cooldown(inner):
    if len(inner)<16: raise ValueError('short CD')
    n,mid,selector,count=struct.unpack_from('>IIIi',inner)
    if mid not in (0x4268,0x4269) or n!=len(inner) or selector!=mid or not 0<=count<=128:
        raise ValueError('bad CD envelope/count')
    end=16+16*count
    if len(inner)!=end+(8 if mid==0x4268 else 0): raise ValueError('bad CD length')
    rows=[CooldownRow(*struct.unpack_from('>iiII',inner,16+16*i)) for i in range(count)]
    actor=struct.unpack_from('>Q',inner,end)[0] if mid==0x4268 else None
    return actor,rows

if __name__=='__main__':
    rows=[CooldownRow(0,17,200,300),CooldownRow(2,18,0,400)]
    for count in (0,1,128):
        r=(rows*64)[:count]
        assert decode_cooldown(build_cooldown_instance(r))==(None,r)
        assert decode_cooldown(build_cooldown_all(0x10000034fa031,r))==(0x10000034fa031,r)
    for bad in (b'',build_cooldown_instance(rows)+b'\0',struct.pack('>IIIi',16,0x4269,0x4269,-1)):
        try: decode_cooldown(bad)
        except ValueError: pass
        else: raise AssertionError('bad CD accepted')
    print('CD4268/4269 layout, bounds and trailing-byte rejection passed')
