"""Native bag wire helpers, recovered from this client's packed codecs.

No runtime access. No default item IDs: configure only verified resource IDs.
Ordinary bag is container 2, with zero-based network positions. Consumption is
implemented only for explicitly configured consumables; item gameplay effects
must be supplied through effect_handler before acknowledging a use.
"""
from dataclasses import dataclass, replace
import copy,struct,json

try:
    from td_native_rs import clone_plain as _rs_clone_plain
except ImportError:
    _rs_clone_plain = None

def _clone_opt(v, memo):
    if v is None:
        return None
    return _rs_clone_plain(v) if _rs_clone_plain is not None else copy.deepcopy(v, memo)


class EffectRejected(Exception):
    def __init__(self, error):
        self.error = error


def response(mid, body):
    return struct.pack('>III', 12 + len(body), mid, mid) + body


@dataclass(frozen=True)
class NormalItem:
    template_id: int
    guid: int
    count: int
    position: int
    container: int = 2
    flags: int = 0
    subtype: int = 0
    fish_weight: int = 0
    use_count: int = 0
    pet_pro: dict | None = None
    xinfa_fragment: dict | None = None
    affix_card: dict | None = None
    expire_time: int = 0
    expire_duration: int = 0
    house_deed: dict | None = None
    villa_furniture: dict | None = None
    furniture_fs: int = 0

    def __deepcopy__(self, memo):
        if (self.pet_pro is None and self.xinfa_fragment is None and self.affix_card is None
                and self.house_deed is None and self.villa_furniture is None):
            return self
        return replace(
            self,
            pet_pro=_clone_opt(self.pet_pro, memo),
            xinfa_fragment=_clone_opt(self.xinfa_fragment, memo),
            affix_card=_clone_opt(self.affix_card, memo),
            house_deed=_clone_opt(self.house_deed, memo),
            villa_furniture=_clone_opt(self.villa_furniture, memo),
        )


@dataclass(frozen=True)
class EquipmentItem:
    template_id: int
    guid: int
    position: int
    durability: int
    container: int = 2
    flags: int = 0
    lingshi: dict | None = None
    use_count: int = 0
    expire_time: int = 0
    expire_duration: int = 0
    wenxin: dict | None = None
    affixes: tuple[int,...] = ()
    affix_additions: tuple[int,...] = ()
    affix_reset_id: int = 0

    def __deepcopy__(self, memo):
        if self.lingshi is None and self.wenxin is None:
            return self
        return replace(
            self,
            lingshi=_clone_opt(self.lingshi, memo),
            wenxin=_clone_opt(self.wenxin, memo),
        )


def normal_extension_key(item):
    """Keep lifetime and original extension data distinct during moves/sorting."""
    value=(dict(villa_furniture=item.villa_furniture) if item.villa_furniture is not None else
           dict(house_deed=item.house_deed) if item.house_deed is not None else
           dict(affix_card=item.affix_card)if item.affix_card is not None else
           item.pet_pro if item.xinfa_fragment is None else dict(xinfa_fragment=item.xinfa_fragment))
    return json.dumps((item.expire_time,item.expire_duration,item.furniture_fs,value),sort_keys=True,separators=(',',':'),allow_nan=False)


def equipment_union(item):
    """39294f0: native equipment fields with an optional AffixTable leaf.

    Empty native subcodecs: Jianding1B, Affix1B+u32, Teji1B, Fumo1B,
    Langwen1B, FumoSpare1B. The affix leaf is u8 count, up to three u32 IDs,
    then u32 reset ID; its variable length shifts the extension selector.
    Ext selector0 has no union payload. Two u32 fields follow: ext-affix data
    and used times. Durability comes from config.
    """
    from identity_craft_affixes import validate_item_fields
    validate_item_fields(item.affixes,item.affix_additions,item.affix_reset_id)
    base = struct.pack('>IBHiHi', item.durability, 0, 0, 0, 0, 0)
    result=bytearray(base + bytes(1 + 5 + 1 + 1 + 1 + 1 + 1 + 4 + 4))
    leaf=struct.pack('>B',len(item.affixes))+struct.pack('>'+str(len(item.affixes))+'I',*item.affixes)+struct.pack('>I',item.affix_reset_id)
    result[17:22]=leaf
    selector=27+4*len(item.affixes)
    if item.lingshi is not None:
        if item.wenxin is not None:raise ValueError('Conflicting equipment extensions')
        from lingshi_protocol import validate_item,item as lingshi_wire
        validate_item(item.lingshi)
        #39296A4 ext byte, case5→3926CC0; ext-affix and used-times follow.
        result=result[:selector]+b'\x05'+lingshi_wire(item.lingshi)+result[selector+1:]
    elif item.wenxin is not None:
        from wenxin_item import encode_item
        result=result[:selector]+b'\x07'+encode_item(item.template_id,item.wenxin)+result[selector+1:]
    return bytes(result)


