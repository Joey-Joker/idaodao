"""Remote config33f/343 codec; preserves captured native keybindings."""
import struct
from skill_protocol import request_body,response

def decode_config_payload(payload):
    if len(payload)<14:raise ValueError('shortconfig')
    flags=list(payload[:6]);version,count=struct.unpack_from('>ii',payload,6)
    if not 0<=count<=500:raise ValueError('keycount')
    at=14+count*8
    if at>len(payload):raise ValueError('shortkeys')
    global_keys=payload[:at];bars=[]
    for _ in range(3):
        if at+5>len(payload):raise ValueError('shortbar')
        init,n=struct.unpack_from('>Bi',payload,at);at+=5
        if not 0<=n<=100 or at+5*n>len(payload):raise ValueError('slotcount')
        slots=[struct.unpack_from('>iB',payload,at+5*i) for i in range(n)];at+=5*n
        bars.append((init,slots))
    if len(payload)-at!=8:raise ValueError('login group trailer must8bytes')
    return dict(flags=flags,version=version,key_count=count,global_keys=global_keys,bars=bars,trailer=payload[at:])


def build_config_payload(global_keys,bars,trailer):
    """Original three typed bars; keep empty slots and native key bytes."""
    if type(global_keys) is not bytes or type(trailer) is not bytes or len(bars)!=3:
        raise ValueError('config components')
    payload=global_keys
    for init,slots in bars:
        if type(init) is not int or not 0<=init<=255 or len(slots)>100:raise ValueError('bar bounds')
        payload+=struct.pack('>Bi',init,len(slots))
        for sid,kind in slots:
            if type(sid) is not int or not -2**31<=sid<2**31 or type(kind) is not int or not 0<=kind<=255:raise ValueError('typed slot bounds')
            payload+=struct.pack('>iB',sid,kind)
    payload+=trailer
    decode_config_payload(payload)
    return payload

def build_config_response(captured33f,main_slots=None):
    parsed=decode_config_payload(request_body(0x33f,captured33f))
    bars=list(parsed['bars'])
    if main_slots is not None:
        if len(main_slots)>100:raise ValueError('slotsbound')
        bars[0]=(1,list(main_slots))
    payload=parsed['global_keys']
    for init,slots in bars:
        payload+=struct.pack('>Bi',init,len(slots))
        for sid,kind in slots:payload+=struct.pack('>iB',sid,kind)
    payload+=parsed['trailer']
    assert decode_config_payload(payload)['bars']==bars
    return response(0x343,payload)
