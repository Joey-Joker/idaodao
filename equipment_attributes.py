"""Pure unenhanced equipment attribute sources from retained native resources.

Does not derive primary stats, consume lingshi52, or mutate inventory/profile.
Unresolved set/conditional/multiplier attributes fail rather than disappear.
"""
from pathlib import Path
from functools import lru_cache
import json,struct,math
from decimal import Decimal
from additional_attributes import normalize,definitions,f32,MAPPING
from native_attribute_units import wire_precision

HERE=Path(__file__).resolve().parent
PRIMARY={'nSTR':0,'nSTA':1,'nSPI':2,'nDEX':3,'nINS':4,'nRENJIN':5}
DIRECT={
 'nATKWaigongMin':('WAIGONG_ATK_MIN',),'nATKWaigongMax':('WAIGONG_ATK_MAX',),
 'nATKNeigongMin':('NEIGONG_ATK_MIN',),'nATKNeigongMax':('NEIGONG_ATK_MAX',),
 'nDEFWaigong':('WAIGONG_DEF',),'nDEFNeigong':('NEIGONG_DEF',),
 **MAPPING,
}

@lru_cache(maxsize=1)
def fixed_fields():
    rows=json.loads((HERE/'static/items/item_resource_fields.json').read_text(encoding='utf-8'))
    return tuple(r for r in rows if 0x2f0<=r['offset']<=0x3c4 and r['size']==4)

@lru_cache(maxsize=1)
def set_catalog():
    data=json.loads((HERE/'static/equipment/sets.json').read_text(encoding='utf-8'))
    if data.get('schema')!='original-equipment-set-resources' or data.get('version')!=1:
        raise ValueError('Equipment set resource schema mismatch')
    return data

def set_sources(ordinary,career):
    """Count original eight member vectors and apply active flat set rows once.

    ordinary contains (template_id, declared_set_id) for actual equipped items.
    The client display vector at +0x30 is deliberately excluded. Native count
    loops every equipped instance and each of the eight vectors (+0x48..0xf0).
    Mixed tiers use the lowest equipped tier in each original group once.
    """
    from native_equipment_effects import resources as weapon_resources
    corrections=weapon_resources()['set_overrides']
    ordinary=[(tid,corrections[str(tid)]['effective'] if str(tid)in corrections and sid==corrections[str(tid)]['declared'] else sid)for tid,sid in ordinary]
    wanted=sorted({sid for _,sid in ordinary if sid})
    if not wanted:return []
    data=set_catalog();result=[];selected={}
    for sid in wanted:
        row=data['sets'].get(str(sid))
        if row is None:raise ValueError('Missing equipment set resource '+str(sid))
        previous=selected.get(row['group_id'])
        if previous is None or row['level']<previous['level']:selected[row['group_id']]=row
    for row in selected.values():
        sid=row['id'];group=data['groups'][str(row['group_id'])]
        members=[set(v['item_ids']) for v in row['members'] if v['offset'] in range(0x48,0xf1,0x18)]
        if len(members)!=8:raise ValueError('Equipment set member vector layout mismatch')
        # Original town set rule: use the lowest worn tier once. Higher-tier
        # replacements still occupy the same original member part.
        for candidate in group:
            tier=data['sets'][str(candidate)]
            if tier['level']<row['level']:continue
            for index,part in enumerate(tier['members'][1:]):members[index].update(part['item_ids'])
        for tid,declared in ordinary:
            if declared in group and not any(tid in ids for ids in members):
                raise ValueError('Equipment declared set has no original membership '+str(tid))
        count=sum(tid in ids for tid,_ in ordinary for ids in members)
        for index,effect in enumerate(row['effects'],1):
            required=effect['required_count'];aid=effect['property_id'];skill=effect['skill_id']
            if required<=0 or count<required:continue
            if skill:raise ValueError('Unresolved active equipment set skill '+str(skill))
            if not aid:continue
            additional=normalize(aid,source_kind='equipment_set')
            if additional.get('unresolved_nonzero'):raise ValueError('Unresolved equipment set property '+str(aid))
            additional.update(source_kind='equipment_set',source_key='equipment_set:'+str(sid)+':'+str(index)+':'+str(aid),
                              set_id=sid,set_group_id=row['group_id'],set_level=row['level'],
                              set_piece_count=count,set_required_count=required)
            result.append(additional)
    return result

def base_source(row,*,source_key):
    """Native EquipmentTable fixed stats only; primary conversion belongs to owner."""
    raw=bytes.fromhex(row['raw_hex'])
    if len(raw)!=0x6e8 or struct.unpack_from('<I',raw)[0]!=row['id']:
        raise ValueError('Equipment attribute resource identity/stride mismatch')
    primary=[0]*6;fight=[0]*169;applied=[];fields={};unknown=[];defs=definitions()
    for spec in fixed_fields():
        key=spec['name'];value=struct.unpack_from('<f' if key.startswith('f') else '<i',raw,spec['offset'])[0]
        if not math.isfinite(value):raise ValueError('Nonfinite equipment attribute '+key)
        fields[key]=value
        if not value:continue
        if key in PRIMARY:primary[PRIMARY[key]]+=value;continue
        if key in ('nGLI','nJianxin'):continue
        if key not in DIRECT:unknown.append(key);continue
        for suffix in DIRECT[key]:
            enum='E_RES_ATTR_'+suffix;definition=defs.get(enum)
            if definition is None:raise ValueError('Missing equipment attribute definition '+enum)
            index=int(definition['Id'])-1
            precision=wire_precision(index,definition['m_fPrecision'])
            wire=int(f32(f32(float(value))*f32(float(1/precision))))
            fight[index]+=wire
            applied.append(dict(field=key,enum=enum,wire_index=index,wire_value=wire,precision=str(precision)))
    if unknown:raise ValueError('Unsupported nonzero equipment fields '+str(row['id'])+': '+','.join(unknown))
    return dict(source_key=source_key,source_kind='equipment_fixed',template_id=row['id'],
                primary=primary,fight=fight,explicit_rating=fields.get('nGLI',0),
                explicit_pve_rating=fields.get('nJianxin',0),fields=fields,
                field_sources=applied,unresolved_nonzero=[],
                policy='native-equipment-fixed-and-additional-flat_primary-once-by-owner')

