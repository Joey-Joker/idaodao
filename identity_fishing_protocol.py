"""Original 6401..641C fishing scalar codecs; no catch/reward policy.

Evidence: static/identity/fishing_codec_native.txt, original union3C8FF60.
The request contains force, not success, fish ID or a reward token. Actor ownership
is checked against the common request envelope, before any activity is quoted.
"""
import struct
from skill_protocol import request_body,response

REQUESTS={0x6401:('pull_start','i',('reserve',)),
          0x6403:('pull_finish','i',('force',)),
          0x6405:('cancel','i',('reserve',)),
          0x6407:('join','QB',('actor_rid','ok')),
          0x640e:('invite','Q',('partner_rid',)),
          0x6410:('dismiss','i',('reserve',)),
          0x6415:('price','Q',('npc_rid',)),
          0x6417:('sell','Qii',('npc_rid','container','position')),
          0x641b:('group_data','i',('map_id',))}

def _pack(fmt,*values):
    if len(fmt)!=len(values):raise ValueError('Fishing field count')
    for f,v in zip(fmt,values):
        lo,hi={'i':(-2**31,2**31-1),'Q':(0,2**64-1),'B':(0,255)}[f]
        if type(v)is not int or not lo<=v<=hi:raise ValueError('Fishing native scalar bounds')
    return struct.pack('>'+fmt,*values)

def decode_request(mid,packet,actor):
    if mid not in REQUESTS:return None
    if type(packet)is not bytes:raise ValueError('Fishing bytes required')
    body=request_body(mid,packet)
    if int.from_bytes(packet[16:24],'big')!=actor:raise ValueError('Fishing actor mismatch')
    action,fmt,fields=REQUESTS[mid]
    if len(body)!=struct.calcsize('>'+fmt):raise ValueError('Fishing request size')
    return dict(action=action,mid=mid,**dict(zip(fields,struct.unpack('>'+fmt,body))))

def result(mid,error,*,need_wait=0,actor_rid=0):
    if mid==0x6404:body=_pack('iB',error,need_wait)
    elif mid==0x6408:body=_pack('iQ',error,actor_rid)
    elif mid in (0x6402,0x6406,0x640f,0x6414,0x6418):body=_pack('i',error)
    else:raise ValueError('Unsupported fishing result schema')
    return response(mid,body)

def start_notice(reserve=0):return response(0x6409,_pack('i',reserve))

def bite_notice(has_bite,fish_id,start_time,standard_force,left_dev,right_dev,pull_time,once_cost_time):
    return response(0x640b,_pack('Biiiiiii',has_bite,fish_id,start_time,standard_force,left_dev,right_dev,pull_time,once_cost_time))

def timeout_notice(reserve=0):return response(0x640c,_pack('i',reserve))

def reward_notice(code,fish_id,weight):
    """Notification only; authoritative owner must separately commit inventory."""
    return response(0x640d,_pack('iii',code,fish_id,weight))

def finish_notice(reason):return response(0x6413,_pack('B',reason))

def failure(command,error):
    if type(error)is not int or error>=0:raise ValueError('Original negative error required')
    mids={0x6401:0x6402,0x6403:0x6404,0x6405:0x6406,0x6407:0x6408,0x640e:0x640f,0x6417:0x6418}
    if command['mid'] not in mids:raise ValueError('Failure response schema not audited')
    return result(mids[command['mid']],error,actor_rid=command.get('actor_rid',0))

def group_data(rows):
    """641C actual active region subset, not the full configured area array."""
    rows=list(rows)
    if len(rows)>100:raise ValueError('Original fishing refresh count100')
    body=_pack('i',len(rows))
    for row in rows:
        regions=list(row['region_ids'])
        if len(regions)>20 or len(regions)!=len(set(regions)):raise ValueError('Original fishing area count20/unique')
        body+=_pack('iii',row['refresh_id'],row['map_id'],len(regions))+b''.join(_pack('i',v) for v in regions)
    return response(0x641c,body)
