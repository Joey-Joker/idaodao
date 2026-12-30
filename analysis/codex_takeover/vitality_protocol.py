"""Original vitality notifications; scalar codecs only, no grants or clock policy.

E11 uses393F120 and six32-bit fields. Handler3756E90 replaces independent
global67EFA48 vitality state and refreshes EVENT_VITALITY_CHANGE. E12's signed
delta only displays a notice; it does not update the current value. E13 is an
original singleI32 lack-notice selector. These are separate from DA3 power pairs.
"""
import struct
from native_items import response

SYNC=0xE11
CHANGE=0xE12
LACK_NOTICE=0xE13
SYNC_FIELDS=('current','maximum','next_restore','last_update','restore_sec','restore_count')

def _integer(value,signed,name):
    low,high=(-2**31,2**31-1) if signed else (0,2**32-1)
    if type(value) is not int or not low<=value<=high:raise ValueError('Vitality '+name+' scalar bounds')
    return value

def _body(packet,mid,size):
    if type(packet) is not bytes or len(packet)!=12+size:raise ValueError('Vitality packet length/type')
    if struct.unpack_from('>III',packet)!=(len(packet),mid,mid):raise ValueError('Vitality packet envelope')
    return packet[12:]

def build_sync(current,maximum,next_restore,last_update,restore_sec,restore_count):
    """E11 exact fields, including unsigned FFFFFFFF next-restore sentinel.

    Bounds are native scalar widths only. Authoritative owner separately checks
    resource caps, valid recovery rates, transaction costs and persisted state.
    Native decoder does not impose an invented maximum or recovery default.
    """
    values=(current,maximum,next_restore,last_update,restore_sec,restore_count)
    for name,value,signed in zip(SYNC_FIELDS,values,(True,True,False,False,True,True)):_integer(value,signed,name)
    return response(SYNC,struct.pack('>iiIIii',*values))

def decode_sync(packet):
    return dict(zip(SYNC_FIELDS,struct.unpack('>iiIIii',_body(packet,SYNC,24))))

def build_change(delta):
    """E12 signed delta notice only. Send E11 for actual absolute state."""
    return response(CHANGE,struct.pack('>i',_integer(delta,True,'delta')))

def decode_change(packet):
    return struct.unpack('>i',_body(packet,CHANGE,4))[0]

def build_lack_notice(selector):
    """E13: native handler shows the original lack notice when selector!=0."""
    return response(LACK_NOTICE,struct.pack('>i',_integer(selector,True,'lack selector')))

def decode_lack_notice(packet):
    return struct.unpack('>i',_body(packet,LACK_NOTICE,4))[0]
