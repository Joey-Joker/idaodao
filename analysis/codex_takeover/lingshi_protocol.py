"""Native stLingshi13+6*N and207F state codecs (CPU-decoder verified)."""
import struct
from skill_protocol import response,request_body

MIX_REQ,MIX_NTF,MIX_CFM,MIX_RSP=range(0x2072,0x2076)

def _int(n,lo,hi):
    if type(n) is not int or not lo<=n<=hi:raise ValueError('Lingshi field bound')
    return n
def validate_item(row):
    """Validate persisted ext5 without normalizing away original state bytes.

    Identify-state is a native u8 enum, not established as boolean. Refining is
    a proven boolean. Cross-check template/main-attr/subentry catalog separately.
    """
    required={'main_attr','refine','identified','lingli','refining','entries'}
    if type(row) is not dict or set(row)!=required:raise ValueError('Lingshi persisted fields')
    if type(row['entries']) is not list or len(row['entries'])>5:raise ValueError('Lingshi subentries')
    for entry in row['entries']:
        if type(entry) is not dict or set(entry)!={'id','refine'}:raise ValueError('Lingshi persisted subentry')
    item(row)
    return row
def item(row):
    subs=row.get('entries',[])
    if len(subs)>5:raise ValueError('Lingshi has at most five subentries')
    result=struct.pack('>iHBiBB',_int(row.get('main_attr',0),0,2**31-1),_int(row.get('refine',0),0,65535),
       _int(row.get('identified',0),0,255),_int(row.get('lingli',0),0,2**31-1),_int(row.get('refining',0),0,1),len(subs))
    for entry in subs:result+=struct.pack('>iH',_int(entry['id'],0,2**31-1),_int(entry.get('refine',0),0,65535))
    return result
def read_item(raw,offset=0):
    if len(raw)-offset<13:raise ValueError('short Lingshi extension')
    main,refine,identified,lingli,refining,count=struct.unpack_from('>iHBiBB',raw,offset)
    if count>5 or len(raw)-offset<13+6*count:raise ValueError('Lingshi subentries')
    entries=[dict(zip(('id','refine'),struct.unpack_from('>iH',raw,offset+13+6*i))) for i in range(count)]
    row=dict(main_attr=main,refine=refine,identified=identified,lingli=lingli,refining=refining,entries=entries)
    item(row)
    return row,offset+13+6*count
def data(progress):
    slots=progress.get('slots',{})
    if len(slots)>12:raise ValueError('Lingshi slot count')
    pending=progress.get('pending_mix')
    mix=bytes(52)
    if pending is not None:
        choices=pending['choices']
        if len(choices)!=3:raise ValueError('Lingshi pending mix requires three choices')
        # stMix_data holds the same new/left/right entries as the initial offer.
        mix=struct.pack('>Bi',1,_int(pending['template_id'],1,2**31-1))
        mix+=b''.join(item(choice) for choice in choices)+struct.pack('>ii',0,0)
    body=bytes(4)+mix+bytes(22)+struct.pack('>i',len(slots))
    for key,value in sorted(slots.items(),key=lambda kv:int(kv[0])):
        body+=struct.pack('>ii',_int(int(key),0,11),_int(value,0,2**31-1))
    return response(0x207f,body)
def decode_request(mid,raw,actor):
    if int.from_bytes(raw[16:24],'big')!=actor:raise ValueError('foreign Lingshi request')
    body=request_body(mid,raw)
    if mid==0x206c:
        if len(body)!=7:raise ValueError('Lingshi forge request length')
        binding,quality,slot,count=struct.unpack('>BBBi',body)
        if binding not in (0,1) or quality not in (1,2,3) or slot>=12 or not 1<=count<=30:raise ValueError('Lingshi forge request bounds')
        return dict(mid=mid,binding=binding,quality=quality,slot=slot,count=count)
    if mid==0x207e:
        if len(body)!=4:raise ValueError('Lingshi query length')
        return dict(mid=mid,value=int.from_bytes(body,'big',signed=True))
    if mid==MIX_REQ:
        if len(body)!=12:raise ValueError('Lingshi mix request length')
        left,right,coins=struct.unpack('>IIi',body)
        if left==right or coins<0:raise ValueError('Lingshi mix input or coin count')
        return dict(mid=mid,left=left,right=right,coins=coins)
    if mid==MIX_CFM:
        if len(body)!=4:raise ValueError('Lingshi mix selection length')
        selection,=struct.unpack('>i',body)
        return dict(mid=mid,selection=_int(selection,0,2))
    if mid==0x207a:
        if len(body)!=1 or body[0]>=12:raise ValueError('Lingshi upgrade slot')
        return dict(mid=mid,slot=body[0])
    return None
def initial(actor,progress):return [data(progress)]
def forge_response(sids=(),bonus_count=0,ret=0):
    """206D: iRet, count<=30, created item SIDs, iXushizhifuCnt.

    The item create/sync must precede this result: native consumer2923A5A
    resolves every SID from the actor inventory before displaying it.
    """
    if len(sids)>30:raise ValueError('Lingshi forge batch capacity')
    body=struct.pack('>ii',_int(ret,-2**31,2**31-1),len(sids))
    for sid in sids:body+=struct.pack('>Q',_int(sid,1,2**64-1))
    return response(0x206d,body+struct.pack('>i',_int(bonus_count,0,2**31-1)))


def mix_preview(template_id,choices,ret=0):
    if len(choices)!=3:raise ValueError('Lingshi mix preview requires three choices')
    body=struct.pack('>ii',_int(ret,-2**31,2**31-1),_int(template_id,0,2**31-1))
    return response(MIX_NTF,body+b''.join(item(choice) for choice in choices))


def mix_result(guid=0,ret=0):
    return response(MIX_RSP,struct.pack('>iQ',_int(ret,-2**31,2**31-1),_int(guid,0,2**64-1)))


def feature_response(slot,level,ret=0):
    return response(0x207b,struct.pack('>iBi',_int(ret,-2**31,2**31-1),_int(slot,0,11),_int(level,0,10)))
