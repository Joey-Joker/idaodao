"""Pure wardrobe -> ActorInfo equipment projection, without persistence.

Wardrobe stores FashionTable IDs in35 positions16..50. ActorInfo carries
equipment template IDs:44 prefix IDs plus7 optional extension IDs. Preserve
hair33, riding29 and standing-pose50 in their own equipment positions; never
reinterpret them as mesh/avatar/animation IDs.
"""
from functools import lru_cache
from pathlib import Path
import json
import math
import time
from fashion_protocol import build_set_wire,decode_set_wire
from native_items import EquipmentItem

CATALOG=Path(__file__).resolve().parent/'static/mall/fashion_resources/fashion_catalog.json'
CATALOG_1223=Path(__file__).resolve().parent/'static/mall/fashion_resources/fashion_catalog_1223.json'

class FashionProjectionError(ValueError):
    pass

def _integer(value,lo,hi,label):
    if type(value) is not int or not lo<=value<=hi:
        raise FashionProjectionError('Invalid '+label)
    return value

@lru_cache(maxsize=1)
def _catalog():
    data=json.loads(CATALOG.read_text(encoding='utf-8'))
    if CATALOG_1223.exists():
        extra=json.loads(CATALOG_1223.read_text(encoding='utf-8'))
        fashions=dict(data['fashions'])
        for fid,entry in extra.get('fashions',{}).items():
            fashions.setdefault(fid,entry)
        data=dict(data,fashions=fashions)
    return data

def _definitions(catalog):
    catalog=_catalog() if catalog is None else catalog
    if type(catalog) is not dict or catalog.get('schema')!='tianya-original-fashion-catalog' or catalog.get('version')!=1:
        raise FashionProjectionError('Unsupported fashion catalog')
    return catalog['fashions']

def _base_equipment(equipment):
    if equipment is None:return [0]*51
    if type(equipment) not in (list,tuple) or len(equipment)!=51:
        raise FashionProjectionError('Expected51 equipment template IDs')
    return [_integer(v,0,2**31-1,'equipment template ID') for v in equipment]

def project_fashion_set(set_wire,*,catalog=None,equipment=None):
    """Map a validated outfit to51 item-template slots; no ownership grant.

    Existing equipment positions0..15 are preserved. All35 wardrobe positions
    are absolute: zero removes a former fashion choice in that position.
    Dye/adjustment/face-model fields are retained verbatim as metadata, because
    their separate ActorInfo codecs must be handled by the protocol owner.
    """
    if type(set_wire) is not bytes:raise FashionProjectionError('Fashion set wire must be bytes')
    try:outfit=decode_set_wire(set_wire)
    except ValueError as exc:raise FashionProjectionError(str(exc)) from exc
    definitions=_definitions(catalog);result=_base_equipment(equipment);selected=[]
    for slot,fashion_id in enumerate(outfit['fashion_ids']):
        _integer(fashion_id,0,9999,'wardrobe FashionTable ID')
        position=slot+16;result[position]=0
        if fashion_id==0:continue
        row=definitions.get(str(fashion_id))
        if type(row) is not dict or row.get('fashion_id')!=fashion_id:
            raise FashionProjectionError('Unknown fashion resource')
        allowed=row.get('allowed_set_slots')
        if type(allowed) is not list or slot not in allowed:
            raise FashionProjectionError('Fashion resource does not belong to outfit slot')
        item_id=_integer(row.get('item_id'),1,2**31-1,'fashion equipment template ID')
        result[position]=item_id
        selected.append(dict(set_slot=slot,equipment_position=position,fashion_id=fashion_id,
                             item_id=item_id,type_string=row.get('type_string','')))
    caveats=[]
    if outfit['fashion_ids'][17]:caveats.append('Hair item is retained at equipment33; selection-room model/hair consumer must be verified')
    if outfit['fashion_ids'][34]:caveats.append('Standing-pose item is retained at equipment50; animation conversion is a separate native consumer')
    if outfit['adjustment_count']:caveats.append('Original adjustment metadata retained; separate appearance adjustment codec required')
    if outfit['face_model_slot']:caveats.append('Face-model selection retained; full model synchronization requires its native consumer')
    return dict(equipment=result,selected=selected,fashion_ids=list(outfit['fashion_ids']),
        name=outfit['name'],dye=list(outfit['dye']),tie_dye=list(outfit['tie_dye']),
        adjustment_count=outfit['adjustment_count'],adjustments=outfit['adjustments'],
        face_model_slot=outfit['face_model_slot'],render_caveats=caveats)

def _field(state,key,default):
    return state.get(key,default) if type(state) is dict else getattr(state,key,default)

