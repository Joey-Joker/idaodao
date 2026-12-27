"""Native Longzhu codecs from original client decoders and receivers.

1998 slot state is shared by Jinggong/Zhuomo/Langwen/Fumo. This codec preserves
explicit supplied fields, including existing Fumo plans. Root owns state,
costs, progression and routing. No grant or mutation is performed here.
Evidence: static/longzhu/{codecs,handlers,equipslot,slot_receiver}_native.txt.
"""
import struct
from skill_protocol import response,request_body

REQUESTS=frozenset((0x1997,0x433a,0x4348,0x8c47,0x8c49,0x8c4b))
SLOT_COUNT=13

def _int(value,lo,hi,label):
    if type(value) is not int or not lo<=value<=hi:raise ValueError('Invalid Longzhu '+label)
    return value

def decode_request(mid,raw,actor):
    if mid not in REQUESTS:return None
    if len(raw)<28 or int.from_bytes(raw[16:24],'big')!=actor:raise ValueError('Foreign Longzhu request')
    body=request_body(mid,raw)
    if mid==0x1997:
        if len(body)!=4:raise ValueError('Longzhu slot query length')
        return dict(action='info',value=struct.unpack('>i',body)[0])
    if mid==0x4348:
        if len(body)==1 and body[0] in (0,1):
            return dict(action='switch_effect',skill_id=0,state=body[0])
        if len(body)==5 and body[4] in (0,1):
            skill_id,state=struct.unpack('>IB',body)
            return dict(action='switch_effect',skill_id=skill_id,state=state)
        raise ValueError('Longzhu effect switch byte')
    if mid==0x8c47:
        if len(body)!=1:raise ValueError('SkillSkin owned query length')
        return dict(action='skill_skin_info')
    if mid==0x8c49:
        if len(body)!=20:raise ValueError('SkillSkin unlock length')
        skin_id,item_id,item_count,exclusive_item_id,exclusive_item_count=struct.unpack('>5i',body)
        return dict(action='skill_skin_unlock',skin_id=skin_id,item_id=item_id,item_count=item_count,
                    exclusive_item_id=exclusive_item_id,exclusive_item_count=exclusive_item_count)
    if mid==0x8c4b:
        if len(body)!=8:raise ValueError('SkillSkin equip length')
        skill_id,skin_id=struct.unpack('>2i',body)
        return dict(action='skill_skin_equip',skill_id=skill_id,skin_id=skin_id)
    if len(body)!=9:raise ValueError('Longzhu upgrade length')
    slot,count,container,position=struct.unpack('>IHBH',body)
    _int(slot,0,12,'slot');_int(count,1,65535,'count')
    return dict(action='upgrade',slot=slot,count=count,material_container=container,material_position=position)

def upgrade_response(slot,ret=0):
    """433B: i32 return +u32 slot. State1998 must be synced separately."""
    return response(0x433b,struct.pack('>iI',_int(ret,-2**31,2**31-1,'return'),_int(slot,0,12,'slot')))

def switch_response(state,ret=0,*,skill_id=0,disabled_skills=()):
    """4349 (WeGame 12-23 unpack 0x56ec60 / receiver 0x3d8f840):
    u32 skill_id + u8 bOpen + i32 iRet + stSkill_switch(u8 mode, u16 count, u32[count]).
    """
    skills=[_int(v,1,2**32-1,'skill switch ID') for v in disabled_skills]
    if len(skills)>256:raise ValueError('Longzhu skill switch limit')
    body=struct.pack('>IBiBH',_int(skill_id,0,2**32-1,'skill_id'),_int(state,0,1,'switch'),
        _int(ret,-2**31,2**31-1,'return'),0,len(skills))
    body+=b''.join(struct.pack('>I',v) for v in skills)
    return response(0x4349,body)

def skill_skin_owned_response(owned_skins,ret=0):
    """8C48 stOwned_rsp (handler 0x1227e40): iRet + iOwned_skin_num + (iSkin_id, iEquipped)[N]."""
    if len(owned_skins)>32:raise ValueError('SkillSkin owned count limit')
    body=struct.pack('>ii',_int(ret,-2**31,2**31-1,'return'),len(owned_skins))
    for row in owned_skins:
        body+=struct.pack('>ii',_int(row['skin_id'],1,2**31-1,'skin_id'),_int(row['equipped'],0,1,'equipped'))
    return response(0x8c48,body)

