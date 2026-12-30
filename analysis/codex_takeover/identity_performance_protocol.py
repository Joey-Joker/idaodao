"""Original MUSIC4FA7..4FB5 pure codecs. No learned songs/rewards fabricated.

Saved native evidence: static/identity/performance_hunting_codecs_native.txt
and performance_hunting_nested_native.txt. Native4FAA is Q,i,i,Q (24B),
not just the initial actor/result fields of its fragmented debug function.
"""
import struct
from skill_protocol import response,request_body

REQUESTS=frozenset((0x4fa7,0x4fa9,0x4fad,0x4faf,0x4fb1))
MUSIC_FIELDS=('id','proficiency','last_played_time','next_play_time')

def _int(value,bits=32,signed=True):
    lo=-(1<<(bits-1)) if signed else 0
    hi=1<<(bits-1) if signed else 1<<bits
    if type(value) is not int or not lo<=value<hi:raise ValueError('music integer bounds')
    return value

def _pattern(value):
    if type(value) is not int or value not in (0,1,2):raise ValueError('original music pattern0..2')
    return value

def mode_result(pattern,error=0):
    return response(0x4fa8,struct.pack('>iB',_int(error),_pattern(pattern)))

def all_music(rows):
    rows=list(rows)
    if len(rows)>32:raise ValueError('original maximum32 learned music records')
    return response(0x4fab,bytes((len(rows),))+b''.join(struct.pack('>4i',*(_int(r[k]) for k in MUSIC_FIELDS)) for r in rows))

def sync_music(row):
    return response(0x4fac,struct.pack('>4i',*(_int(row[k]) for k in MUSIC_FIELDS)))

def play_result(actor,music_id,group_id=0,error=0):
    return response(0x4faa,struct.pack('>QiiQ',_int(actor,64,False),_int(error),_int(music_id),_int(group_id,64,False)))

def stop_sync(actor,group_id=0):
    return response(0x4fb0,struct.pack('>QQ',_int(actor,64,False),_int(group_id,64,False)))

def join_result(group_id,error=0):
    return response(0x4fb2,struct.pack('>iQ',_int(error),_int(group_id,64,False)))

def op_sync(op_type,music_id):
    return response(0x4fb5,struct.pack('>ii',_int(op_type),_int(music_id)))

def group_sync(group_id,music_id,members):
    """Native39391B0: Q,i32,B≤8, then each B instrument/Q actor.

    Original18E5590 counts member type1 as qin and the other native instrument
    type2 as xiao. Solo adapters may only include their actually owned actor.
    """
    members=list(members)
    if not 1<=len(members)<=8:raise ValueError('original music group member count')
    seen=set();body=struct.pack('>QiB',_int(group_id,64,False),_int(music_id),len(members))
    for instrument,actor in members:
        if type(instrument)is not int or instrument not in(1,2)or actor in seen:raise ValueError('original music group instrument/duplicate')
        seen.add(actor);body+=struct.pack('>BQ',instrument,_int(actor,64,False))
    return response(0x4fb3,body)

def group_remove(group_id):return response(0x4fb4,struct.pack('>Q',_int(group_id,64,False)))

def _frame_wire(frame):
    result=struct.pack('>Q',_int(frame['actor'],64,False))
    for key in ('down','up'):
        pairs=list(frame[key])
        if len(pairs)>5:raise ValueError('original music input frame maximum5 per edge')
        result+=bytes((len(pairs),))+b''.join(struct.pack('>ii',_int(p[0]),_int(p[1])) for p in pairs)
    return result

def free_sync(frame):return response(0x4fae,_frame_wire(frame))

def _read_frame(body):
    if len(body)<10:raise ValueError('music frame length')
    actor=struct.unpack_from('>Q',body)[0];offset=8;frame={'actor':actor}
    for key in ('down','up'):
        if offset>=len(body):raise ValueError('music input count missing')
        count=body[offset];offset+=1
        if count>5 or offset+count*8>len(body):raise ValueError('music input count/length')
        frame[key]=list(struct.iter_unpack('>ii',body[offset:offset+count*8]));offset+=count*8
    return frame,offset