def item_wire(item):
    """392b8e0 generic item + 392b0e0 normal-item union; creator absent."""
    if item is None:
        # type0 still has all common fields, one-byte stNull_item, plus 12-23 iItem_activity_type/id (8B).
        return bytes(48)
    equipment = isinstance(item, EquipmentItem)
    if not equipment and item.subtype not in (0, 1, 2, 9, 13, 14, 15, 17):
        raise ValueError('normal item extension is not implemented')
    if not equipment and not 1 <= item.count <= 65535:
        raise ValueError('stack count out of native uint16 range')
    if type(item.use_count)is not int or not 0<=item.use_count<=32767:raise ValueError('native remaining use_count bounds')
    for value in (item.expire_time,item.expire_duration):
        if type(value)is not int or not 0<=value<=2**32-1:raise ValueError('native item lifetime bounds')
    common = struct.pack('>BBIQIIBBiHiiB', 1 if equipment else 2, item.flags, item.template_id,
                         item.guid, item.expire_time, item.expire_duration, 0, 0, 0, item.use_count, 0, 0, 0)
    if not equipment and (type(item.fish_weight)is not int or not 0<=item.fish_weight<2**31):
        raise ValueError('fish weight outside native signed32-bit range')
    if not equipment and (type(item.furniture_fs)is not int or not -2**31<=item.furniture_fs<2**31):
        raise ValueError('furniture_fs outside native signed32-bit range')
    union = equipment_union(item) if equipment else struct.pack('>HBQiBii', item.count, item.subtype, 0, 0, 0, item.furniture_fs, item.fish_weight)
    expected=36 if equipment else 24
    if not equipment:
        if item.subtype==2:
            from housing_deed_item import extension,validate_item
            validate_item(item)
            deed=item.house_deed
            union=struct.pack('>HBQiBii',1,2,0,deed['house_tid'],deed['fs_level'],item.furniture_fs,0)+extension(deed)
            expected+=8
        elif item.house_deed is not None:raise ValueError('House deed data on unrelated normal item')
        if item.subtype==14:
            from housing_villa_item import validate_item,encode
            validate_item(item)
            union+=encode(item.villa_furniture);expected+=4
        elif item.villa_furniture is not None:raise ValueError('Villa furniture data on unrelated normal item')
        if item.subtype==9:
            from native_ship_parts import extension_wire
            extra=extension_wire(item);union+=extra;expected+=len(extra)
        if item.subtype==13:
            from xinfa_fragment_item import validate_item,encode
            validate_item(item.template_id,item.xinfa_fragment)
            if item.count!=1 or item.fish_weight or item.use_count:raise ValueError('Xinfa fragment must be an independent original item')
            extra=encode(item.xinfa_fragment);union+=extra;expected+=len(extra)
        elif item.xinfa_fragment is not None:raise ValueError('Xinfa fragment data on unrelated normal item')
        if item.subtype==15:
            from affix_card_item import validate_item,encode
            validate_item(item.template_id,item.affix_card)
            #392A8B0 selector15 writes iReward_tid/iCost_tid after the24B base.
            union+=encode(item.affix_card);expected+=8
        elif item.affix_card is not None:raise ValueError('Affix card data on unrelated normal item')
        if item.subtype==17:
            from identity_pet_cage_extension import validate_item,encode
            validate_item(item.template_id,item.pet_pro)
            if item.count!=1 or item.fish_weight or item.use_count:raise ValueError('extended pet cage must have independent count1')
            #392B0C9 dispatches subtype only AFTER the24B common normal data;
            #392A962→38EE870 appends original actorQ/actorQ/purityI32.
            union+=encode(item.pet_pro);expected+=20
        elif item.pet_pro is not None:raise ValueError('pet data on unrelated normal item')
    if equipment:expected+=4*len(item.affixes)
    if equipment and item.lingshi is not None:expected+=13+6*len(item.lingshi['entries'])
    if equipment and item.wenxin is not None:
        from wenxin_item import WIRE_SIZE
        expected+=WIRE_SIZE
    assert len(common) == 39 and len(union) == expected
    # WeGame 2026-12-23 stItem::Unpack (0x4c1cfc5..0x4c1cff2) appends iItem_activity_type + iItem_activity_id (>ii).
    return common + union + bytes(8)