def _saved_equipment(state,now):
    """Resolve current active1/8 combat/legacy items with per-slot fallback.

    Container52 is Lingshi and has overlapping position numbers. It must not
    replace the weapon/head IDs in this array.
    """
    equipment=[0]*51;seen=set()
    records=_field(state,'equipped',[])
    if type(records) is not list:raise FashionProjectionError('Invalid saved equipment records')
    for item in records:
        if type(item) is not EquipmentItem:raise FashionProjectionError('Unexpected saved equipment type')
    from equipment_state import active_container
    from equipment_attributes import select_physical_equipment
    progress=_field(state,'cultivation',{})
    if type(progress) is not dict:raise FashionProjectionError('Invalid saved cultivation state')
    live=[item for item in records if not item.expire_time or item.expire_time>now]
    try:chosen=select_physical_equipment(live,active_container(progress.get('equipment',{})))
    except ValueError as error:raise FashionProjectionError(str(error)) from error
    for item in chosen:
        position=_integer(item.position,0,50,'physical equipment position')
        if position in seen:raise FashionProjectionError('Duplicate physical equipment position')
        seen.add(position)
        equipment[position]=_integer(item.template_id,1,2**31-1,'physical equipment template ID')
    return equipment

def project_role_fashion(state,*,catalog=None,equipment=None,now=None):
    """Resolve a loaded role's active outfit without saving or creating it.

    Missing active outfit / unowned / mismatched resources raise. Expired
    temporary selections are removed from the effective view, not the save.
    Active0 explicitly means no wardrobe outfit. Unsaved sets are never
    synthesized or unlocked. State and caller equipment remain unchanged.
    """
    index=_integer(_field(state,'fashion_active',0),0,30,'active fashion set')
    definitions=_definitions(catalog)
    if index==0:
        wire=build_set_wire()
    else:
        sets=_field(state,'fashion_sets',{})
        if type(sets) is not dict:raise FashionProjectionError('Invalid saved fashion sets')
        saved=sets.get(index)
        if type(saved) is not str:raise FashionProjectionError('Active fashion set is not saved')
        try:wire=bytes.fromhex(saved)
        except ValueError as exc:raise FashionProjectionError('Invalid saved fashion set hex') from exc
    instant=time.time() if now is None else now
    if type(instant) not in (int,float) or not math.isfinite(instant):raise FashionProjectionError('Invalid projection timestamp')
    owned=_field(state,'fashion_owned',{})
    if type(owned) is not dict:raise FashionProjectionError('Invalid owned fashion records')
    physical=_saved_equipment(state,instant)if equipment is None else equipment
    projection=project_fashion_set(wire,catalog=catalog,equipment=physical)
    for selected in projection['selected']:
        fid=selected['fashion_id'];row=definitions[str(fid)]
        if fid not in owned and not row.get('not_need_collect'):
            raise FashionProjectionError('Selected fashion is not owned')
        _integer(owned.get(fid,0),0,2**31-1,'fashion expiry')
    from fashion_expiry import effective_set_wire
    try:effective=effective_set_wire(wire,owned,instant)
    except ValueError as error:raise FashionProjectionError(str(error))from error
    if effective!=wire:projection=project_fashion_set(effective,catalog=catalog,equipment=physical)
    if equipment is None:
        # A zero wardrobe selection reveals the actual physical underlayer.
        # project_fashion_set still clears arbitrary former wardrobe choices.
        for position in range(16,51):
            if not projection['fashion_ids'][position-16]:projection['equipment'][position]=physical[position]
    projection['active_set']=index
    from fashion_dye_state import selected_wire
    from fashion_dye_protocol import EMPTY_TIE_DYE
    records=_field(state,'fashion_dyes',{});dyes=[]
    tie_records=_field(state,'fashion_tie_dyes',{});tie_dyes=[]
    for selected in projection['selected']:
        fid=selected['fashion_id'];record=records.get(fid)
        if record is not None:
            wire=selected_wire(record,projection['dye'][selected['set_slot']])
            if wire[0]:dyes.append((selected['equipment_position'],1,wire))
        tie_record=tie_records.get(fid)
        if tie_record is not None:
            wire=selected_wire(tie_record,projection['tie_dye'][selected['set_slot']])
            if wire!=EMPTY_TIE_DYE:tie_dyes.append((selected['equipment_position'],1,wire))
    projection['equip_dyes']=dyes
    projection['equip_tie_dyes']=tie_dyes
    return projection

def role_fashion_equipment(state,*,catalog=None,equipment=None,now=None):
    """Return51 equipment template IDs suitable for the audited Avatar codec."""
    return project_role_fashion(state,catalog=catalog,equipment=equipment,now=now)['equipment']

def encode_role_avatar(projection):
    from role_appearance_protocol import encode_avatar
    equipment=projection['equipment']
    return encode_avatar(equipment,ext_count=7 if any(equipment[44:]) else 0,
                         dyes=projection['equip_dyes'],tie_dyes=projection['equip_tie_dyes'])

def project_role_appearance(role,state,*,catalog=None,now=None):
    """Selection-list adapter for a role and its separately loaded state.

    A missing purchase save returns None; it does not create wardrobe defaults
    or turn a missing save into an empty authoritative outfit. The caller's
    read-only loader must validate that the save belongs to this actor.
    """
    if type(role) is not dict:raise FashionProjectionError('Invalid role identity')
    actor=_integer(role.get('actor_id'),1,2**64-1,'role actor ID')
    if state is None:return None
    result=project_role_fashion(state,catalog=catalog,now=now)
    result['actor_id']=actor
    return result
