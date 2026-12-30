"""Native Buff add, update, remove and voluntary dismissal packets."""
import struct
from native_items import response
from skill_protocol import request_body

BUFF_REMOVE_REQUEST = 0x1a4


def decode_buff_remove_request(packet):
    body = request_body(BUFF_REMOVE_REQUEST, packet)
    if len(body) != 10:
        raise ValueError('Original Buff removal request size')
    return struct.unpack('>IIH', body)

def _uint(v,bits):
    if type(v) is not int or not 0<=v<2**bits:raise ValueError('buff integer bound')
    return v

def build_buff_add(target,buff,source,instance,lifetime_ms,*,statuses=(),layers=1,run_forever=False,air_wall=None):
    for v in (target,source):
        if not _uint(v,64):raise ValueError('buff actor')
    for v in (buff,instance):
        if not _uint(v,32):raise ValueError('buff identity/lifetime')
    _uint(lifetime_ms,32)
    if type(run_forever)is not bool or not run_forever and lifetime_ms==0:raise ValueError('buff lifetime mode')
    if not isinstance(statuses,(tuple,list))or len(statuses)+(air_wall is not None)>5:raise ValueError('native Buff parameter count')
    parameters=bytearray();seen=set()
    for pair in statuses:
        if not isinstance(pair,(tuple,list))or len(pair)!=2:raise ValueError('native Buff status pair')
        status,layer=pair;_uint(status,8)
        if not _uint(layer,16)or status in seen:raise ValueError('native Buff status layer/duplicate')
        seen.add(status);parameters+=struct.pack('>BBH',1,status,layer)
    if air_wall is not None:
        if not isinstance(air_wall,(tuple,list))or len(air_wall)!=5:raise ValueError('native air wall position/radius')
        x,y,z,layer,radius=air_wall
        if any(type(v)is not int or not -2**31<=v<2**31 for v in (x,y,z)):raise ValueError('native air wall coordinate')
        _uint(layer,8)
        if type(radius)is not int or not 0<radius<2**31:raise ValueError('native air wall radius')
        # Original union selector2: stBase_pos (13 bytes), then iRadius.
        parameters+=struct.pack('>BiiiBi',2,x,y,z,layer,radius)
    if not _uint(layers,16):raise ValueError('native Buff stack must be positive')
    record=struct.pack('>IQIBIHB',buff,source,instance,int(run_forever),lifetime_ms,layers,len(statuses)+(air_wall is not None))+parameters+b'\0'
    return response(0x161,struct.pack('>Qi',target,1)+record)

def build_buff_remove(target,buff,instance):
    if not _uint(target,64):raise ValueError('buff actor')
    return response(0x162,struct.pack('>QiII',target,1,_uint(instance,32),_uint(buff,32)))


def buff_add_with_remaining_lifetime(packet, milliseconds):
    """Make a timed snapshot of a record produced by build_buff_add."""
    return packet[:40] + struct.pack('>BI', 0, _uint(milliseconds, 32)) + packet[45:]


def build_buff_update(target,buff,instance,lifetime_ms,*,layers):
    """Update the remaining duration and layers of the same active instance."""
    if not _uint(target,64):raise ValueError('buff actor')
    if not _uint(lifetime_ms,32):raise ValueError('buff lifetime')
    if not _uint(layers,16):raise ValueError('native Buff stack must be positive')
    record=struct.pack('>IIIH',_uint(instance,32),_uint(buff,32),lifetime_ms,layers)
    return response(0x168,struct.pack('>Qi',target,1)+record)
