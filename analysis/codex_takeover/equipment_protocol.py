"""Audited ordinary equipment transfer and independent bag-sort wire helpers.

No inventory mutations or eligibility grants. Containers1(PVE) and8(PVP)
contain combat positions0..15 and verified legacy physical appearance slots
within16..50. Wardrobe collection is separate; lingshi uses container52.
Sort action5 is not wear. Equipment page selection uses the containers1/8.
"""
import struct
from native_items import EquipmentItem,decode_transfer,build_update,build_result,build_equip_notification,response
from skill_protocol import request_body

MID=0x3e80
REQUESTS=frozenset((0x496,))
EQUIPMENT_CONTAINERS=frozenset((1,8))
PAGE_NAME_BYTES=36
SORT_LIMIT=128
BIND_NONE=0
BIND_USE=1
BIND_GET=2
BOUND_BIT=1
# Exact original mGameStrings nErrorCode values; the original Chinese text
# distinguishes second profession (CAREER) from martial school (SECT).
ERROR_CODES={
    'XYERR_QSCONT_INVALID_ACT_TYPE':-117001,
    'XYERR_QSCONT_INVALID_CONT_TYPE':-117002,
    'XYERR_QSCONT_INVALID_SLOT_IDX':-117003,
    'XYERR_QSCONT_SLOT_EMPTY':-117004,
    'XYERR_QSCONT_SLOT_REACH_MAX_STACK':-117005,
    'XYERR_QSCONT_INVALID_REQ_COUNT':-117006,
    'XYERR_QSCONT_INVALID_TRANS_DIRECT':-117007,
    'XYERR_QSCONT_ITEM_NOT_EQUIP':-117008,
    'XYERR_QSCONT_ITEM_PTT_NOT_EXIST':-117009,
    'XYERR_QSCONT_DOEQUIP_INVALID_SLOT':-117010,
    'XYERR_QSCONT_DOEQUIP_INVALID_GENDER':-117011,
    'XYERR_QSCONT_DOEQUIP_INVALID_CAREER':-117012,
    'XYERR_QSCONT_DOEQUIP_INVALID_LEVEL':-117013,
    'XYERR_QSCONT_DOEQUIP_INVALID_SECT':-117014,
    'XYERR_QSCONT_UNEQUIP_FAILED':-117015,
    'XYERR_QSCONT_STATUS_BLOCK_EQUIP':-117017,
    'XYERR_QSCONT_ITEM_LOCKED':-117021,
    'XYERR_QSCONT_DOEQUIP_INVALID_DUR':-117027,
    'XYERR_QSCONT_DOEQUIP_INVALID_ALLIANCE':-117036,
    'XYERR_QSCONT_DOEQUIP_INVALID_ALLIANCE_DUTY':-117037,
    'XYERR_BAG_CANNOT_TAKE_MORE':-102050,
    'XYERR_BAG_IS_FULL':-102051,
}


def _request(inner,actor):
    if type(inner) is not bytes or len(inner)<29:raise ValueError('equipment request length')
    if struct.unpack_from('>II',inner)!=(len(inner),MID) or struct.unpack_from('>I',inner,24)[0]!=MID:raise ValueError('equipment request envelope')
    if type(actor) is not int or not 0<actor<2**64 or struct.unpack_from('>Q',inner,16)[0]!=actor:raise ValueError('equipment request actor')
    return inner[28]


def decode_request(mid,inner,actor):
    """Decode action1; classify container intent without granting eligibility.

    Semantic-invalid slots/counts remain visible for an original failure ACK.
    All other actions return None, especially action5 (bag sort).
    """
    if mid==0x496:
        body=request_body(mid,inner)
        if type(actor) is not int or not 0<actor<2**64 or struct.unpack_from('>Q',inner,16)[0]!=actor:raise ValueError('equipment page actor')
        if len(body)!=1:raise ValueError('equipment page selection length')
        # Preserve semantic-invalid selectors for an original nonzero ACK.
        return {'mid':mid,'action':'switch','selected':body[0]}
    if mid!=MID:return None
    action=_request(inner,actor)
    if action!=1:return None
    out=decode_transfer(inner)
    pair=(out['source'],out['destination'])
    src,dst=pair
    if src==2 and dst in EQUIPMENT_CONTAINERS:operation='equip'
    elif src in EQUIPMENT_CONTAINERS and dst==2:operation='unequip'
    elif src in EQUIPMENT_CONTAINERS and dst in EQUIPMENT_CONTAINERS:operation='equipment_move'
    elif pair==(2,2):operation='bag_transfer'
    else:operation='unsupported_transfer'
    out['operation']=operation
    return out


def _page_name(name):
    if type(name) is not str:raise ValueError('equipment page name')
    raw=name.encode('utf-8')
    if b'\0' in raw or len(raw)>=PAGE_NAME_BYTES:raise ValueError('equipment page name bounds/NUL')
    return struct.pack('>I',len(raw)+1)+raw+b'\0'


