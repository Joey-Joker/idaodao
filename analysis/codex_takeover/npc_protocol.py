"""Audited ordinary NPC identity, leave and native spawn codec fixtures.

The packed image is input for the original pure 3AEE340 encoder, not wire.
It must never be sent as a58D body. World spawning/resources/lifecycle remain
the caller's responsibility; this module performs no game or save operations.
"""
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import struct
from native_items import item_wire,response
from skill_protocol import request_body

NPC_ENTER=0x58d
NPC_LEAVE=0x597
NPC_ENTER_ENCODER=0x3aee340
NPC_ENTER_DECODER=0x3aee950
NPC_ENTER_NATIVE_SIZE=0x5fc6

def _npc_id(value):
    if type(value) is not int or not 0<value<2**64 or ((value>>48)&15)!=2:
        raise ValueError('ordinary NPC RID required')
    return value

@dataclass(frozen=True)
class NpcSpawn:
    actor:int
    template_id:int
    x:int
    y:int
    z:int
    layer:int=0
    name:str=''
    direction:float=0.0
    level:int=1
    state:int=0
    instance_id:int=0
    hp:tuple|None=None
    camp:int=0
    nature:int=0
    lord_rid:int=0

def build_native_spawn_image(npc):
    """3AEE340 input body, zero optional features, ordinary uniontag0.

    Offsets verified from3AEE950 decoder and3AEF2A0 printer. The name is
    native char[32], unlike its variable-length TDR wire representation.
    Lord RID is the original independent stLord_info; other ownership,
    movement, buffs and appearance extensions retain their empty values.
    """
    _npc_id(npc.actor)
    if type(npc.template_id) is not int or not 0<npc.template_id<2**31:
        raise ValueError('NPC template id')
    if any(type(v) is not int or not -2**31<=v<2**31 for v in (npc.x,npc.y,npc.z,npc.instance_id)):
        raise ValueError('NPC position/instance')
    if any(type(v) is not int or not 0<=v<=255 for v in (npc.layer,npc.level)):
        raise ValueError('NPC layer/level')
    if type(npc.state) is not int or not -128<=npc.state<=127:
        raise ValueError('NPC state')
    if any(type(v) is not int or not -2**31<=v<2**31 for v in (npc.camp,npc.nature)):
        raise ValueError('NPC camp/nature signed-word')
    if type(npc.lord_rid)is not int or not 0<=npc.lord_rid<2**64:
        raise ValueError('NPC lord RID unsigned-qword')
    if not isinstance(npc.name,str):raise ValueError('NPC name')
    name=npc.name.encode('utf-8')
    if len(name)>31 or b'\0' in name:raise ValueError('NPC name length')
    if not isinstance(npc.direction,(int,float)) or not math.isfinite(npc.direction):
        raise ValueError('NPC heading')
    image=bytearray(NPC_ENTER_NATIVE_SIZE)
    struct.pack_into('<iiiB',image,0x19,npc.x,npc.y,npc.z,npc.layer)
    struct.pack_into('<Q',image,0x132,npc.actor)
    image[0x13a:0x13a+len(name)]=name
    struct.pack_into('<ifBb',image,0x15a,npc.template_id,npc.direction,npc.level,npc.state)
    # Decoder3AEBF50 accepts tag0 as the no-extra-data default. Tag1 is puppet.
    image[0x4eec]=0
    struct.pack_into('<ii',image,0x4ff5,npc.camp,npc.nature)
    struct.pack_into('<i',image,0x50b6,npc.instance_id)
    struct.pack_into('<Q',image,0x53d6,npc.lord_rid)
    if npc.hp is not None:
        if not isinstance(npc.hp,(tuple,list)) or len(npc.hp)!=2 or any(type(v) is not int or not 0<v<2**31 for v in npc.hp) or npc.hp[0]>npc.hp[1]:
            raise ValueError('NPC HP pair')
        struct.pack_into('<IBii',image,0x5039,1,1,*npc.hp)
    return bytes(image)

