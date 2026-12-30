"""共建方案包含形状内的公摊；新摆家具由应用者出材料，旧家具返原提供者。"""
from copy import deepcopy

import housing_villa_catalog as catalog
import housing_villa_grass as grass
import housing_villa_ground as ground
import housing_villa_shared_water as shared
import housing_villa_water as water
import housing_villa_voxels as voxels


def shared_lands(lands):
    grand, sub = catalog.local_lands()[lands[0]][:2]
    slots = {int(catalog.lands()[catalog.local_lands()[land][2]]['iSlotID']) for land in lands}
    return sorted(land for land, address in catalog.local_areas().items()
                  if address[:2] == (grand, sub)
                  and (required := catalog.shared_private_slots().get(int(catalog.lands()[address[2]]['iSlotID'])))
                  and set(required) <= slots)


def capture(store, lands, *, surfaces=None):
    from housing_villa_auction import world_state
    from native_purchase_store import PurchaseError

    world = world_state(store)
    holders = shared.eligible(world, store.actor)
    result = {}
    for land in shared_lands(lands):
        if land not in holders:
            raise PurchaseError('方案关联公摊的共同权属已变化，请重新选择地块。')
        layout = shared.layout(world, land, holders[land])
        saved = {field: deepcopy(layout[field]) for field in ('grass', 'ground', 'voxels') if field in layout}
        if layout.get('entities'):
            saved.update((field, deepcopy(layout[field])) for field in shared.FURNITURE_FIELDS if field in layout)
            if surfaces is not None and land in surfaces:
                saved['surface_z'] = surfaces[land]
        if 'water' in layout:
            # 包边编号属于当前世界账本，方案只冻结水格和实测高度。
            saved['water'] = {field: deepcopy(layout['water'][field]) for field in ('height', 'cells')}
        result[str(land)] = saved
    return result


def validate(records, lands):
    if type(records) is not dict or records.keys() != {str(land) for land in shared_lands(lands)}:
        raise ValueError('共建方案公摊范围与原形状不符')
    for key, saved in records.items():
        land = int(key)
        if type(saved) is not dict or saved.keys()-{'water', 'grass', 'ground', 'voxels', 'surface_z', *shared.FURNITURE_FIELDS}:
            raise ValueError('共建方案公摊地形字段无效')
        from housing_villa_placement import entities, validate as validate_layout
        from housing_villa_schemes import valid_surface

        layout = dict(land=land, version=0, entities=saved.get('entities', []), receipts={})
        layout.update((field, saved[field]) for field in shared.FURNITURE_FIELDS[1:-1] if field in saved)
        validate_layout(layout, catalog.furniture(), public=True)
        contributors = saved.get('contributors', {})
        if (type(contributors) is not dict or contributors.keys() != {str(rid) for rid in entities(layout)}
                or any(type(actor) is not int or not 1 <= actor < 2**64 for actor in contributors.values())):
            raise ValueError('共建方案公摊材料来源无效')
        if 'surface_z' in saved and not valid_surface(saved['surface_z']):
            raise ValueError('共建方案公摊实测地表高度无效')
        if 'water' in saved:
            value = saved['water']
            if type(value) is not dict or value.keys() != {'height', 'cells'}:
                raise ValueError('共建方案公摊水体字段无效')
            water.validate(dict(value, borders=[]), land, ())
        if 'grass' in saved:
            grass.validate(saved['grass'], grass.dimensions(land))
        if 'ground' in saved:
            ground.validate(saved['ground'], ground.dimensions(land))
        if 'voxels' in saved:
            voxels.validate(saved['voxels'], land)


def load(housing, record, lands, rotation):
    from housing_villa_auction import world_state
    from housing_villa_scene import area_access
    from housing_villa_scheme_apply import multi_land_mapping
    from housing_villa_water_state import load as load_terrain
    from native_purchase_store import PurchaseError

    store = housing.store
    world = world_state(store)
    owners = area_access(store)
    source = [int(key) for key in record['public_terrain']]
    target = shared_lands(lands)
    if any(owners.get(land) != 0 for land in target):
        raise PurchaseError('目标公摊的共同权属或正式共建关系已变化。')
    private = [layout['land'] for layout in record['layouts']]
    mapped = multi_land_mapping([*private, *source], [*lands, *target], rotation)[len(private):]
    sources, layouts = load_terrain(store, world, owners)
    return world, owners, sources, layouts, mapped


