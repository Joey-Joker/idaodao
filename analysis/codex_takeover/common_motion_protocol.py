"""Original cast motion-event serializers; no endpoint/physics/time inference.

45 StartSoar,46 StartDescend,47 Smash,54 StartAscend,65 CreateAir,68 AirHorseSync. Original event30 is a
default/no-payload branch,not a verified movement instruction. Script Soar A/B
and event45 fields must not be conflated without an explicit owner policy.
"""
import math,struct

def _i(v):
    if type(v)is not int or not -2**31<=v<2**31:raise ValueError('Original int32 motion field required')
    return v

def _u(v):
    if type(v)is not int or not 0<=v<=255:raise ValueError('Original byte motion field required')
    return v

def _f(v):
    if type(v)not in(int,float)or not math.isfinite(v):raise ValueError('Finite original motion float required')
    try:struct.pack('>f',v)
    except(OverflowError,struct.error)as exc:raise ValueError('Float32 motion bound')from exc
    return float(v)

def build_soar_event(*,height,distance,soar_time,slide_velocity,slide_velocity_max,slide_gravity,slide_speed_factor):
    """45:6BEi32+BEf32,debug3BEC650/decoder3BEC450.

    height is added directly to current physicalZ by2CC4629..4631. Time and
    follow-up field units are not inferred here. In particular a script speed
    parameter is never silently used as distance,height or duration.
    """
    return bytes([45])+struct.pack('>6if',*map(_i,(height,distance,soar_time,slide_velocity,slide_velocity_max,slide_gravity)),_f(slide_speed_factor))

def build_descend_event(*,gravity,speed_factor,velocity,velocity_max,start_time):
    """46:BEi32,BEf32,3BEi32;debug3BEAEB0/decoder3BEAD30.

    Native2CC4775/47C3/47DC/47EE multiplies gravity/velocity/max by
    -(2-sceneCompressionFlag). Caller owns physical->wire conversion.
    """
    return bytes([46])+struct.pack('>ifiii',_i(gravity),_f(speed_factor),_i(velocity),_i(velocity_max),_i(start_time))

def build_smash_event(*,target_index=0):
    """47:target byte;consumer2CC4835 uses original active behavior state5."""
    return bytes([47,_u(target_index)])

def build_ascend_event(*,reserved=0):
    """54:reserved byte,consumer2CC4AEE sets active behavior state3.

    This event contains no speed,height,distance or time. It cannot carry a
    fabricated Ascend trajectory or implicitly replace required original paths.
    """
    if reserved!=0 or type(reserved)is not int:raise ValueError('Only original zero reserved byte is supported')
    return bytes([54,0])

def build_export_path_event(path_id,flag=0):
    """55: original stEffectStartExportPath, BEint32 selector and byte flag."""
    if type(flag)is not int or flag not in(0,1):raise ValueError('Original ExportPath Boolean required')
    return bytes([55])+struct.pack('>iB',_i(path_id),flag)


def build_airhorse_event(status,config):
    """68：原stAirHorseSync；0开始原配置飞行，1结束，2CC4EDF消费。"""
    if type(status)is not int or status not in(0,1):raise ValueError('原飞行坐骑开始/结束状态')
    if type(config)is not int or config not in(41,48,55,56):raise ValueError('已核验原飞行坐骑配置')
    return bytes([68,status])+struct.pack('>i',config)

def build_create_air_event(creator,result):
    """65: stCreateAir, creator RID and signed result. The scene message supplies the craft."""
    if type(creator)is not int or not 0<creator<2**64:raise ValueError('Original aircraft creator RID required')
    return struct.pack('>BQi',65,creator,_i(result))

def _one(data,off=0):
    if off>=len(data):raise ValueError('Truncated motion event')
    typ=data[off];fixed={1:10,8:3,36:7,58:2,59:5,45:29,46:21,47:2,54:2,55:6,65:13,68:6}
    if typ in fixed:
        end=off+fixed[typ]
        if end>len(data):raise ValueError('Truncated original cast motion field')
        if typ==54 and data[off+1]!=0:raise ValueError('Unknown Ascend reserved')
        if typ==55 and data[off+5]not in(0,1):raise ValueError('Unknown ExportPath Boolean')
        if typ==65:build_create_air_event(*struct.unpack_from('>Qi',data,off+1))
        if typ==68:build_airhorse_event(data[off+1],struct.unpack_from('>i',data,off+2)[0])
        if typ==45 and not math.isfinite(struct.unpack_from('>f',data,off+25)[0]):raise ValueError('Invalid soar float')
        if typ==46 and not math.isfinite(struct.unpack_from('>f',data,off+5)[0]):raise ValueError('Invalid descend float')
        return end
    if typ==31:
        if off+5>len(data):raise ValueError('Truncated native move header')
        n=data[off+4]
        if not 2<=n<=17:raise ValueError('Known movement point count2..17 required')
        end=off+5+n*10
        for _ in range(n):
            if end+2>len(data)or data[end]not in(0,1,2)or data[end+1]not in(0,1):raise ValueError('Unknown/truncated move segment')
            end+=4 if data[end]==1 else 2
        if end>len(data):raise ValueError('Truncated move segment parameter')
        return end
    raise ValueError('Unaudited cast motion event;event30 is not a movement command')

def append_events(packet,events):
    """Append only proved events to a known self15F envelope,not a cast grant.

    Supports current original direction36/behavior59/strike58/path31 and the
    proved movement events above. Preserves their order,flow/routine and color-deco0 tail.
    No native call,protocol send,learned permission or position write occurs.
    """
    if type(packet)is not bytes or len(packet)<46 or struct.unpack_from('>III',packet)!=(len(packet),0x15F,0x15F):raise ValueError('Exact15F envelope required')
    if packet[32]!=0 or packet[-8:-4]!=bytes(4):raise ValueError('Only audited no-target/color-deco0 cast template')
    old=packet[38:-8];offset=0
    for _ in range(packet[37]):offset=_one(old,offset)
    if offset!=len(old):raise ValueError('Existing event count/trailing bytes mismatch')
    new=list(events)
    if not new or packet[37]+len(new)>69:raise ValueError('Bounded nonempty cast event list required')
    for event in new:
        if type(event)is not bytes or not event or event[0]not in(31,45,46,47,54,55,65,68)or _one(event)!=len(event):raise ValueError('One exact native cast event required')
    out=bytearray(packet[:-8]+b''.join(new)+packet[-8:]);out[37]+=len(new);struct.pack_into('>I',out,0,len(out));return bytes(out)