def build_npc_spawn(npc):
    """58D ordinary NPC body from pure-original-encoder validated skeleton.

    Original3AEE340 fixture encoded1349B and3AEE950 consumed exactly1349B,
    all configured fields roundtripped (runtime20261030_132430). Omitted
    optional features are empty. Wire name and optional HP lengths vary.
    This is deliberately not a general serializer for arbitrary NPC extensions.
    """
    build_native_spawn_image(npc) # Centralized validation, no client invocation.
    path=Path(__file__).resolve().parent/'static/npc/spawn_encoded_fixture.bin'
    source=path.read_bytes()
    if len(source)!=1349 or hashlib.sha256(source).hexdigest()!='acb1e08c5724d6a2ab2de6eef4417313fd31fd387e74c53656a62ac24cff2f26':
        raise ValueError('original NPC skeleton identity')
    body=bytearray(source)
    struct.pack_into('>iiiB',body,0x19,npc.x,npc.y,npc.z,npc.layer)
    struct.pack_into('>Q',body,0x2e,npc.actor)
    struct.pack_into('>ifBb',body,0x41,npc.template_id,npc.direction,npc.level,npc.state)
    # 3AEE60A/620 encode native4FF5/4FF9 as BEi32. Original name payload is7B;
    # write before the variable name splice adjusts every subsequent offset.
    struct.pack_into('>ii',body,0x5c,npc.camp,npc.nature)
    struct.pack_into('>i',body,0x89,npc.instance_id)
    # Original3AEE77B/785 ->38E8200: stLord_info is one BEu64 atD5
    # in the source fixture. The later HP/name splices shift it together.
    struct.pack_into('>Q',body,0xd5,npc.lord_rid)
    if npc.hp is not None:
        # Native5039 mask,503D count,503E cur,5042 max; count0 fixture at84.
        body[0x84:0x89]=struct.pack('>IBii',1,1,*npc.hp)
    name=npc.name.encode('utf-8')+b'\0'
    body[0x36:0x41]=struct.pack('>I',len(name))+name
    return response(NPC_ENTER,bytes(body))

def build_npc_leave(actor):
    """597 dispatch3C32E85->38E8430 reads exactly one BEu64 RID."""
    return response(NPC_LEAVE,struct.pack('>Q',_npc_id(actor)))

def build_npc_turn(actor,direction):
    """Shared BC_TURN, updates data heading plus physics; not an NPC spawn."""
    _npc_id(actor)
    if not isinstance(direction,(int,float)) or not math.isfinite(direction):
        raise ValueError('NPC heading')
    return response(0xb,struct.pack('>Qf',actor,direction))

def decode_npc_talk_request(inner,actor):
    """CDC talk orCF0 leave-talk: native39C7D00 reads one targetNPC u64."""
    if type(actor) is not int or not 0<actor<2**64:raise ValueError('actor identity')
    if len(inner)!=36:raise ValueError('NPC talk length')
    length,mid=struct.unpack_from('>II',inner)
    if length!=36 or mid not in (0xcdc,0xcf0):raise ValueError('NPC talk opcode')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=mid:
        raise ValueError('NPC talk identity')
    npc=_npc_id(int.from_bytes(inner[28:36],'big'))
    return dict(action='talk' if mid==0xcdc else 'leave',npc=npc)

def build_npc_talk_response(actor,functions=(),*,error=0,alliance_id=0,manor_id=0,npc_type=0,home=None):
    """CE5 decoder3AF0C90. Ordinary types carry no specialized union body.

    Functions are original resource functionIDs, at most3; not arbitrary text
    or NPCShop itemIDs. Housekeeper type10 carries the land and house IDs.
    """
    _npc_id(actor)
    functions=tuple(functions)
    if len(functions)>3 or any(type(v) is not int or not 0<v<2**31 for v in functions):
        raise ValueError('NPC functions')
    if type(error) is not int or not -2**31<=error<2**31:raise ValueError('NPC talk error')
    if any(type(v) is not int or not 0<=v<=255 for v in (alliance_id,manor_id,npc_type)):
        raise ValueError('NPC talk subtype')
    if (npc_type == 10) != (home is not None):
        raise ValueError('NPC talk home data')
    if home is not None and (len(home) != 2 or any(type(rid) is not int or not 0 < rid < 2**64 for rid in home)):
        raise ValueError('NPC talk house and land IDs')
    body=struct.pack('>QiB',actor,error,len(functions))
    body+=struct.pack('>'+str(len(functions))+'i',*functions)
    body+=bytes((alliance_id,manor_id,npc_type))
    if home is not None:
        body+=struct.pack('>QQ', *home)
    return response(0xce5,body)

def build_npc_leave_talk(actor):
    """CEF leave-talk notification;39C7D00 is the single-u64 decoder."""
    return response(0xcef,struct.pack('>Q',_npc_id(actor)))