def skill_skin_unlock_response(skin_id,ret=0):
    """8C4A stUnlock_rsp (handler 0x1227fa0): iSkin_id + iRet."""
    return response(0x8c4a,struct.pack('>ii',_int(skin_id,0,2**31-1,'skin_id'),_int(ret,-2**31,2**31-1,'return')))

def skill_skin_equip_response(skill_id,skin_id,ret=0):
    """8C4C stEquip_rsp (handler 0x1228250): iSkill_id + iSkin_id + iRet."""
    return response(0x8c4c,struct.pack('>iii',_int(skill_id,0,2**31-1,'skill_id'),
        _int(skin_id,0,2**31-1,'skin_id'),_int(ret,-2**31,2**31-1,'return')))

def skill_skin_actor_sync(actor,skill_id,skin_id):
    """DA3/type55 (0x37) stSkill_skin_info (Pack 0x13fca30): iSkill_id + iSkin_id."""
    return response(0xda3,struct.pack('>QBBBii',_int(actor,1,2**64-1,'actor'),1,0,55,
        _int(skill_id,1,2**31-1,'skill_id'),_int(skin_id,0,2**31-1,'skin_id')))

def teji_sync(actor,state,teji_ids,*,disabled_skills=()):
    """DA3/type40: native actor Teji effect/decorator initialization.

    state is the original bOpen byte:0 permits applying the provided IDs,
    nonzero skips them (1A66A62); despite its name it acts as the disable byte.
    IDs are original EquipTeJiTable main row IDs, not BehaviorDeco IDs. The
    native target resolver2A0EF00 uses the main-row index built from world980.
    Caller must derive them from actual saved active slot progress.
    """
    _int(actor,1,2**64-1,'actor');_int(state,0,1,'effect state')
    if type(teji_ids) is not list or len(teji_ids)>24:raise ValueError('Longzhu effect list')
    for value in teji_ids:_int(value,1,65535,'effect Teji ID')
    if len(set(teji_ids))!=len(teji_ids):raise ValueError('Duplicate Longzhu effect ID')
    skills=[_int(v,1,2**32-1,'skill switch ID') for v in disabled_skills]
    if len(skills)>256:raise ValueError('Longzhu skill switch limit')
    # WeGame 2026-12-23 stTeji_info (0x13f7320) inserts stSkill_switch (u8 mode + u16 count + u32[])
    # between bOpen (state) and bNum (len(teji_ids)).
    body=struct.pack('>QBBBBBH',actor,1,0,40,state,0,len(skills))
    body+=b''.join(struct.pack('>I',v) for v in skills)
    body+=bytes([len(teji_ids)])
    body+=b''.join(struct.pack('>H',value) for value in teji_ids)
    return response(0xda3,body)

def _pairs(rows,size,maximum,label):
    if type(rows) is not list or len(rows)>maximum:raise ValueError('Longzhu '+label+' count')
    result=b''
    for row in rows:
        if not isinstance(row,(list,tuple)) or len(row)!=size:raise ValueError('Longzhu '+label+' shape')
        result+=struct.pack('>'+str(size)+'i',*[_int(v,-2**31,2**31-1,label) for v in row])
    return result

def fumo(plans):
    """Original <=2 PVP plans, <=2 subpositions, <=10 sets/spares each.

    A set is [gongli,attr_id,next_gongli,next_attr_id,luck]; a spare is
    [gongli,attr_id]. Codecs39194B0/3919240/3918FC0 establish the hierarchy.
    """
    if type(plans) is not list or len(plans)>2:raise ValueError('Longzhu Fumo plan count')
    result=bytes([len(plans)])
    for plan in plans:
        if type(plan) is not list or len(plan)>2:raise ValueError('Longzhu Fumo subposition count')
        result+=bytes([len(plan)])
        for sub in plan:
            if type(sub) is not dict or set(sub)-{'level','sets','spares'}:raise ValueError('Longzhu Fumo fields')
            sets=sub.get('sets',[]);spares=sub.get('spares',[])
            a=_pairs(sets,5,10,'Fumo set');b=_pairs(spares,2,10,'Fumo spare')
            result+=struct.pack('>ii',_int(sub.get('level',0),-2**31,2**31-1,'Fumo level'),len(sets))+a+bytes([len(spares)])+b
    return result

