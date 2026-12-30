"""Audited native FASHION 48A collect request and 48B result codecs.

This module neither consumes bag items nor grants wardrobe entries itself.
The transaction owner must verify the material-to-fashion resource mapping,
save the consumed item and collected fashion together, then send these packets.
"""
import struct
from native_items import response


def decode_collect_request(inner, actor):
    """48A action1, 3AF92E0 case1 stReq_collect /3AF72D0.

    Body is action:u8,container:u8,slot:u16,client_data:i32. The final
    client data is outside the action union (3AF9B16), not a material count.
    """
    if len(inner)!=36 or struct.unpack_from('>II',inner)!=(36,0x48a):
        raise ValueError('fashion request envelope')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=0x48a:
        raise ValueError('fashion request identity')
    action,container,slot,client_data=struct.unpack_from('>BBHi',inner,28)
    if action!=1:
        raise ValueError('not a fashion collect request')
    return dict(action=action,container=container,position=slot,client_data=client_data)


def build_collect_result(fashion_id, client_data, *, expire=0, notify=0, error=0):
    """48B action1, 3AF7360 stRsp_collect within outer3AFA840.

    error:i32,type:u8,fashionID:i32,expire:i32,notify:u8,client_data:i32.
    Expire0 matches the permanent-unlocked default in22ACCF0.
    """
    for value,name in ((fashion_id,'fashion id'),(client_data,'client data'),(expire,'expire'),(error,'error')):
        if type(value) is not int or not -2**31<=value<2**31:raise ValueError(name)
    if type(notify) is not int or notify not in (0,1):raise ValueError('notify')
    if error==0 and fashion_id<=0:raise ValueError('successful fashion id')
    return response(0x48b,struct.pack('>iBiiBi',error,1,fashion_id,expire,notify,client_data))


def decode_set_wire(data):
    """393BC10 wire set; name is BEu32 length including a terminal NUL.

    Native name[32] is the decoded memory capacity, not the wire length.
    393BCBE/BCF5/BD04 require a length in1..32;393BD2D..BD63 require exactly
    one terminal NUL and no earlier NUL. All subsequent offsets are dynamic.
    """
    data=bytes(data)
    if len(data)<433:raise ValueError('fashion set length')
    name_length=struct.unpack_from('>I',data,140)[0]
    if not 1<=name_length<=32:raise ValueError('fashion set name length')
    name_end=144+name_length
    name=data[144:name_end]
    if len(name)!=name_length or name[-1]!=0 or b'\0' in name[:-1]:
        raise ValueError('fashion set name termination')
    adjustment_offset=name_end+280
    if adjustment_offset+8>len(data):raise ValueError('fashion set length')
    adjustments=struct.unpack_from('>i',data,adjustment_offset)[0]
    face_offset=adjustment_offset+4+18*adjustments
    if not 0<=adjustments<=8 or len(data)!=face_offset+4:
        raise ValueError('fashion adjustment count/length')
    return dict(fashion_ids=struct.unpack_from('>35i',data),name=name[:-1],
                dye=struct.unpack_from('>35i',data,name_end),
                tie_dye=struct.unpack_from('>35i',data,name_end+140),
                adjustment_count=adjustments,adjustments=data[adjustment_offset+4:face_offset],
                face_model_slot=struct.unpack_from('>i',data,face_offset)[0])


def validate_set_wire(data):
    data=bytes(data)
    decode_set_wire(data)
    return data


def build_set_wire(fashion_ids=None, *, name=b'', dye=None, tie_dye=None, face_model_slot=0):
    """Empty dye/adjustment setup. Native fashion slot indices are0..34.

    IDs are wardrobe FashionTable IDs, never raw equipment template IDs.
    """
    rows=[(0,)*35 if x is None else tuple(x) for x in (fashion_ids,dye,tie_dye)]
    if any(len(x)!=35 for x in rows):raise ValueError('fashion slots')
    if isinstance(name,str):name=name.encode('utf-8')
    if not isinstance(name,bytes) or len(name)>31 or b'\0' in name:raise ValueError('fashion name')
    try:
        data=struct.pack('>35iI',*rows[0],len(name)+1)+name+b'\0'
        data+=struct.pack('>72i',*rows[1],*rows[2],0,face_model_slot)
    except (struct.error,TypeError):raise ValueError('fashion set value') from None
    return validate_set_wire(data)