def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if struct.unpack_from('>Q',inner,16)[0]!=actor:raise ValueError('music request actor mismatch')
    command={'mid':mid}
    if mid==0x4fa7:
        if len(body)!=1:raise ValueError('music pattern request length')
        command.update(action='music_mode',pattern=_pattern(body[0]))
    elif mid==0x4fa9:
        if body[:1]==b'\1' and len(body)==5:
            command.update(action='music_play',music_id=struct.unpack_from('>i',body,1)[0],play_type=1)
        elif body[:1]==b'\0' and len(body)==18 and body[1]<=16:
            command.update(action='music_prelude',play_type=0,count=body[1],inputs=body[2:18])
        else:raise ValueError('original music play discriminant/length')
    elif mid==0x4fad:
        frame,offset=_read_frame(body)
        if frame['actor']!=actor:raise ValueError('music frame owner mismatch')
        # Native3BFD2E0 always reads all8 listener slots, independently of count.
        if len(body)!=offset+65 or body[offset]>8:raise ValueError('music fixed8 listener slots/count')
        slots=list(struct.unpack_from('>8Q',body,offset+1))
        command.update(action='music_free',frame=frame,listener_count=body[offset],listener_slots=slots)
    elif mid==0x4faf:
        if len(body)!=1:raise ValueError('music stop reserve length')
        command.update(action='music_stop',reserve=body[0])
    else:
        if len(body)!=8:raise ValueError('music group id length')
        command.update(action='music_join',group_id=struct.unpack('>Q',body)[0])
    return command

def decode_snapshot(packet):
    if len(packet)<12:raise ValueError('music envelope')
    size,mid,selector=struct.unpack_from('>III',packet)
    if size!=len(packet) or mid!=selector:raise ValueError('music envelope')
    body=packet[12:]
    if mid==0x4fa8 and len(body)==5:
        error,pattern=struct.unpack('>iB',body);return {'error':error,'pattern':_pattern(pattern)}
    if mid==0x4fab and body and body[0]<=32 and len(body)==1+body[0]*16:
        return {'rows':[dict(zip(MUSIC_FIELDS,r)) for r in struct.iter_unpack('>4i',body[1:])]}
    if mid==0x4fac and len(body)==16:return dict(zip(MUSIC_FIELDS,struct.unpack('>4i',body)))
    if mid==0x4faa and len(body)==24:
        actor,error,music_id,group_id=struct.unpack('>QiiQ',body)
        return dict(actor=actor,error=error,music_id=music_id,group_id=group_id)
    if mid==0x4fae:
        frame,offset=_read_frame(body)
        if offset!=len(body):raise ValueError('music frame trailing bytes')
        return frame
    if mid==0x4fb0 and len(body)==16:
        actor,group_id=struct.unpack('>QQ',body);return dict(actor=actor,group_id=group_id)
    if mid==0x4fb2 and len(body)==12:
        error,group_id=struct.unpack('>iQ',body);return dict(error=error,group_id=group_id)
    if mid==0x4fb5 and len(body)==8:
        op_type,music_id=struct.unpack('>ii',body);return dict(op_type=op_type,music_id=music_id)
    if mid==0x4fb3 and len(body)>=13:
        group_id,music_id,count=struct.unpack_from('>QiB',body)
        if not 1<=count<=8 or len(body)!=13+count*9:raise ValueError('music group snapshot count')
        return dict(group_id=group_id,music_id=music_id,members=list(struct.iter_unpack('>BQ',body[13:])))
    if mid==0x4fb4 and len(body)==8:return dict(group_id=struct.unpack('>Q',body)[0])
    raise ValueError('unsupported/malformed original music snapshot')
