"""Retained native escort/arrest wire codecs; no activity or save mutation."""
import struct
from skill_protocol import request_body,response

ESCORT_START=frozenset((0x48F9,0x48FA))
ESCORT_CONTROL={0x48FC:'giveup',0x48FD:'stop',0x48FE:'continue'}
ARREST_REQUESTS={0x515F:'take',0x5161:'check',0x5163:'enter',0x5166:'answer',0x516D:'remaining'}

def _n(v,bits=32,signed=True):
    lo=-(1<<(bits-1))if signed else 0;hi=(1<<(bits-1 if signed else bits))-1
    if type(v)is not int or not lo<=v<=hi:raise ValueError('Contract native scalar bounds')
    return v
def _i(*v):return struct.pack('>'+'i'*len(v),*[_n(n)for n in v])

def decode_request(mid,inner,actor):
    if mid not in ESCORT_START|ESCORT_CONTROL.keys()|ARREST_REQUESTS.keys():return None
    b=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('Contract actor mismatch')
    if mid in ESCORT_START:
        if len(b)!=18:raise ValueError('Escort start native18 bytes')
        return dict(zip(('npc','path_id','dart_id','multiplier','cash_upgrade'),struct.unpack('>QiiBB',b)),
                    mid=mid,action='escort_single'if mid==0x48F9 else'escort_multi')
    if mid in ESCORT_CONTROL:
        if len(b)!=8:raise ValueError('Escort control native8 bytes')
        return dict(mid=mid,action='escort_'+ESCORT_CONTROL[mid],session_id=struct.unpack('>Q',b)[0])
    if mid in(0x515F,0x5161):
        if len(b)!=(12 if mid==0x515F else 11):raise ValueError('Arrest original entry size')
        group,kind,entry,param=struct.unpack_from('>BBBQ',b)
        return dict(mid=mid,action='arrest_'+ARREST_REQUESTS[mid],group_type=group,arrest_type=kind,
                    entry_type=entry,entry_param=param,**({'multiplier':b[-1]}if mid==0x515F else{}))
    if len(b)!=4:raise ValueError('Arrest scalar request size')
    return dict(mid=mid,action='arrest_'+ARREST_REQUESTS[mid],value=struct.unpack('>i',b)[0])

def escort_result(mid,error=0):
    if mid not in(0x4903,0x4906,0x4907,0x4908,0x4909):raise ValueError('Unknown escort scalar result')
    return response(mid,_i(error))

def escort_sync(row):
    """490A/3C48E60 flat57B. Status/type values remain native caller inputs."""
    keys=('dart_type','map_id','npc_id','path_id','dart_id','status')
    body=struct.pack('>QQ',_n(row['session_id'],64,False),_n(row['cart_rid'],64,False))
    body+=_i(*(row[k]for k in keys))
    body+=struct.pack('>Biqi',_n(row.get('is_cash',0),8,False),_n(row.get('cash_upgrade_id',0)),
        _n(row.get('cash_value',0),64),_n(row.get('mult_num',1)))
    return response(0x490A,body)

def arrest_scalar(mid,value):
    if mid not in(0x5160,0x5164,0x5165,0x5167,0x516B,0x516C,0x516E):raise ValueError('Unknown arrest scalar result')
    return response(mid,_i(value))

def arrest_member_check(error,members):
    """5162 native3C58720→396D390→396D130: iRet,count,[Q+4u8]."""
    if not isinstance(members,(tuple,list))or len(members)>5:raise ValueError('Arrest native member bound')
    body=_i(error,len(members))
    for m in members:
        body+=struct.pack('>Q4B',_n(m['actor'],64,False),*[_n(m[k],8,False)for k in('remain_times','in_cd','have_item','actor_state')])
    return response(0x5162,body)

def arrest_battle_plane_info(*,group_type,arrest_type,round_number,map_id,map_region_id,x,y,
                              request_id=0,buff_id=0,random_npc,states):
    """5169 BATTLE-only original version2 discriminated union.

    Native3C58930 ->396D9D0 has sevenI32 then play2's threeI32 union.
    Final396DEA0 is fixed fiveI32 state array. No guessed state enum is applied.
    """
    if len(random_npc)!=3 or len(states)!=5:raise ValueError('Arrest original fixed array counts')
    b=bytes([_n(v,8,False)for v in(group_type,arrest_type,round_number)])
    b+=_i(map_id,map_region_id,x,y,request_id,buff_id,2,*random_npc,*states)
    return response(0x5169,b)