def prepare(housing, record, mapped, world, owners, sources, previous, changes, rotation, heights):
    from housing_villa_placement import allocate_entity_guid, entities, floor_rid
    from housing_villa_scene import reserved_entity_ids
    from housing_villa_scheme_apply import transformed_layout
    from native_purchase_store import PurchaseError

    store = housing.store
    role_drafts = {source.actor: (source, draft) for source, draft in changes}
    drafts = {draft.villa_furniture['land']: (source, draft) for source, draft in changes
              if draft.villa_furniture != source.state.villa_furniture}
    layouts = deepcopy(previous)
    layouts.update((land, draft.villa_furniture) for land, (_, draft) in drafts.items())
    reserved = reserved_entity_ids(housing, mapped)
    changed_public = set()
    for (key, saved), target in zip(record['public_terrain'].items(), mapped):
        land = int(key)
        current = previous[target]
        if current['version'] == 2**31-1:
            raise PurchaseError('公摊土地操作版本达到上限。')
        layout = layouts[target]
        layout['version'] = current['version']+1
        layout['receipts'] = {}
        saved_furniture = dict(land=land, version=0, entities=saved.get('entities', []), receipts={})
        saved_furniture.update((field, deepcopy(saved[field])) for field in shared.FURNITURE_FIELDS[1:-1] if field in saved)
        height_delta = 0.
        if land != target and saved_furniture['entities']:
            if 'surface_z' not in saved or target not in heights:
                raise PurchaseError('请先加载并保存公摊实测地表高度，再跨地块应用家具方案。')
            height_delta = heights[target]-saved['surface_z']
        actor_draft = role_drafts[store.actor][1]
        changed = transformed_layout(store, actor_draft, saved_furniture, target, rotation,
            layout['version'], height_delta,
            allocator=lambda used: shared.allocate(layout, target, used), public=True, reserved=reserved)
        for field in shared.FURNITURE_FIELDS:
            layout.pop(field, None)
        if changed['entities'] or current.get('entities'):
            layout.update((field, changed[field]) for field in shared.FURNITURE_FIELDS[:-1] if field in changed)
            layout['contributors'] = {str(rid): store.actor for rid in entities(changed)}
        for field, codec in (('grass', grass), ('ground', ground)):
            if field in saved:
                layout[field] = codec.rotated(saved[field], rotation, codec.dimensions(land))
            else:
                layout.pop(field, None)
        if 'voxels' in saved:
            layout['voxels'] = voxels.rotated(saved['voxels'], rotation, land)
        else:
            layout.pop('voxels', None)
        if 'water' in saved:
            if any(style == 2 for _, _, style in saved['water']['cells']) and 1063 not in housing.store.state.furniture:
                raise PurchaseError('方案所需的第二种水体样式尚未解锁。')
            if land == target:
                height = saved['water']['height']
            elif target in heights:
                height = heights[target]
            else:
                raise PurchaseError('请等待目标公摊实测地表高度加载完成后再应用方案。')
            width, height_cells = water.dimensions(land)
            cells = []
            for x, y, style in saved['water']['cells']:
                tx, ty = ((x, y), (y, width-1-x), (width-1-x, height_cells-1-y), (height_cells-1-y, x))[rotation]
                cells.append([tx, ty, style])
            layout['water'] = dict(height=height, cells=cells, borders=deepcopy(current.get('water', {}).get('borders', [])))
        else:
            layout.pop('water', None)
        changed_public.add(target)
    # 在全部私地和公摊目标水格确定后重建包边，不能分两次提交短暂错误拓扑。
    cells = {land: {(x, y): style for x, y, style in layout.get('water', {}).get('cells', ())}
             for land, layout in layouts.items()}
    used = set(layouts) | reserved
    for group in (previous, layouts):
        for land, layout in group.items():
            used.update(row[1] for row in layout.get('water', {}).get('borders', ()))
            used.update(entities(layout));used.add(floor_rid(land))
    for source in sources.values():
        used.update(source.inventory_guids(source.state))
    for land, layout in layouts.items():
        if not layout.get('water'):
            continue
        source = sources.get(land)
        draft = role_drafts[source.actor][1] if source is not None and source.actor in role_drafts else deepcopy(source.state) if source is not None else None
        def allocate():
            rid = (allocate_entity_guid(source, draft, land, used) if source is not None
                   else shared.allocate(layout, land, used))
            used.add(rid)
            return rid
        def neighbor(x, y):
            return water.neighbor_style(land, x, y, cells)
        desired = water.rebuild(layout['water'], land, allocate, neighbors=neighbor)
        if desired == layout['water']:
            continue
        if land not in drafts and land not in changed_public:
            version = previous[land].get('version', 0)
            if version == 2**31-1:
                raise PurchaseError('相邻土地水体版本达到上限。')
            layout['version'] = version+1
        water.validate(desired, land, entities(layout))
        layout['water'] = desired
        if source is None:
            changed_public.add(land)
        else:
            draft.villa_furniture = layout
            drafts[land] = source, draft
            role_drafts[source.actor] = source, draft
    proposed_world = deepcopy(world)
    public_changes = []
    for land in sorted(changed_public):
        proposed_world.setdefault('shared_water', {})[str(land)] = layouts[land]
        public_changes.append((land, previous[land], layouts[land]))
    return proposed_world, list(role_drafts.values()), layouts, public_changes


def notifications(land, previous, desired):
    from housing_villa_scheme_apply import layout_notifications

    return layout_notifications(dict(previous, land=land), dict(desired, land=land), owner=0, union_surface=True)