def build_update(items=(), clear=(), quiet=True):
    """3E82 / 3b0c570, records 393b350: u16 position,u8 container,item."""
    items = list(items)
    clear = list(clear)
    if len(items) + len(clear) > 600:
        raise ValueError('native update record bound is 600')
    body = struct.pack('>BI', int(quiet), len(items) + len(clear))
    for item in items:
        body += struct.pack('>HB', item.position, item.container) + item_wire(item)
    for container, position in clear:
        body += struct.pack('>HB', position, container) + item_wire(None)
    return response(0x3e82, body)


def build_result(action, error, template_id, callback):
    """3E81 / 3b0c2d0; debug3b0c3d0 confirms all four field names."""
    return response(0x3e81, struct.pack('>BiIi', action, error, template_id, callback))


def build_used(template_id, count, bound=0):
    """3E84 / 3922530; debug3b0c800 names iItem_tid,iItem_num,bBound."""
    return response(0x3e84, struct.pack('>iiB', template_id, count, bound))


def build_equip_notification(load_guid, unload_guid=0):
    """3E83: ullLoad_rid,ullUnload_rid; bag slot update must precede this."""
    return response(0x3e83, struct.pack('>QQ', load_guid, unload_guid))


def _transfer_row(body,offset):
    source,slot,destination,dest_slot,count=struct.unpack_from('>BHBHH',body,offset)
    return dict(source=source,source_slot=slot,destination=destination,destination_slot=dest_slot,count=count)


def decode_transfer(inner):
    """3E80 action1 / 3b0ad40: source,destination,source-out-count,callback."""
    if len(inner) != 41 or struct.unpack_from('>II',inner) != (41,0x3e80):
        raise ValueError('invalid transfer request envelope')
    if struct.unpack_from('>I',inner,24)[0] != 0x3e80 or inner[28] != 1:
        raise ValueError('not a transfer request')
    return dict(action=1,**_transfer_row(inner,29),callback=struct.unpack_from('>i',inner,37)[0])


def decode_batch_transfer(inner):
    """3E80 action6 / 3B0BA30: up to128 original action1 rows and one callback."""
    from skill_protocol import request_body
    body=request_body(0x3e80,inner)
    if len(body)<9 or body[0]!=6:
        raise ValueError('invalid batch transfer header')
    count=struct.unpack_from('>I',body,1)[0]
    if not 1<=count<=128 or len(body)!=9+count*8:
        raise ValueError('invalid batch transfer count')
    return dict(action=6,rows=[_transfer_row(body,5+i*8) for i in range(count)],
                callback=struct.unpack_from('>i',body,5+count*8)[0])


def decode_drop(inner):
    """3E80 action2 / 3B0AEF0: bCont_type,wSlot_idx,iCount,callback."""
    if (len(inner)!=40 or struct.unpack_from('>II',inner)!=(40,0x3e80)
        or int.from_bytes(inner[24:28],'big')!=0x3e80 or inner[28]!=2):
        raise ValueError('invalid discard request envelope')
    container,position,count,callback=struct.unpack_from('>BHii',inner,29)
    return dict(action=2,container=container,position=position,count=count,callback=callback)


