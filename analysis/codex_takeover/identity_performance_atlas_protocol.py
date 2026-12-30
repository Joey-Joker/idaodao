"""Original ATLAS45C5..9 codecs. Saved native union39811B0/3981710.

Generated debug functions have unwind fragments: CREATE_RSP has a third
I32 error, proven38F9C40 and2542F00, despite first debug fragment naming2.
COLLECT_LIST_RSP is fixed1000 timestamps, not a variable count.
"""
import struct
from skill_protocol import response,request_body
REQUESTS=frozenset((0x45c5,0x45c7))
COLLECTION_SIZE=1000

def _scalar(value,signed=True):
    if type(value) is not int or not (-(1<<31) if signed else 0)<=value<(1<<31 if signed else 1<<32):raise ValueError('atlas native scalar bounds')
    return value

def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if len(body)!=4 or int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('atlas request actor/size')
    value=struct.unpack('>I',body)[0]
    return {'mid':mid,'action':'atlas_create' if mid==0x45c5 else 'atlas_collect_list',
        'atlas_id' if mid==0x45c5 else 'reserved':value}

def create_result(atlas_id,item_id=0,error=0):
    return response(0x45c6,struct.pack('>Iii',_scalar(atlas_id,False),_scalar(item_id),_scalar(error)))

def collection_list(times,error=0):
    times=list(times)
    if len(times)!=COLLECTION_SIZE:raise ValueError('atlas fixed1000 collection times')
    return response(0x45c8,struct.pack('>i1000i',_scalar(error),*(_scalar(v) for v in times)))

def collected(atlas_id,collect_time):
    return response(0x45c9,struct.pack('>Ii',_scalar(atlas_id,False),_scalar(collect_time)))

def failure(command,error):
    if not _scalar(error):raise ValueError('atlas nonzero failure required')
    if command['action']=='atlas_create':return create_result(command['atlas_id'],0,error)
    if command['action']=='atlas_collect_list':return collection_list([0]*COLLECTION_SIZE,error)
    raise ValueError('atlas unsupported failure')

def decode_snapshot(packet):
    if len(packet)<12:raise ValueError('atlas envelope')
    size,mid,selector=struct.unpack_from('>III',packet)
    if size!=len(packet) or mid!=selector:raise ValueError('atlas envelope')
    body=packet[12:]
    if mid==0x45c6 and len(body)==12:
        atlas_id,item_id,error=struct.unpack('>Iii',body);return dict(atlas_id=atlas_id,item_id=item_id,error=error)
    if mid==0x45c8 and len(body)==4004:
        values=struct.unpack('>i1000i',body);return dict(error=values[0],times=list(values[1:]))
    if mid==0x45c9 and len(body)==8:
        atlas_id,collect_time=struct.unpack('>Ii',body);return dict(atlas_id=atlas_id,collect_time=collect_time)
    raise ValueError('atlas unsupported/malformed packet')
