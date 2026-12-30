"""Original shop personal-limit snapshot, not a stock-list delta.

37DD/action7 ->3A65560; row decoder3A65230/debug3A653B0.
32D71F0 replaces the entire cached list then emits LIMIT_INFO_UPDATE.
"""
import struct
from native_items import response
from skill_protocol import request_body

FIELDS=('iSiid','dwCount','iRefresh','iLast_refresh','iStock')

def personal_limits(rows):
    rows=tuple(rows)
    if len(rows)>5000:raise ValueError('original personal-limit array5000')
    seen=set();body=b'\x07'+struct.pack('>i',len(rows))
    for row in rows:
        if type(row)is not dict or set(row)!=set(FIELDS):raise ValueError('complete original personal-limit row')
        sid=row['iSiid']
        if type(sid)is not int or not 0<sid<2**31 or sid in seen:raise ValueError('unique positive shelf ID')
        seen.add(sid)
        if type(row['dwCount'])is not int or not 0<=row['dwCount']<2**32:raise ValueError('personal purchase U32')
        if any(type(row[k])is not int or not -(2**31)<=row[k]<2**31 for k in FIELDS[2:]):raise ValueError('personal-limit I32 fields')
        body+=struct.pack('>iIiii',*(row[k]for k in FIELDS))
    return response(0x37dd,body)

def is_limit_request(inner,actor):
    # Original3A62F10 tag7 ->38F24D0 reads I32 iReserved after the tag.
    # Login sends zero; actual shop UI also sends0x000cf627 and2. The native
    # decoder accepts an opaque signed32 iReserved. It neither selects rows
    # nor authorizes purchases: every accepted query returns the same complete
    # current actor snapshot. Never interpret it as a quota or page selector.
    body=request_body(0x37de,inner)
    if len(body)not in(1,5)or body[:1]!=b'\x07':raise ValueError('original shop limit request1B/5B')
    if type(actor)is not int or not 0<actor<2**64 or int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('shop limit request owner')
    return True
