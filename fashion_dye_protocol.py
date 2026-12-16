"""Native 392D9C0 dye union, 392DC50 wardrobe record and 48A action 5."""
import math,struct
from build_create_role_probe import Reader
from native_items import response

def read_dye(reader):
    start=reader.pos;kind=reader.number('B')
    result={'type':kind}
    if kind==1:
        result['bits']=reader.number('B')
        result['values']=struct.unpack('>4f',reader.take(16))
        if result['bits']&~15 or not all(math.isfinite(v)for v in result['values']):raise ValueError('Invalid basic dye')
    elif kind==2:
        result['config']=reader.number('i');result['bling']=reader.take(21)
    elif kind==3:
        result['prefab']=reader.number('H');result['scheme']=reader.number('H')
        count=reader.number('i')
        if not 0<=count<=3:raise ValueError('Dye area count')
        result['areas']=tuple(reader.number('h')for _ in range(count))
        count=reader.number('i')
        if not 0<=count<=12:raise ValueError('Dye value count')
        result['values']=reader.take(count)
    elif kind==4:result['hair']=reader.take(39)
    elif kind==5:result['bling']=reader.take(21)
    elif kind!=0:raise ValueError('Unknown native dye type')
    result['building']=reader.number('Q');result['building_slot']=reader.number('i')
    result['wire']=reader.data[start:reader.pos]
    return result

def decode_dye(wire):
    reader=Reader(wire);out=read_dye(reader);reader.end();return out

EMPTY_DYE=bytes(13)
TIE_UNIT=struct.Struct('>BiBBBBHHHHBH')
EMPTY_TIE_DYE=bytes(2*TIE_UNIT.size)

def encode_record(fashion_id,record):
    current=bytes.fromhex(record['current']);decode_dye(current)
    slots=record['saved']
    if len(slots)!=16:raise ValueError('Dye saved slot count')
    result=struct.pack('>iB',fashion_id,record['flag'])+current
    for slot in slots:
        wire=EMPTY_DYE if slot is None else bytes.fromhex(slot);decode_dye(wire)
        result+=bytes([int(slot is not None)])+wire
    return result

def encode_records(records):
    return struct.pack('>i',len(records))+b''.join(encode_record(fid,r)for fid,r in sorted(records.items()))

def decode_dye_request(inner,actor):
    if len(inner)<56 or struct.unpack_from('>II',inner)!=(len(inner),0x48a):raise ValueError('Dye request envelope')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=0x48a:raise ValueError('Dye request identity')
    reader=Reader(inner[28:])
    if reader.number('B')!=5:raise ValueError('Not a dye request')
    count=reader.number('i')
    if not 1<=count<=5:raise ValueError('Dye fashion count')
    ids=tuple(reader.number('i')for _ in range(count))
    if len(set(ids))!=count or any(fid<=0 for fid in ids):raise ValueError('Dye fashion IDs')
    index=reader.number('i');restore=reader.number('B');save=reader.number('B')
    if index<0 or restore not in(0,1)or save not in(0,1):raise ValueError('Dye set/flags')
    dye=read_dye(reader);client_data=reader.number('i');reader.end()
    if dye['building']or dye['building_slot']:raise ValueError('Building dye is not wardrobe dye')
    return dict(action=5,fashion_ids=ids,fashion_set_id=index,restore=restore,save=save,dye=dye,client_data=client_data)

def build_dye_result(client_data,error=0):
    # 3AF9EA3: stRsp_dye contains only reserved:i32; outer error precedes action.
    return response(0x48b,struct.pack('>iBii',error,5,0,client_data))

def decode_tie_dye(wire):
    if len(wire)!=len(EMPTY_TIE_DYE):raise ValueError('Invalid dye pattern length')
    units=tuple(TIE_UNIT.iter_unpack(wire))
    if any(unit[0] not in (0,1) for unit in units):raise ValueError('Invalid dye pattern presence')
    return units

def decode_tie_dye_request(inner,actor):
    if len(inner)<87 or struct.unpack_from('>II',inner)!=(len(inner),0x48a):raise ValueError('Pattern dye request envelope')
    if struct.unpack_from('>QI',inner,16)!=(actor,0x48a):raise ValueError('Pattern dye request identity')
    reader=Reader(inner[28:])
    if reader.number('B')!=11:raise ValueError('Not a pattern dye request')
    count=reader.number('i')
    if not 1<=count<=5:raise ValueError('Pattern dye fashion count')
    ids=tuple(reader.number('i') for _ in range(count))
    if len(set(ids))!=count or any(fid<=0 for fid in ids):raise ValueError('Pattern dye fashion IDs')
    group,restore,save=reader.number('i'),reader.number('B'),reader.number('B')
    if group<=0 or restore not in (0,1) or save not in (0,1):raise ValueError('Pattern dye set or flags')
    units=decode_tie_dye(reader.take(len(EMPTY_TIE_DYE)))
    callback=reader.number('i');reader.end()
    return dict(fashion_ids=ids,fashion_set_id=group,restore=bool(restore),save=bool(save),units=units,client_data=callback)

def build_tie_dye_result(client_data,error=0):
    return response(0x48b,struct.pack('>iBii',error,11,error,client_data))

def encode_tie_records(records):
    rows=[]
    for fid,record in sorted(records.items()):
        current=bytes.fromhex(record['current']);decode_tie_dye(current)
        slots=record['saved']
        if len(slots)!=16:raise ValueError('Pattern dye saved slot count')
        rows.append(struct.pack('>iB',fid,int(current!=EMPTY_TIE_DYE))+current)
        rows.extend(bytes([slot is not None])+(EMPTY_TIE_DYE if slot is None else bytes.fromhex(slot)) for slot in slots)
    return struct.pack('>i',len(records))+b''.join(rows)

def encode_equip_dyes(records,tie_records=()):
    if len(records)>5 or len(tie_records)>5:raise ValueError('Equipped dye count')
    dyes=b''.join(struct.pack('>iB',position,flag)+wire for position,flag,wire in records)
    ties=b''.join(struct.pack('>iB',position,flag)+wire for position,flag,wire in tie_records)
    return bytes([len(records)])+dyes+bytes([len(tie_records)])+ties

def read_equip_dyes(reader):
    count=reader.number('B')
    if count>5:raise ValueError('Equipped dye count')
    rows=[]
    for _ in range(count):
        fid=reader.number('i');index=reader.number('B');dye=read_dye(reader)
        rows.append((fid,index,dye['wire']))
    count=reader.number('B')
    if count>5:raise ValueError('Equipped pattern dye count')
    ties=[]
    for _ in range(count):
        position=reader.number('i');flag=reader.number('B');wire=reader.take(len(EMPTY_TIE_DYE))
        decode_tie_dye(wire)
        ties.append((position,flag,wire))
    return rows,ties