def _function_fields(function_id,params):
    if type(function_id) is not int or not 0<function_id<2**31:
        raise ValueError('NPC function ID')
    params=tuple(params)
    if len(params)>5 or any(type(v) is not int or not -2**31<=v<2**31 for v in params):
        raise ValueError('NPC function parameters')
    return params

def decode_npc_function_request(inner,actor):
    """151A/3BF3380: RID, function ID, u32 count<=5, signed i32 params.

    This identifies the requested function only. Callers must still check the
    NPC binding, conditions, distance and whether that service is implemented.
    Ordinary shop opening is client-side and does not universally use151A.
    """
    if type(actor) is not int or not 0<actor<2**64:raise ValueError('actor identity')
    if len(inner)<44:raise ValueError('NPC function length')
    length,mid=struct.unpack_from('>II',inner)
    if length!=len(inner) or mid!=0x151a:raise ValueError('NPC function opcode')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=mid:
        raise ValueError('NPC function identity')
    npc,function_id,count=struct.unpack_from('>QiI',inner,28)
    _npc_id(npc)
    if count>5 or len(inner)!=44+4*count:raise ValueError('NPC function parameter length')
    params=struct.unpack_from('>'+str(count)+'i',inner,44)
    _function_fields(function_id,params)
    return dict(npc=npc,function_id=function_id,params=params)

def build_npc_function_response(actor,function_id,params=(),*,error):
    """1519/3BF36A0, explicit result required to avoid false service success.

    Consumer2570E90 on success handles native function type3(quiz) and50
    (event-group flow); it is not a generic service-window acknowledgement.
    """
    _npc_id(actor)
    params=_function_fields(function_id,params)
    if type(error) is not int or not -2**31<=error<2**31:raise ValueError('NPC function error')
    body=struct.pack('>iQiI',error,actor,function_id,len(params))
    body+=struct.pack('>'+str(len(params))+'i',*params)
    return response(0x1519,body)

@dataclass(frozen=True)
class NpcShopStock:
    """One42-byte stock row; shelf_id identifies original ShopTable shelf."""
    shelf_id:int
    limited:int=0
    stock_mode:int=0
    current_stock:int=0
    next_refresh:int=0
    price:tuple=(0,0,0)
    original_price:tuple=(0,0,0)
    suit_discount:int=0

def decode_npc_shop_open_request(inner,actor):
    """37DE action1, original AxNPCFuncShopExe24604E0 sends RID+shopID."""
    if type(actor) is not int or not 0<actor<2**64:raise ValueError('actor identity')
    if len(inner)!=41:raise ValueError('NPC shop open length')
    if struct.unpack_from('>II',inner)!=(41,0x37de) or inner[28]!=1:
        raise ValueError('NPC shop open opcode')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=0x37de:
        raise ValueError('NPC shop open identity')
    npc,shop_id=struct.unpack_from('>QI',inner,29)
    _npc_id(npc)
    if not shop_id:raise ValueError('NPC shop ID')
    return dict(npc=npc,shop_id=shop_id)

def build_npc_shop_open_response(actor,shop_id,stocks=(),*,error,dynamic=0,next_refresh=0,shop_type=0,type_count=0,next_buy=0,allow_global=False):
    """37DD action1/3A64010. Only acknowledge implemented, bound shops.

    This serializes authoritative stock data; it does not supply inventory,
    prices or buying logic. A shelf ID is not an item template ID. Unsupported
    shops should receive an explicit error rather than invented stock rows.
    """
    if not (allow_global and type(actor) is int and actor==0):_npc_id(actor)
    if type(shop_id) is not int or not 0<shop_id<2**32:raise ValueError('NPC shop ID')
    if any(type(v) is not int or not -2**31<=v<2**31 for v in (error,type_count,next_buy)):
        raise ValueError('NPC shop signed header')
    if type(dynamic) is not int or dynamic not in (0,1) or type(shop_type) is not int or not 0<=shop_type<=255:
        raise ValueError('NPC shop flags')
    if type(next_refresh) is not int or not 0<=next_refresh<2**32:raise ValueError('NPC shop refresh')
    stocks=tuple(stocks)
    if len(stocks)>1800:raise ValueError('NPC shop stock count')
    body=struct.pack('>B Q I i B I B i i I',1,actor,shop_id,error,dynamic,next_refresh,shop_type,type_count,next_buy,len(stocks))
    for stock in stocks:
        if not isinstance(stock,NpcShopStock):raise ValueError('NPC shop stock')
        if type(stock.shelf_id) is not int or not 0<stock.shelf_id<2**31:raise ValueError('NPC shelf ID')
        if any(type(v) is not int or not 0<=v<2**16 for v in (stock.limited,stock.stock_mode,stock.current_stock)):
            raise ValueError('NPC shop stock quantities')
        if type(stock.next_refresh) is not int or not 0<=stock.next_refresh<2**32:raise ValueError('NPC stock refresh')
        price,original=tuple(stock.price),tuple(stock.original_price)
        if len(price)!=3 or len(original)!=3 or any(type(v) is not int or not -2**31<=v<2**31 for v in (*price,*original,stock.suit_discount)):
            raise ValueError('NPC shop stock prices')
        body+=struct.pack('>iHHHI7i',stock.shelf_id,stock.limited,stock.stock_mode,stock.current_stock,stock.next_refresh,*price,*original,stock.suit_discount)
    return response(0x37dd,body)