def select_physical_equipment(equipped,active_container=1):
    """Select combat/legacy physical items without applying appearance stats.

    Actor+0x1238 is the active equipment container (1 or 8), not career. Native
    readers prefer that page, and use the other page only if its slot is empty.
    Both pages can therefore contain the same slot without duplicate identity.
    """
    if type(active_container) is not int or active_container not in (1,8):
        raise ValueError('Invalid active equipment container')
    pages={1:{},8:{}};guids=set()
    for item in equipped:
        container=getattr(item,'container',None)
        if container not in pages:continue
        slot=getattr(item,'position',None);guid=getattr(item,'guid',None)
        if type(slot)is not int or not 0<=slot<=50:raise ValueError('Unsupported ordinary equipment slot')
        if slot>=16:
            from native_equipment_catalog import catalog
            appearance=catalog().row(item.template_id)
            if not appearance.get('legacy_appearance')or slot not in appearance['allowed_slots']:raise ValueError('Unsupported physical appearance slot')
        if type(guid) is not int or guid<=0 or guid in guids or slot in pages[container]:
            raise ValueError('Duplicate/invalid equipped identity or slot')
        guids.add(guid);pages[container][slot]=item
    primary=pages[active_container];secondary=pages[8 if active_container==1 else 1]
    return [primary.get(slot,secondary.get(slot))for slot in sorted(primary.keys()|secondary.keys())]

def select_equipment(equipped,active_container=1):
    """Only original combat slots contribute stats; legacy clothes are visual."""
    return [item for item in select_physical_equipment(equipped,active_container)if item.position<16]

def sources(equipped,career,level,*,catalog=None,active_container=1):
    """Return fresh flat sources for the native active/fallback ordinary page.

    Career/level qualification is separately owned by the equipment catalog.
    The caller feeds these sources into native_growth_profile.apply_sources
    exactly once, including starter weapons; its base is intrinsic level data.
    Equipment lingshi extensions are deliberately not counted here.
    """
    if type(career) is not int or not 0<=career<=13 or type(level) is not int or not 1<=level<=200:
        raise ValueError('Invalid equipment attribute career/level')
    if catalog is None:
        from native_equipment_catalog import catalog as original_catalog
        catalog=original_catalog()
    result=[];seen=set();slots=set();ordinary=[]
    for item in select_equipment(equipped,active_container):
        slot=getattr(item,'position',None);guid=getattr(item,'guid',None)
        if type(slot) is not int or not 0<=slot<16:raise ValueError('Unsupported ordinary equipment slot')
        if type(guid) is not int or guid<=0 or guid in seen or slot in slots:raise ValueError('Duplicate/invalid equipped identity or slot')
        seen.add(guid);slots.add(slot)
        row=catalog.row(item.template_id);key='equipment:'+str(guid)
        raw=bytes.fromhex(row['raw_hex'])
        if len(raw)!=0x6e8:raise ValueError('Equipment attribute resource stride mismatch')
        from native_equipment_effects import validate_effects
        validate_effects(row)
        set_id=struct.unpack_from('<I',raw,0x4f4)[0]
        ordinary.append((item.template_id,set_id))
        result.append(base_source(row,source_key=key+':fixed'))
        for number,offset,cond_offset in ((1,0x3c8,None),(2,0x3d4,0x3cc),(3,0x3e0,0x3d8)):
            aid=struct.unpack_from('<i',raw,offset)[0]
            if not aid:continue
            if cond_offset is not None:
                cond=struct.unpack_from('<i',raw,cond_offset)[0]
                if cond!=0:raise ValueError('Unresolved equipment Property'+str(number)+' condition '+str(cond)+' for item '+str(item.template_id))
            additional=normalize(aid,source_kind='equipment_property'+str(number))
            if additional.get('unresolved_nonzero'):raise ValueError('Unresolved equipment additional row '+str(aid))
            additional['source_key']=key+':property'+str(number)+':'+str(aid)
            result.append(additional)
        from identity_craft_affixes import validate_item_fields
        validate_item_fields(item.affixes,item.affix_additions,item.affix_reset_id)
        for number,aid in enumerate(item.affix_additions,1):
            additional=normalize(aid,source_kind='equipment_craft_affix')
            if additional.get('unresolved_nonzero'):raise ValueError('Unresolved crafted equipment affix '+str(aid))
            additional['source_key']=key+':craft_affix'+str(number)+':'+str(aid)
            result.append(additional)
    result.extend(set_sources(ordinary,career))
    return result