def _selected(selected):
    if type(selected) is not int or selected not in EQUIPMENT_CONTAINERS:raise ValueError('equipment page container')
    return selected


def page_info(selected,names=('PVE','PVP')):
    """492: exactly two BEu32-length NUL-terminated names, then U8 bSel.

    3AD1B10 decodes two36-byte native names through39878C0; bSel is the
    actual active equipment container1/8, not the UI tab index0/1.
    """
    names=tuple(names)
    if len(names)!=2:raise ValueError('equipment page name count')
    return response(0x492,b''.join(_page_name(name) for name in names)+bytes([_selected(selected)]))


def switch_page(selected,error=0):
    """497: BEi32 error then U8 selected; errors do not change native mode."""
    if type(error) is not int or not -2**31<=error<2**31:raise ValueError('equipment page error')
    if error==0:_selected(selected)
    elif type(selected) is not int or not 0<=selected<256:raise ValueError('equipment page selector byte')
    return response(0x497,struct.pack('>iB',error,selected))


def failure(request,error):
    if type(error) is not int or not -2**31<=error<2**31 or error==0:raise ValueError('equipment page nonzero error required')
    if request.get('mid')!=0x496 or request.get('action')!='switch':raise ValueError('equipment page failure request')
    return switch_page(request['selected'],error)


def decode_sort(inner,actor):
    """Action5 stSort: U8 container,U32 merges,(U16 src,dst,num)*,
    U32 swaps,(U16 src,dst)*,I32 callback. Each count <=128 (native).
    """
    if _request(inner,actor)!=5:return None
    data=inner[29:];pos=0
    def take(fmt):
        nonlocal pos
        size=struct.calcsize('>'+fmt)
        if pos+size>len(data):raise ValueError('short sort field')
        values=struct.unpack_from('>'+fmt,data,pos);pos+=size
        return values[0] if len(values)==1 else values
    container=take('B');n=take('I')
    if n>SORT_LIMIT:raise ValueError('native merge count')
    merges=[dict(zip(('source_slot','destination_slot','count'),take('HHH'))) for _ in range(n)]
    n=take('I')
    if n>SORT_LIMIT:raise ValueError('native swap count')
    swaps=[dict(zip(('source_slot','destination_slot'),take('HH'))) for _ in range(n)]
    callback=take('i')
    if pos!=len(data):raise ValueError('trailing sort data')
    return {'action':5,'operation':'sort','container':container,'merges':merges,'swaps':swaps,'callback':callback}


def equipment_quantity(count):
    """Original equipment transfers use zero for the atomic whole item."""
    if type(count) is not int or count not in (0,1):raise ValueError('equipment transfer quantity')
    return 1


def bound_flags(flags,binding_mode,*,equipping):
    """Preserve flag bits; BIND_USE binds on wear, BIND_GET on acquisition.

    Caller must already have established a valid original resource mode and
    successful transaction. This function never validates career/level/slot.
    """
    if type(flags) is not int or not 0<=flags<=255:raise ValueError('item flags')
    if type(binding_mode) is not int or binding_mode not in (BIND_NONE,BIND_USE,BIND_GET):raise ValueError('original binding enum')
    if type(equipping) is not bool:raise ValueError('equipping flag')
    return flags|BOUND_BIT if binding_mode==BIND_GET or equipping and binding_mode==BIND_USE else flags


def _ordinary_key(container,position,bag_slots):
    if type(container) is not int or type(position) is not int:raise ValueError('equipment location')
    if container in EQUIPMENT_CONTAINERS and 0<=position<16:return
    if container==2 and 0<=position<bag_slots:return
    raise ValueError('outside ordinary equipment/bag domains')


def success_packets(updated,clear,*,template_id,callback,load_guid=0,unload_guid=0,bag_slots):
    """Authoritative3E82 before optional3E83 GUID notice, then3E81 action1.

    No mutation/persistence. State owner must commit before sending packets.
    3E83 alone does not move items or refresh the visible equipment model.
    """
    if type(bag_slots) is not int or not 1<=bag_slots<=65536:raise ValueError('bag capacity')
    updated=tuple(updated);clear=tuple(clear)
    for item in updated:
        if not isinstance(item,EquipmentItem) or item.lingshi is not None:raise ValueError('ordinary equipment snapshot only')
        _ordinary_key(item.container,item.position,bag_slots)
    for key in clear:
        if len(key)!=2:raise ValueError('clear key')
        _ordinary_key(*key,bag_slots)
    keys=[(x.container,x.position) for x in updated]+list(clear)
    if len(set(keys))!=len(keys):raise ValueError('duplicate affected equipment location')
    for value in (load_guid,unload_guid):
        if type(value) is not int or not 0<=value<2**64:raise ValueError('equipment notification GUID')
    packets=[build_update(updated,clear)]
    if load_guid or unload_guid:packets.append(build_equip_notification(load_guid,unload_guid))
    packets.append(build_result(1,0,template_id,callback))
    return packets
