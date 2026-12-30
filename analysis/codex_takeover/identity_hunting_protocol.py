"""Exact retained HUNTING48E6/48E7 and shot notification codecs.

Dirty fields are retained as opaque signed words, never interpreted as hit
authority. No process access or reward generation. Evidence: hunting_runtime_native.
"""
import math,struct
from skill_protocol import response,request_body

REQUESTS=frozenset((0x48e6,0x48e8))
# 22E0FD9 compares this signed code; 22E0FED clears charge flag63EF4E7
# and calls22DBEE0 to leave shooting mode. Exact original enum name is unknown.
NATIVE_CANCEL=-133019
FORMATS={0:'>if iifif'.replace(' ',''),1:'>iififiifiiifQ',2:'>iiQiiIif'}
FIELDS={0:('dirty0','angle_x','dirty1','dirty2','angle_y','dirty4','angle_z'),
        1:('dirty0','dirty1','angle_x','dirty2','angle_y','dirty3','dirty4','angle_z','dirty5','dirty6','dirty7','strength','target'),
        2:('dirty0','dirty1','target','dirty2','dirty3','spell_id','dirty4','strength')}

def _integer(value,bits=32,signed=True):
    low=-(1<<(bits-1))if signed else 0;high=1<<(bits-1)if signed else 1<<bits
    if type(value)is not int or not low<=value<high:raise ValueError('hunting integer bounds')
    return value

def _finite(value):
    if type(value)not in(int,float)or not math.isfinite(value)or abs(value)>3.402823466e38:raise ValueError('hunting finite float')
    return float(value)

def request_payload(kind,fields):
    if type(kind)is not int or kind not in FORMATS:raise ValueError('original hunting request discriminant')
    if set(fields)!=set(FIELDS[kind]):raise ValueError('original hunting field set')
    values=[]
    for key in FIELDS[kind]:
        value=fields[key]
        values.append(_finite(value)if key.startswith('angle_')or key=='strength'else _integer(value,64,False)if key=='target'else _integer(value,32,key!='spell_id'))
    return struct.pack('>i',kind)+struct.pack(FORMATS[kind],*values)

def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if struct.unpack_from('>Q',inner,16)[0]!=actor:raise ValueError('hunting request owner mismatch')
    if mid==0x48e8:
        if len(body)!=4:raise ValueError('hunting ground request length')
        return dict(action='hunting_ground_info',reserve=struct.unpack('>i',body)[0])
    if len(body)<4:raise ValueError('hunting request discriminant missing')
    kind=struct.unpack_from('>i',body)[0]
    if kind not in FORMATS or len(body)!=4+struct.calcsize(FORMATS[kind]):raise ValueError('hunting original request union length')
    fields=dict(zip(FIELDS[kind],struct.unpack_from(FORMATS[kind],body,4)))
    request_payload(kind,fields)
    return dict(action=('shoot_prepare','shoot_release','shoot_success')[kind],request_type=kind,**fields)

def result(kind,error=0):
    if kind not in(0,1,2):raise ValueError('hunting result type')
    return response(0x48e7,struct.pack('>ii',kind,_integer(error)))

def prepare_sync(actor,direction):
    if len(direction)!=3:raise ValueError('hunting direction3')
    return response(0x48e5,struct.pack('>iQ3f',4,_integer(actor,64,False),*map(_finite,direction)))

def release_sync(actor,direction,strength,target=0):
    if len(direction)!=3:raise ValueError('hunting direction3')
    return response(0x48e5,struct.pack('>iQ4fQ',5,_integer(actor,64,False),*map(_finite,direction),_finite(strength),_integer(target,64,False)))

def hit_sync(actor,target,hit,crit=False):
    if type(hit)is not bool or type(crit)is not bool:raise ValueError('hunting hit/crit boolean')
    return response(0x48e5,struct.pack('>iQQBB',6,_integer(actor,64,False),_integer(target,64,False),hit,crit))

def ground_info(config_id=0,start=0,end=0):
    return response(0x48e9,struct.pack('>iII',_integer(config_id),_integer(start,32,False),_integer(end,32,False)))

def trap_sync(rows):
    """48E5 type0: original maximum5, packed36B records, native399C130."""
    rows=list(rows)
    if len(rows)>5:raise ValueError('original maximum5 owned animal traps')
    body=struct.pack('>ii',0,len(rows))
    for row in rows:
        pos=list(row['position'])
        if len(pos)!=4:raise ValueError('original trap four-word position')
        body+=struct.pack('>QQ5i',_integer(row['rid'],64,False),_integer(row['expires'],64,False),*(_integer(v)for v in pos),_integer(row['map_id']))
    return response(0x48e5,body)

def trap_outcome(animal_rid,trap_rid,*,success):
    if type(success)is not bool:raise ValueError('trap outcome boolean')
    return response(0x48e5,struct.pack('>iQQ',2 if success else 1,_integer(animal_rid,64,False),_integer(trap_rid,64,False)))

def trap_timeout(trap_rid):return response(0x48e5,struct.pack('>iQ',3,_integer(trap_rid,64,False)))