def decode_use(inner):
    """3E80 action3/7/8, 3b0b140, target union3ae87a0.

    Native memory padding is not on the wire. Callback is AFTER the variable
    action union. Arrays are two separate count-sized u16 arrays.
    """
    if len(inner) < 29:
        raise ValueError('short container request')
    size, mid = struct.unpack_from('>II', inner)
    if size != len(inner) or mid != 0x3e80 or struct.unpack_from('>I', inner, 24)[0] != mid:
        raise ValueError('invalid request envelope')
    action = inner[28]
    if action not in (3, 7, 8):
        return None
    body = inner[29:]
    if len(body) < 4:
        raise ValueError('short use')
    container, position, target_type = struct.unpack_from('>BHB', body)
    target_sizes = {0: 4, 1: 8, 2: 16, 3: 8, 4: 4}
    if target_type not in target_sizes:
        raise ValueError('unsupported item target type')
    off = 4 + target_sizes[target_type]
    if len(body) < off + 10:
        raise ValueError('short use tail')
    batch, reward, count = struct.unpack_from('>HHH', body, off)
    off += 6
    if count > 20 or len(body) != off + count * 4 + 4:
        raise ValueError('use array count or trailing bytes')
    slots = list(struct.unpack_from('>' + str(count) + 'H', body, off))
    amounts = list(struct.unpack_from('>' + str(count) + 'H', body, off + count * 2))
    callback = struct.unpack_from('>i', body, off + count * 4)[0]
    return dict(action=action, container=container, position=position,
                target_type=target_type, target=body[4:4+target_sizes[target_type]],
                batch=batch, reward=reward, slots=slots, amounts=amounts,
                callback=callback)


class Inventory:
    def __init__(self, items=(), consumables=(), effect_handler=None):
        self.items = {(i.container, i.position): i for i in items}
        self.consumables = frozenset(consumables)
        self.effect_handler = effect_handler
        self.last_request = None

    def initial_packets(self):
        return [build_update(self.items.values())] if self.items else []

    def handle_request(self, mid, inner):
        if mid != 0x3e80:
            return None
        if len(inner)>28 and inner[28]==1:
            self.last_request=decode_transfer(inner)
            return None  # Equipment eligibility/effect state needs verified config.
        request = decode_use(inner)
        self.last_request = request
        if request is None:
            return None
        # Batch/targeted item effects require more server logic; don't invent it.
        if request['action'] != 3 or request['slots']:
            return None
        key = request['container'], request['position']
        item = self.items.get(key)
        if item is None and request['container']==2:
            return [build_result(request['action'],-117004,0,request['callback'])]
        if not isinstance(item,NormalItem) or item.template_id not in self.consumables or self.effect_handler is None:
            return None
        amount = request['batch'] or 1
        if amount > item.count:
            return None
        # An effect callback must affirm and return native response frames.
        try:
            effects = self.effect_handler(item, amount, request)
        except EffectRejected as rejected:
            return [build_result(request['action'], rejected.error, item.template_id, request['callback'])]
        if effects is None:
            return None
        remaining = item.count - amount
        if remaining:
            updated = replace(item, count=remaining)
            self.items[key] = updated
            update = build_update([updated])
        else:
            del self.items[key]
            update = build_update(clear=[key])
        return [update, *effects, build_used(item.template_id, amount, item.flags & 1),
                build_result(request['action'], 0, item.template_id, request['callback'])]


inventory = Inventory()


def handle_request(mid, inner):
    return inventory.handle_request(mid, inner)


def initial_packets():
    return inventory.initial_packets()


if __name__ == '__main__':
    # Synthetic values test only schemas/state. They are never a default item.
    item = NormalItem(123, 456, 2, 0)
    update = build_update([item])
    assert len(update) == 91 and update[12:17] == bytes.fromhex('0100000001')
    assert update[17:20] == bytes.fromhex('000002')
    assert len(build_update(clear=[(2, 0)])) == 68
    assert len(build_update([EquipmentItem(123,456,0,100)])) == 103
    body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77)
    request = struct.pack('>II', 28+len(body), 0x3e80) + bytes(16) + struct.pack('>I',0x3e80) + body
    use = decode_use(request)
    assert use['position'] == 0 and use['callback'] == 77
    bag = Inventory([item], [123], lambda *_: [])
    assert len(bag.handle_request(0x3e80,request)) == 3 and bag.items[(2,0)].count == 1
    assert len(bag.handle_request(0x3e80,request)) == 3 and not bag.items
    assert bag.handle_request(0x3e80,request)==[build_result(3,-117004,0,use['callback'])]
    for malformed in (request[:-1], request+b'\0', request[:24]):
        try: decode_use(malformed)
        except ValueError: pass
        else: raise AssertionError('malformed request accepted')
    print('native item wire sizes, strict request bounds, decrement and final-slot clear passed')