def slot_row(row):
    allowed={'zhuomo_level','zhuomo_exp','jinggong_level','jinggong_exp','langwen','teji_id','teji_exp','fumo'}
    if type(row) is not dict or set(row)-allowed:raise ValueError('Unsupported Longzhu shared-slot fields')
    langwen=row.get('langwen',[])
    if type(langwen) is not list or len(langwen)>8:raise ValueError('Langwen slot count')
    result=struct.pack('>HIHI',
        _int(row.get('zhuomo_level',0),0,65535,'Zhuomo level'),_int(row.get('zhuomo_exp',0),0,2**32-1,'Zhuomo exp'),
        _int(row.get('jinggong_level',0),0,65535,'Jinggong level'),_int(row.get('jinggong_exp',0),0,2**32-1,'Jinggong exp'))
    result+=bytes([len(langwen)])
    result+=_pairs(langwen,2,8,'Langwen')
    return result+struct.pack('>II',_int(row.get('teji_id',0),0,2**32-1,'Teji ID'),
        _int(row.get('teji_exp',0),0,2**32-1,'Teji exp'))+fumo(row.get('fumo',[]))

def slot_info(slots,*,jinggong_cd=0,zhuomo_cd=0,cur_fumo_plan=0,fumo_has_delete=0,teji_has_delete=0):
    """1998 original max13 sequential slots; empty slot state is explicit.

    No iRet prefix exists. Count is u8; rows have variable Langwen/Fumo data.
    Caller should send the complete preserved current slot set rather than a
    sparse update because the native manager rebuilds its map from this frame.
    """
    if type(slots) is not list or len(slots)>SLOT_COUNT:raise ValueError('Longzhu shared slot count')
    body=bytes([len(slots)])+b''.join(slot_row(row) for row in slots)
    body+=struct.pack('>iiBBB',_int(jinggong_cd,-2**31,2**31-1,'Jinggong CD'),
        _int(zhuomo_cd,-2**31,2**31-1,'Zhuomo CD'),_int(cur_fumo_plan,0,255,'Fumo plan'),
        _int(fumo_has_delete,0,255,'Fumo deleted flag'),_int(teji_has_delete,0,255,'Teji deleted flag'))
    return response(0x1998,body)

def read_slot_info(body):
    """Decode the1998 body for lossless validation/preservation by its owner."""
    if type(body) is not bytes:raise ValueError('Longzhu slot body must be bytes')
    offset=0
    def take(fmt):
        nonlocal offset
        count=struct.calcsize('>'+fmt)
        if len(body)-offset<count:raise ValueError('Truncated Longzhu slot body')
        row=struct.unpack_from('>'+fmt,body,offset);offset+=count
        return row[0] if len(row)==1 else row
    def read_fumo():
        plans=[];count=take('B');_int(count,0,2,'Fumo plan count')
        for _ in range(count):
            plan=[];subcount=take('B');_int(subcount,0,2,'Fumo subposition count')
            for _ in range(subcount):
                level,n=take('ii');_int(n,0,10,'Fumo set count')
                sets=[list(take('5i')) for _ in range(n)]
                n=take('B');_int(n,0,10,'Fumo spare count')
                plan.append(dict(level=level,sets=sets,spares=[list(take('2i')) for _ in range(n)]))
            plans.append(plan)
        return plans
    count=take('B');_int(count,0,13,'slot count');slots=[]
    for _ in range(count):
        zlevel,zexp,jlevel,jexp=take('HIHI')
        n=take('B');_int(n,0,8,'Langwen count')
        langwen=[list(take('ii')) for _ in range(n)]
        teji_id,teji_exp=take('II')
        slots.append(dict(zhuomo_level=zlevel,zhuomo_exp=zexp,jinggong_level=jlevel,jinggong_exp=jexp,
            langwen=langwen,teji_id=teji_id,teji_exp=teji_exp,fumo=read_fumo()))
    jcd,zcd,plan,fdelete,tdelete=take('iiBBB')
    if offset!=len(body):raise ValueError('Unexpected Longzhu slot tail')
    return dict(slots=slots,jinggong_cd=jcd,zhuomo_cd=zcd,cur_fumo_plan=plan,fumo_has_delete=fdelete,teji_has_delete=tdelete)