def _shop_buy_fields(actor,shop_id,shelf_id,count,*,allow_global=False):
    if not (allow_global and type(actor) is int and actor==0):_npc_id(actor)
    if type(shop_id) is not int or not 0<shop_id<2**32:raise ValueError('NPC shop ID')
    if type(shelf_id) is not int or not 0<shelf_id<2**31:raise ValueError('NPC shelf ID')
    if type(count) is not int or not 0<count<2**32:raise ValueError('NPC shop purchase count')

def decode_npc_shop_buy_request(inner,actor,*,allow_global=False):
    """37DE action2/3A62730, whole request49B with no transaction ID.

    count is original dwItem_count; the resource shelf determines delivered
    template and pack size. Request prices, wallet choice and item templates
    are absent. Server must obtain these from the original shelf resources.
    Only ordinary NPC-backed shops are covered; global/RID0 shops excluded.
    """
    if type(actor) is not int or not 0<actor<2**64:raise ValueError('actor identity')
    if len(inner)!=49:raise ValueError('NPC shop purchase length')
    if struct.unpack_from('>II',inner)!=(49,0x37de) or inner[28]!=2:
        raise ValueError('NPC shop purchase opcode')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=0x37de:
        raise ValueError('NPC shop purchase identity')
    npc,shop_id,shelf_id,count=struct.unpack_from('>QIiI',inner,29)
    _shop_buy_fields(npc,shop_id,shelf_id,count,allow_global=allow_global)
    return dict(npc=npc,shop_id=shop_id,shelf_id=shelf_id,count=count)

def build_npc_shop_buy_response(actor,shop_id,shelf_id,count,*,stock,error,next_buy=0,allow_global=False):
    """37DD action2/3A64820. Stock and result are explicitly authoritative.

    Original success consumer1D6F52D updates shop UI but contains no delivered
    item entity or wallet balance. Callers must commit and sync those through
    their existing item/money protocols. No success before transaction commit.
    For mode1 limited stock,32E7A40 uses stock>=0 as an absolute remaining
    count; negative stock subtracts count locally and can double-subtract on
    replay. Prefer the absolute remaining count when it is known.
    """
    _shop_buy_fields(actor,shop_id,shelf_id,count,allow_global=allow_global)
    if type(stock) is not int or not -1<=stock<2**31:raise ValueError('NPC shop remaining stock')
    if any(type(v) is not int or not -2**31<=v<2**31 for v in (error,next_buy)):
        raise ValueError('NPC shop purchase result')
    return response(0x37dd,struct.pack('>BQIiIiii',2,actor,shop_id,shelf_id,count,stock,next_buy,error))


def decode_npc_shop_sell_request(inner,actor):
    """37DE action3; 3A62930 reads NPC, container, position, and sale type."""
    if len(inner)!=46 or struct.unpack_from('>II',inner)!=(46,0x37de):
        raise ValueError('NPC shop sell envelope')
    if struct.unpack_from('>QI',inner,16)!=(actor,0x37de) or inner[28]!=3:
        raise ValueError('NPC shop sell identity')
    return struct.unpack_from('>QIIB',inner,29)


def build_npc_shop_sell_response(npc,container,position,sold_type,*,error,item=None,add_buyback=False):
    """37DD action3; return the actual sold item and original sale type."""
    body=struct.pack('>BQIIi',3,npc,container,position,error)
    return response(0x37dd,body+item_wire(item)+struct.pack('>BB',int(add_buyback),sold_type))


def decode_npc_shop_buyback_request(inner, actor):
    body = request_body(0x37de, inner)
    if len(body) != 14 or body[0] != 4 or int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('NPC shop buyback envelope')
    return struct.unpack_from('>QIB', body, 1)


