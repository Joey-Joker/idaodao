"""Build an own-role scene using the verified baseline schema and native model."""
import struct,math
from build_create_role_probe import Reader, cs
from build_scene_probe import decode_scene
from native_role_protocol import used_name_wire


def build_role_scene(template, *, uid, actor, name, model, career, primary, fight, powers,level=1,location=None,instance_id=None,used_name=None):
    old=decode_scene(template)
    if len(primary)!=6 or len(fight)!=169 or len(powers)!=15:
        raise ValueError('scene attribute dimensions')
    if type(level) is not int or not 1<=level<=200:raise ValueError('scene level')
    if any(type(x) is not int for x in (actor,uid,career)) or not 0<actor<2**64 or not 0<uid<2**31 or not 0<=career<32:
        raise ValueError('scene identity')
    if any(type(x) is not int or not -2**31<=x<2**31 for values in (primary,fight,powers) for x in values):raise ValueError('scene attribute value')
    name=name.encode('utf-8') if isinstance(name,str) else name
    if not name or len(name)>31 or b'\0' in name:raise ValueError('role name')
    check=Reader(model);check.model();check.end()
    r=Reader(template);r.take(20);r.number('I');r.number('Q');old_name=r.string();r.model();r.number('i')
    # Preserve the verified birth/map/weather/progression layout. All variable
    # name and model fields are rebuilt, rather than assuming fixed offsets.
    r.take(6*4+15*4);tail_start=r.pos
    # Walk the verified fields to the initial-name string. Binary searching for
    # old name bytes can also match unrelated numeric fields in a valid scene.
    r.take(4+8+4);r.number('i');r.number('i');forecast_count=r.number('i')
    r.take(forecast_count*4+16+21);r.string();r.take(13*8+4)
    history_start=r.pos;r.number('i');used_count=r.number('i')
    if not 0<=used_count<=2:raise ValueError('unsupported scene name history')
    for _ in range(used_count):r.string()
    r.string();r.number('i');history_end=r.pos
    history=used_name_wire((0,(),name) if used_name is None else used_name)
    tail=bytearray(template[tail_start:history_start]+history+template[history_end:])
    struct.pack_into('>i',tail,0,level)
    position_offset=28+4*forecast_count
    if instance_id is not None:
        if type(instance_id) is not int or not 0<=instance_id<2**64:raise ValueError('scene instance identity')
        struct.pack_into('>Q',tail,position_offset+24,instance_id)
    if location is not None:
        if type(location) is not dict or set(location)-{'map_id','x','y','z','layer','direction'}:
            raise ValueError('scene location fields')
        for key in ('map_id','x','y','z','layer'):
            if key in location and (type(location[key]) is not int or not -2**31<=location[key]<2**31):
                raise ValueError('scene location '+key)
        if location.get('map_id',1)<=0 or not 0<=location.get('layer',0)<=255:raise ValueError('scene map/layer')
        direction=location.get('direction',old['direction'])
        if type(direction) not in (int,float) or not math.isfinite(direction):raise ValueError('scene direction')
        # Walk variable weather and name fields; no offsets depend on captured
        # name/model sizes. Map and position are real3FD base-data fields.
        for key,offset in (('map_id',12),('x',position_offset),('y',position_offset+4),('layer',position_offset+8)):
            if key in location:struct.pack_into('>i',tail,offset,location[key])
        if 'direction' in location:struct.pack_into('>f',tail,position_offset+12,direction)
        if 'z' in location:
            z_offset=history_start-tail_start+len(history)
            struct.pack_into('>i',tail,z_offset,location['z'])
    tail=tail[:-684]+struct.pack('>169i',*fight)+tail[-8:]
    body=struct.pack('>IiIQ',uid,0,uid,actor)+cs(name)+model+struct.pack('>i6i15i',career,*primary,*powers)+bytes(tail)
    result=struct.pack('>III',12+len(body),0x3fd,0x3fd)+body
    decoded=decode_scene(result)
    if (decoded['uid'],decoded['actor'],decoded['career'],decoded['name'])!=(uid,actor,career,name.decode('utf-8')):
        raise ValueError('scene identity roundtrip')
    return result