def decode_fashion_request(inner,actor):
    """Only audited collect1,save-set2,equip-set3; unknown actions are rejected."""
    if len(inner)<33 or struct.unpack_from('>II',inner)!=(len(inner),0x48a):raise ValueError('fashion envelope')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=0x48a:raise ValueError('fashion identity')
    action=inner[28]
    if action==1:return decode_collect_request(inner,actor)
    if action not in (2,3):raise ValueError('fashion action unsupported')
    index=inner[29]
    if not (1<=index<=30 if action==2 else 0<=index<=30):raise ValueError('fashion set index')
    if action==3:
        if len(inner)!=34:raise ValueError('equip-set length')
        return dict(action=3,set_index=index,client_data=struct.unpack_from('>i',inner,30)[0])
    data=validate_set_wire(inner[30:-4])
    return dict(action=2,set_index=index,set_wire=data,fashion_ids=struct.unpack_from('>35i',data),
                client_data=struct.unpack_from('>i',inner,len(inner)-4)[0])


def build_set_result(set_index,set_wire,client_data=0,error=0):
    if type(set_index) is not int or not 1<=set_index<=30:raise ValueError('fashion set index')
    data=validate_set_wire(set_wire)
    return response(0x48b,struct.pack('>iBB',error,2,set_index)+data+struct.pack('>i',client_data))


def build_equip_result(set_index,client_data=0,error=0):
    if type(set_index) is not int or not 0<=set_index<=30:raise ValueError('fashion set index')
    # 2A2B2D4 ->22AF010 ->22AFB50 ->2577AA0 changes the local avatar.
    return response(0x48b,struct.pack('>iBBi',error,3,set_index,client_data))


ADVANCE, ADVANCE_INFO = 9, 10
UPGRADE, UPGRADE_INFO = 7, 8
RENEW = 12
SET_UPGRADE = 17


def decode_upgrade_request(inner, actor):
    """48A actions 7/8 share iFashion_id and the outer callback."""
    if len(inner) != 37 or struct.unpack_from('>II', inner) != (37, 0x48a):
        raise ValueError('fashion upgrade envelope')
    if struct.unpack_from('>QI', inner, 16) != (actor, 0x48a):
        raise ValueError('fashion upgrade actor')
    action, fashion_id, callback = struct.unpack_from('>Bii', inner, 28)
    if action not in (UPGRADE, UPGRADE_INFO):
        raise ValueError('fashion upgrade action')
    return action, fashion_id, callback


def build_upgrade_result(action, fashion_id, value, limit_or_expiry, callback, *, error=0):
    # 48B/stRsp_upgrade: old ID, new ID (zero on a missed roll), expiry.
    # 48B/stUpgrade_info_rsp: old ID, current attempts, maximum attempts.
    return response(0x48b, struct.pack('>iBiiii', error, action, fashion_id, value, limit_or_expiry, callback))


def decode_renew_request(inner, actor):
    """48A action 12: selected FashionRenewRes fashion ID and renewal row ID."""
    if len(inner) != 41 or struct.unpack_from('>II', inner) != (41, 0x48a):
        raise ValueError('fashion renew envelope')
    if struct.unpack_from('>QI', inner, 16) != (actor, 0x48a):
        raise ValueError('fashion renew actor')
    action, fashion_id, renew_id, callback = struct.unpack_from('>Biii', inner, 28)
    if action != RENEW:
        raise ValueError('fashion renew action')
    return fashion_id, renew_id, callback


def build_renew_result(fashion_id, callback, *, error=0):
    return response(0x48b, struct.pack('>iBiii', error, RENEW, fashion_id, 0, callback))