def build_npc_shop_buyback_response(npc, index, item_id, sold_type, *, error):
    return response(0x37dd, struct.pack('>BQIIiB', 4, npc, index, item_id, error, sold_type))


def decode_npc_shop_repair_request(inner, actor):
    body = request_body(0x37de, inner)
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('NPC shop repair owner')
    if len(body) == 21 and body[0] == 5:
        action, npc, shop, container, position = struct.unpack('>BQIII', body)
        return action, npc, shop, {'container': container, 'position': position}
    if len(body) == 13 and body[0] == 6:
        action, npc, shop = struct.unpack('>BQI', body)
        return action, npc, shop, {}
    raise ValueError('NPC shop repair envelope')


def build_npc_shop_repair_response(action, npc, *, error, cost=0, materials=None):
    """37DD writes the material IDs first, followed by their quantities."""
    rows = sorted(materials.items()) if materials else []
    if len(rows) > 8:
        raise ValueError('Original repair material vector exceeds 8 types')
    body = struct.pack('>BQiIi', action, npc, error, cost, len(rows))
    return response(0x37dd, body + b''.join(struct.pack('>i', tid) for tid, _ in rows)
                    + b''.join(struct.pack('>I', count) for _, count in rows))


def build_npc_shop_sold_list(items, *, details):
    if len(items) > 20:
        raise ValueError('Original shop buyback list exceeds 20 items')
    if details:
        return response(0x37e4, struct.pack('>iBi', 0, 0, len(items)) + b''.join(map(item_wire, items)))
    return response(0x37e2, struct.pack('>iiBi', 0, 1, 0, len(items)) +
                    b''.join(struct.pack('>Q', item.guid) for item in items))

def build_npc_position_sync(actor,x,y,z,layer=0,*,status=0,reason=0):
    """F/3BE1FE0 uses24-bit coordinate high:u8,low:u16 and layer:u8.

    Restricts to the proven unsigned24-bit representable domain rather than
    silently truncating full32-bit enter coordinates.1D154E0 resolves any
    existing entity RID then sends this correction to its movement component.
    """
    _npc_id(actor)
    if any(type(v) is not int or not 0<=v<2**24 for v in (x,y,z)):
        raise ValueError('compact NPC coordinates require unsigned24-bit values')
    if type(layer) is not int or not 0<=layer<=255:raise ValueError('NPC layer')
    if any(type(v) is not int or not -128<=v<=127 for v in (status,reason)):
        raise ValueError('NPC movement status/reason')
    position=b''.join(v.to_bytes(3,'big') for v in (x,y,z))+bytes((layer,))
    return response(0xf,struct.pack('>Q',actor)+position+struct.pack('>bb',status,reason))

def decode_npc_shop_stock_request(inner,owner):
    """Original37DE/action9: signed count<=5, then original shop IDs."""
    from skill_protocol import request_body
    body=request_body(0x37de,inner)
    if int.from_bytes(inner[16:24],'big')!=owner or len(body)<5 or body[0]!=9:
        raise ValueError('original shop stock request owner/tag')
    count=struct.unpack_from('>i',body,1)[0]
    if not 0<=count<=5 or len(body)!=5+4*count:raise ValueError('original shop stock request count')
    shops=list(struct.unpack_from('>'+str(count)+'I',body,5))if count else []
    if any(not sid for sid in shops)or len(set(shops))!=len(shops):raise ValueError('original shop stock request identities')
    return shops

def build_npc_shop_stock_sync(shops=(),*,error=0):
    """Original37DD/action9 updates stocks and emits the data-sync event.

    Unlike action1 this does not invoke the native open/toggle operation.
    Each decoded row is the same3A64010 union as an original open response.
    """
    shops=tuple(shops)
    if type(error)is not int or not -2**31<=error<2**31 or len(shops)>5:
        raise ValueError('original shop stock sync bounds')
    if error and shops:raise ValueError('failed shop stock sync must not carry rows')
    records=[];seen=set()
    for row in shops:
        if type(row)is not dict or set(row)!={'npc','shop_id','stocks'}or row['shop_id']in seen:
            raise ValueError('original shop stock sync row')
        seen.add(row['shop_id'])
        records.append(build_npc_shop_open_response(row['npc'],row['shop_id'],row['stocks'],error=0)[13:])
    return response(0x37dd,b'\x09'+struct.pack('>ii',error,len(records))+b''.join(records))
