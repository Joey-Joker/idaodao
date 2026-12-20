"""Audited legacy ACUPOINT wire codec; distinct from modern QIAOXUE.

Native union39929B0, INFO3989600/3987C80, upgrade3989A30/3989C80.
These helpers encode state only; no default node unlocks or forged success.
"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset((0x4566,0x4588,0x458a,0x458c,0x458e,0x4590,0x4592,0x45a7,0x45a9))
def uint(value,bits):
    if type(value) is not int or not 0<=value<2**bits:raise ValueError('ACUPOINT uint bound')
    return value
def name_bytes(value):
    value=value.encode('utf-8') if isinstance(value,str) else value
    if not isinstance(value,bytes) or b'\0' in value or len(value)>35:raise ValueError('page name bound')
    value+=b'\0';return struct.pack('>I',len(value))+value
def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('ACUPOINT actor mismatch')
    if mid in (0x4588,0x458a):
        if len(body)!=4:raise ValueError('ACUPOINT request length')
        return dict(action='info' if mid==0x4588 else 'unlock',value=struct.unpack('>i',body)[0])
    if mid==0x4566:
        if len(body)<1:raise ValueError('ACUPOINT batch upgrade length')
        count=body[0]
        if not 1<=count<=200 or len(body)!=1+6*count:raise ValueError('ACUPOINT batch upgrade count')
        items=[dict(action='upgrade',type=k,channel=ch,position=pos,cost_bag=bag,cost_position=cpos)
               for k,ch,pos,bag,cpos in struct.iter_unpack('>BBBBH',body[1:])]
        if len({item['type'] for item in items})!=1:raise ValueError('ACUPOINT batch mixed type')
        return dict(action='batch_upgrade',type=items[0]['type'],items=items)
    if mid==0x458c:
        if len(body)!=6:raise ValueError('ACUPOINT upgrade length')
        kind,channel,position,bag,cost_position=struct.unpack('>BBBBH',body)
        return dict(action='upgrade',type=kind,channel=channel,position=position,cost_bag=bag,cost_position=cost_position)
    if mid==0x458e:
        if len(body)!=5:raise ValueError('ACUPOINT place length')
        bag,bag_position,channel,position=struct.unpack('>BHBB',body)
        return dict(action='gem_place',bag=bag,bag_position=bag_position,channel=channel,position=position)
    if mid==0x4590:
        if len(body)!=2:raise ValueError('ACUPOINT take length')
        return dict(action='gem_take',channel=body[0],position=body[1])
    if mid==0x45a7:
        if len(body)<6:raise ValueError('ACUPOINT gem upgrade length')
        position,n=struct.unpack_from('>HH',body)
        if n>350 or len(body)<6+2*n:raise ValueError('ACUPOINT gem feed count')
        gems=list(struct.unpack_from('>'+str(n)+'H',body,4)) if n else []
        offset=4+2*n;count=struct.unpack_from('>H',body,offset)[0];offset+=2
        if count>464 or len(body)!=offset+4*count:raise ValueError('ACUPOINT gem item count')
        items=[dict(slot=slot,count=amount) for slot,amount in struct.iter_unpack('>HH',body[offset:])]
        if len(set(gems))!=n or len({r['slot'] for r in items})!=count or any(r['count']==0 for r in items):raise ValueError('ACUPOINT duplicate/empty feed')
        return dict(action='gem_upgrade',position=position,gems=gems,items=items)
    if mid==0x4592:
        if len(body)!=2:raise ValueError('ACUPOINT page length')
        return dict(action='page_switch',type=body[0],page=body[1])
    if len(body)<7:raise ValueError('ACUPOINT page name length')
    count=struct.unpack_from('>I',body,2)[0]
    if not 1<=count<=36 or len(body)!=6+count or body[-1]!=0 or b'\0' in body[6:-1]:raise ValueError('ACUPOINT page name bound')
    return dict(action='page_name',type=body[0],page=body[1],name=body[6:-1].decode('utf-8'))

def build_info(progress,*,error=0,dual=0):
    """Legacy complete INFO, preserving gem/select lists from saved state.

    progress: page/current, pages[names], recycle_exp, mist[16], locks[160],
    point, cd_time, cd_lock, nodes[{channel,position,level}], hide.
    No actor RID occurs in this native message body.
    """
    pages=progress.get('pages',['经脉一']);current=progress.get('page',0)
    if not 1<=len(pages)<=10 or not 0<=current<len(pages):raise ValueError('ACUPOINT pages')
    mist=bytes(progress.get('mist',[0]*16));locks=bytes(progress.get('locks',[0]*160))
    if 'unlocked_locks' in progress:
        mask=[0]*160
        for lock_id in progress['unlocked_locks']:
            if type(lock_id) is not int or not 1<=lock_id<=1280:raise ValueError('Invalid unlocked lock ID')
            index=lock_id-1;mask[index//8]|=1<<(index%8)
        locks=bytes(mask)
    if len(mist)!=16 or len(locks)!=160:raise ValueError('ACUPOINT mask size')
    nodes=progress.get('nodes',[])
    if not isinstance(nodes,list) or len(nodes)>300:raise ValueError('ACUPOINT node count')
    body=bytes([current,len(pages)])+b''.join(name_bytes(p) for p in pages)
    body+=struct.pack('>i',progress.get('recycle_exp',0))+mist+locks
    body+=struct.pack('>iiBi',progress.get('point',0),progress.get('cd_time',0),uint(progress.get('cd_lock',0),8),len(nodes))
    keys=set()
    for row in nodes:
        key=(uint(row['channel'],8),uint(row['position'],8))
        if key in keys:raise ValueError('duplicate ACUPOINT position')
        keys.add(key);body+=bytes([*key,uint(row['level'],8)])
    selections=progress.get('selections',[[] for _ in pages])
    if len(selections)!=len(pages):raise ValueError('ACUPOINT selection pages')
    for selected in selections:
        if len(selected)>90:raise ValueError('ACUPOINT selection count')
        keys=set();body+=bytes([len(selected)])
        for row in selected:
            key=(uint(row['channel'],8),uint(row['position'],8))
            if key in keys:raise ValueError('ACUPOINT duplicate selection')
            keys.add(key);body+=struct.pack('>BBH',*key,uint(row['group'],16))
    gems=progress.get('gems',[])
    if len(gems)>350 or len({g['position'] for g in gems})!=len(gems):raise ValueError('ACUPOINT gem bag count/duplicate')
    body+=struct.pack('>i',len(gems))+b''.join(gem_bytes(g) for g in gems)+bytes([uint(progress.get('hide',0),8)])
    return response(0x4589,struct.pack('>iB',error,uint(dual,8))+body)

def build_upgrade(request,*,error,node_id=0,point_left=0,cd_time=0,reset_xiuwei=0):
    return response(0x458d,struct.pack('>iBBBBHiiiQ',error,uint(request['type'],8),uint(request['channel'],8),
        uint(request['position'],8),uint(request['cost_bag'],8),uint(request['cost_position'],16),node_id,point_left,cd_time,uint(reset_xiuwei,64)))
def build_batch_upgrade(error=0):return response(0x4567,struct.pack('>i',error))
def build_unlock(lock_id,error):return response(0x458b,struct.pack('>ii',error,lock_id))

def build_empty_offline_condition_state():
    from achievement_protocol import build_initial
    return build_initial({})

def build_level_condition_refresh():
    """1D79 ACHV_REQ_CLEAR_SYNC, original condition ID1 (character level).

    Native3BF7D30 decodes count:i32 + IDs:u32[], max200. Handler224CB10
    re-evaluates original conditions against the real character; it does not
    grant levels or set any unlocked bits. Send after complete4589 so saved
    masks and slot configuration are available. First login0->level does not
    run the native nonzero-level-increase event, and the new GFX page does
    not call the old page's eligibility rebuild.
    """
    from achievement_protocol import build_requirement_refresh
    return build_requirement_refresh((1,))

def gem_bytes(gem):
    """3987560: bagpos16,10 page attachments,group16/level8,exp32,trade32."""
    attached=gem.get('attachments',[[0,0] for _ in range(10)])
    if len(attached)!=10 or any(len(pair)!=2 for pair in attached):raise ValueError('ACUPOINT gem attachments')
    return (struct.pack('>H',uint(gem['position'],16))+bytes(uint(v,8) for pair in attached for v in pair)
            +struct.pack('>HBii',uint(gem['group'],16),uint(gem['level'],8),gem.get('exp',0),gem.get('trade_forbid',0)))

def build_gem_update(gem,update_type):
    return response(0x4598,gem_bytes(gem)+struct.pack('>i',update_type))

def build_gem_attachment(request,node_id,error=0):
    mid=0x458f if request['action']=='gem_place' else 0x4591
    return response(mid,struct.pack('>iBBi',error,uint(request['channel'],8),uint(request['position'],8),node_id))

def build_gem_upgrade(error=0):return response(0x45a8,struct.pack('>i',error))

def build_page_switch(kind,page,error=0):
    return response(0x4593,struct.pack('>BBi',uint(kind,8),uint(page,8),error))

def build_page_name(kind,page,name,error=0):
    return response(0x45aa,bytes([uint(kind,8),uint(page,8)])+name_bytes(name)+struct.pack('>i',error))

def build_xiuwei_sync(balance):
    """D39: soleu64 balance, implicit own actor (native1D227F0 ->data+215).

    This quiet full sync avoids fabricating D3B reward/change-source metadata.
    """
    return response(0xd39,struct.pack('>Q',uint(balance,64)))

def initial(actor,progress):
    uint(actor,64)
    return [build_info(progress),build_level_condition_refresh()]