def decode_set_upgrade_request(inner, actor):
    """48A action 17 stReq_fashion_set_upgrade: iFashion_set_id and client data."""
    if len(inner) != 37 or struct.unpack_from('>II', inner) != (37, 0x48a):
        raise ValueError('fashion set upgrade envelope')
    if struct.unpack_from('>QI', inner, 16) != (actor, 0x48a):
        raise ValueError('fashion set upgrade actor')
    action, fashion_set_id, client_data = struct.unpack_from('>Bii', inner, 28)
    if action != SET_UPGRADE:
        raise ValueError('fashion set upgrade action')
    return dict(action=action, fashion_set_id=fashion_set_id, client_data=client_data)


def build_set_upgrade_result(fashion_set_id, upgrade_fashion_set_id, client_data, *, error=0):
    """48B action 17 stRsp_fashion_set_upgrade: iFashion_set_id,iUpgrade_fashion_set_id."""
    for value, name in ((fashion_set_id, 'fashion set id'), (upgrade_fashion_set_id, 'upgrade fashion set id'),
                        (client_data, 'client data'), (error, 'error')):
        if type(value) is not int or not -2**31 <= value < 2**31:
            raise ValueError(name)
    return response(0x48b, struct.pack('>iBiii', error, SET_UPGRADE, fashion_set_id,
                                       upgrade_fashion_set_id, client_data))


def decode_advance_request(inner, actor):
    # Native 3AF99C0, whose two actions both decode the same i32 payload.
    if len(inner) != 37 or struct.unpack_from('>II', inner) != (37, 0x48a):
        raise ValueError('fashion growth envelope')
    if struct.unpack_from('>QI', inner, 16) != (actor, 0x48a):
        raise ValueError('fashion growth actor')
    action, fashion_id, client_data = struct.unpack_from('>Bii', inner, 28)
    if action not in (ADVANCE, ADVANCE_INFO):
        raise ValueError('fashion growth action')
    return action, fashion_id, client_data


def build_advance_result(action, fashion_id, progress, client_data, *, gained=0, error=0):
    # Native 3AFA730, action 9 includes new fashion ID and gain before progress.
    if action == ADVANCE:
        body = struct.pack('>iBiiiii', error, action, fashion_id, 0, gained, progress, client_data)
    else:
        body = struct.pack('>iBiii', error, action, fashion_id, progress, client_data)
    return response(0x48b, body)


def build_wardrobe_info(owned=(), *, sets=None,selected=0,locked=None,dyes=None,tie_dyes=None):
    """Native48C absolute wardrobe/dye snapshot, decoder3AFA990.

    owned=(FashionTable id,expiry) pairs. Resets favorites and interactions;
    use only where those features have not been implemented in local state.
    sets maps one-based indices1..30 to native set_wire bytes. Only first set
    is unlocked by default; caller can preserve explicit native unlock flags.
    The fixed 10000-slot bitset/expiry/interact arrays have no count prefix.
    """
    if type(selected) is not int or not 0<=selected<=30:raise ValueError('selected set')
    bitset=bytearray(1250);expiry=[0]*10000;seen=set()
    for fashion_id,expire in owned:
        if type(fashion_id) is not int or not 0<fashion_id<10000 or fashion_id in seen:raise ValueError('owned fashion id')
        if type(expire) is not int or not -2**31<=expire<2**31:raise ValueError('fashion expiry')
        seen.add(fashion_id);bitset[fashion_id//8]|=1<<(fashion_id%8);expiry[fashion_id]=expire
    sets={} if sets is None else dict(sets)
    if any(type(i) is not int or not 1<=i<=30 for i in sets):raise ValueError('fashion set index')
    locked=(0,)+(1,)*29 if locked is None else tuple(locked)
    if len(locked)!=30 or any(type(x) is not int or x not in (0,1) for x in locked):raise ValueError('set unlock flags')
    wardrobe=bytes(bitset)+struct.pack('>10000i',*expiry)+bytes(10000*12)
    from fashion_dye_protocol import encode_records,encode_tie_records
    wardrobe+=encode_records({}if dyes is None else dyes)+encode_tie_records({}if tie_dyes is None else tie_dyes)+bytes(9+4)
    # Runtime wardrobe extension count0.
    wardrobe+=bytes(4)+bytes([selected])
    empty=build_set_wire()
    for index in range(1,31):wardrobe+=validate_set_wire(sets.get(index,empty))
    wardrobe+=bytes(locked)
    return response(0x48c,wardrobe)
