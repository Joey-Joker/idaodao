"""客户端 Tower 命名空间的原生消息格式。"""
import struct
from static.dungeons.entry_protocol import _request
from tianbofu_state import LIMITS

QUERY=0x7fe5
ASSISTANTS=0x7fe7
ENTER=0x7fe9
LEAVE=0x7fec
ASSIST_FLAG=0x7fee
CLAIM=0x7ff1
REQUESTS=frozenset((QUERY,ASSISTANTS,ENTER,LEAVE,ASSIST_FLAG,CLAIM))

def decode(data,mid,actor):
    if mid==ENTER:
        assist,helper,round_no,mode=struct.unpack('>iQii',_request(data,mid,actor,20))
        return dict(assist=assist,helper=helper,round=round_no,mode=mode)
    if mid==CLAIM:
        mode,round_no=struct.unpack('>ii',_request(data,mid,actor,8))
        return dict(mode=mode,round=round_no)
    return struct.unpack('>i',_request(data,mid,actor,4))[0]

def packet(mid,body):return struct.pack('>III',12+len(body),mid,mid)+body

def result(mid,code=0):return packet(mid,struct.pack('>i',code))

def reward_status(progress):
    # Native356F7AC clears a claimed reward to 0; Native35703D8 tests 1.
    return [0 if n in progress['claimed'] else 1 for n in range(1,progress['cleared']+1)]

def query(progress):
    # Native39249E0: 7 integers, two count-governed Q arrays, exactly 3 astInfo.
    body=struct.pack('>7i',progress['assist_flag'],0,0,0,0,0,0)
    for row,limit in zip(progress['modes'],LIMITS):
        # Native356C1D3 advances Cur_round to the next challengeable floor.
        current=row['cleared']+1 if limit else 0
        values=[current,row['cleared_at'],min(current,limit),row['best_time'],row['best_round'],*reward_status(row)]
        if limit:values.append(0)
        body+=struct.pack('>'+str(len(values))+'i',*values)
    return packet(0x7fe6,body)

def assistants(kind):return packet(0x7fe8,struct.pack('>ii',kind,0))

def finished(won,next_round,progress):
    # Native3CB8890 serializes all 510 entries, even on failure.
    statuses=reward_status(progress)
    return packet(0x7feb,struct.pack('>512i',int(won),next_round,*statuses,*([0]*(510-len(statuses)))))

def claimed(mode,round_no,actual=(),*,code=0):
    return packet(0x7ff2,struct.pack('>'+str(4+len(actual))+'i',code,mode,round_no,len(actual),*actual))
