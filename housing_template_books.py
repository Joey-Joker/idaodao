"""The original repair-book gifts, estate template collection and furniture awards."""

from collections import Counter
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from skill_protocol import request_body, response


ROOT = Path(__file__).resolve().parent / 'static'
ASSETS = ROOT / 'mall/villa_template_book_original_assets_20261119.json'
ORIGINAL = ROOT / 'gifts/item_gift_rows.json'
PARENTS = (182456, 182465, 182473, 182483, 182484, 182485)
QUERY, SYNC = 0x7289, 0x728A
TEMPLATE_QUERY, TEMPLATE_QUERY_REPLY = 0x728D, 0x728E
TEMPLATE_APPLY, TEMPLATE_APPLY_REPLY = 0x7291, 0x7292
FURNITURE_OP = re.compile(
    r'\s*(?:LuaVWhIncItem\((\d+),(\d+)\)|'
    r'if LuaVWhIsUnlock\((\d+)\) then LuaAddActorMoney\((1|21),(\d+),false\) end)')
WALLETS = {1: 'bound_silver', 21: 'villa_shells'}
AUTO_TEMPLATE_ONE_FURNITURE = frozenset((502, 601))


@cache
def assets():
    source = json.loads(ASSETS.read_bytes())
    if source['schema'] != 'original-villa-template-book-assets-v1':
        raise ValueError('Invalid original estate book asset data')
    return ({int(k): row for k,row in source['templates'].items()},
            {int(k): row for k,row in source['furniture'].items()})



@cache
def unlock_books():
    source = ROOT / 'mall/villa_unlock_books19_20261206.json'
    raw = source.read_bytes()
    if sha256(raw).hexdigest() != 'ff5a7bfe8bae5f4165c9c59936e3b63adc1ed766d9d4dd54b36e0ca2e097b9f6':
        raise ValueError('Original furniture unlock books changed')
    return json.loads(raw)


def apply_gift_rules(catalog):
    from housing_furniture import SIM_NOTICE

    templates, furniture = assets()
    rows = json.loads(ORIGINAL.read_bytes())['items']
    children = set()
    for item in PARENTS:
        key = str(item)
        row = rows[key]
        script = row['other_effect']
        calls = re.fullmatch(r'LuaVillaUnlockTemplate\((\d+)\)((?: AddGoods\(\d+,1\))+)',script)
        notice = re.fullmatch(r'LuaSendNotice\("([^"]+)"\) return true',row['condition'])
        if calls is None or notice is None:
            raise ValueError(f'Unknown estate template book rule {item}')
        template = int(calls[1])
        grants = [int(tid) for tid in re.findall(r'AddGoods\((\d+),1\)',calls[2])]
        if template not in templates or templates[template]['Name'] not in notice[1]:
            raise ValueError(f'Original estate template name mismatch for {item}')
        children.update(grants)
        catalog['items'][key] = dict(id=item, name=row['name'], min_level=row['min_level'],
            max_level=row['max_level'], binding=2, cooldown_ms=row['cooldown'], script=script,
            mode='native_villa_template_book', villa_template=template, villa_notice=notice[1],
            grants=[dict(template_id=tid,count=1,binding=2,bound=True) for tid in grants])
        catalog['unsupported'].pop(key, None)
    condition = ('if LuaVWhIsInSim() or LuaSumeruIsInRoom() then LuaSendNotice("'
                 + SIM_NOTICE + '") return false else return true end')
    covered = set()
    for item in sorted(children):
        key = str(item)
        row = rows[key]
        script = row['other_effect'].strip()
        if row['condition'] != condition:
            raise ValueError(f'Unknown estate furniture book rule {item}')
        operations = []
        at = 0
        while at < len(script):
            op = FURNITURE_OP.match(script,at)
            if op is None:
                raise ValueError(f'Unknown original furniture book instruction {item} at {at}')
            args = tuple(int(v) for v in op.groups() if v is not None)
            if args[0] not in furniture or args[-1] <= 0:
                raise ValueError(f'Unknown estate furniture/reward in {item}')
            covered.add(args[0])
            operations.append(args)
            at = op.end()
        if not operations:
            raise ValueError(f'Empty original furniture book {item}')
        catalog['items'][key] = dict(id=item, name=row['name'], min_level=row['min_level'],
            max_level=row['max_level'], binding=2, cooldown_ms=row['cooldown'], script=script,
            mode='native_villa_furniture_book', villa_furniture=operations, grants=[])
        catalog['unsupported'].pop(key,None)
    if len(children)!=18 or set(furniture)!=covered:
        raise ValueError('Incomplete original estate book inventory')
    for item in (*PARENTS,*children):
        row = rows[str(item)]
        if (row['sex'] != [1,2,3] or row['careers'] != [-1] or row['other_batch_effect']
                or (row['batch_max'],row['use_num'],row['extra_type']) != (1,1,0)):
            raise ValueError(f'Unsupported estate book item restrictions {item}')


    from gift_catalog import compile_row

    items = json.loads((ROOT / 'mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, entry in unlock_books()['items'].items():
        row = entry['row']
        if rows[key] != row or policies[key] != entry['policy'] or row['condition'] != condition:
            raise ValueError('Original furniture unlock rule changed: ' + key)
        rule = compile_row(dict(row, condition='', other_effect=f'AddGoods({key},1,true)'),
                           items, {int(key): entry['policy']['binding']})
        rule.update(mode='native_villa_furniture_book', script=row['other_effect'],
                    grants=[], villa_furniture=[(fid, 0) for fid in entry['furniture']])
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)


def validate_templates(templates):
    if (type(templates) is not list or any(type(tid) is not int for tid in templates)
            or templates != sorted(set(templates)) or any(tid not in assets()[0] for tid in templates)):
        raise ValueError('Invalid saved estate templates')


def unlock_template(state, template):
    if template not in state.villa_templates:
        state.villa_templates = sorted([*state.villa_templates,template])


def unpack_furniture(housing, proposed, operations):
    from housing_furniture import MAX_COUNT, SIM_NOTICE
    from native_purchase_store import PurchaseError

    if housing.is_sumeru():
        raise PurchaseError(SIM_NOTICE)
    modified = {}
    money = Counter()
    for operation in operations:
        fid = operation[0]
        if len(operation)==3:
            if fid in proposed.furniture:
                money[WALLETS[operation[1]]] += operation[2]
        else:
            quantity = proposed.furniture.get(fid,0)+operation[1]
            if quantity > MAX_COUNT:
                raise PurchaseError('别业家具仓库数量达到上限，图纸未消耗。')
            proposed.furniture[fid] = modified[fid] = quantity
    return modified, [dict(currency=k,count=v) for k,v in money.items()]


def snapshot(state):
    from housing_villa_schemes import ids

    # stPattern_list_rsp: player schemes, unlocked template PIDs, player blueprints.
    schemes = ids(state)
    unlocked = state.villa_templates
    blueprints = [int(pid) for pid in state.villa_schemes.get('blueprints', {})]
    return response(SYNC,struct.pack(f'>i{len(schemes)}Qi{len(unlocked)}Qi{len(blueprints)}Q',
                                    len(schemes),*schemes,len(unlocked),*unlocked,len(blueprints),*blueprints))


def query(store, inner):
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    if request_body(QUERY,inner)!=bytes(4):
        raise ValueError('Invalid estate template inventory request')
    return [snapshot(store.state)]


TEMPLATE_RULES = {
    1: dict(name='苏式·玉堂春', furniture=(502, 601)),
    5: dict(name='深宅大院', furniture=(506, 569)),
    6: dict(name='雕梁画栋', furniture=(508, 586)),
    7: dict(name='阡陌纵横', furniture=(507, 577)),
}


def _template_rows(store, land, template, surface_z, draft, rotation, *, reserved=()):
    import housing_villa_catalog as catalog
    import housing_villa_placement as placement
    from housing_placement_protocol import EntityCreate, pack_create_entity

    recipe = TEMPLATE_RULES[template]['furniture']
    attributes = catalog.lands()[catalog.local_lands()[land][2]]
    cx = int(attributes['iPosX'])+int(attributes['iLengthX'])/2
    cy = int(attributes['iPosY'])+int(attributes['iLengthY'])/2
    used = (store.inventory_guids(draft) | placement.entities(draft.villa_furniture).keys()
            | {land, placement.floor_rid(land)} | set(reserved))
    from math import sqrt

    half = sqrt(.5)
    delta = ((0., 0., 0., 1.), (0., 0., -half, half),
             (0., 0., -1., 0.), (0., 0., -half, -half))[rotation]
    offsets = ((0., 0., 0.), (-2600., 1800., 0.))
    rows = []
    for index, tid in enumerate(recipe):
        rid = placement.allocate_entity_guid(store, draft, land, used)
        used.add(rid)
        offset = placement._rotate(delta, offsets[index])
        rows.append(EntityCreate(rid, tid, land,
                                 (float(cx+offset[0]), float(cy+offset[1]), float(surface_z)),
                                 delta, 0, 10, 0, 0, 0, bytes(4)))
    return dict(land=land, version=draft.villa_furniture.get('version', 0)+1,
                entities=[pack_create_entity(row).hex() for row in rows], receipts={})


def _pattern_info(store, template, land=0):
    import housing_villa_catalog as catalog
    name = TEMPLATE_RULES[template]['name'].encode()+b'\0'
    detail = struct.pack('>iQiiiQ', 1, store.actor, catalog.MAP, 0, 1, land)
    client = struct.pack('>I', 0)+struct.pack('>I', len(name))+name+struct.pack('>ii', 0, 0)
    materials = TEMPLATE_RULES[template]['furniture']
    summary = struct.pack('>i', len(materials))+b''.join(struct.pack('>HH', tid, 1) for tid in materials)
    # ullPid + stBase + client metadata + the real local recipe summary.
    return struct.pack('>Q', template)+detail+client+summary


def _template_query(store, inner):
    from skill_protocol import request_body, response
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    payload = request_body(TEMPLATE_QUERY, inner)
    if len(payload) != 16:
        return []
    ptype, count, template = struct.unpack('>iiQ', payload)
    if ptype != 1 or count != 1 or template not in TEMPLATE_RULES:
        return []
    context = store.state.travel['instance']
    land = context['id'] if context is not None else 0
    return [response(TEMPLATE_QUERY_REPLY, struct.pack('>ii', 0, 1)
                     + _pattern_info(store, template, land))]


def _template_apply(store, housing, inner):
    import housing_villa_catalog as catalog
    import housing_villa_placement as placement
    import housing_villa_scheme_apply as scheme_apply
    from housing_villa_scene import edit_observers, reserved_entity_ids, sent_updates, union_surface, visitable
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from native_raid_team import MAX_OUTBOX
    from native_system_chat import build_system_chat
    from skill_protocol import response

    from housing_villa_protocol import body
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    payload = body(TEMPLATE_APPLY, store.actor, inner)
    if len(payload) < 33:
        return []
    ptype, template, count = struct.unpack_from('>iQi', payload)
    if ptype != 1 or count != 1 or template not in TEMPLATE_RULES:
        return []
    land, = struct.unpack_from('>Q', payload, 16)
    access_size, = struct.unpack_from('>I', payload, 24)
    access_start, access_end = 28, 28+access_size
    if (not 1 <= access_size <= 64 or access_end+4 != len(payload)
            or payload[access_end-1] or b'\0' in payload[access_start:access_end-1]):
        return []
    rotation, = struct.unpack_from('>i', payload, access_end)
    if rotation not in range(4):
        return []

    def reply(error=0):
        return response(TEMPLATE_APPLY_REPLY, struct.pack('>iiQ', error, 1, template))

    with transaction_lock(store), purchase_save_guard:
        try:
            store.assert_current_save()
            owners = visitable(store)
            context = store.state.travel['instance']
            if (owners.get(land) != store.actor or context is None
                    or context['id'] != land or context['phase'] != 'active'
                    or store.state.travel['pending']
                    or (context['plane_id'], context['map_id']) != (catalog.PLANE, catalog.MAP)):
                raise PurchaseError('请进入本人别业后应用本地重建模板。')
            if template != 1 and template not in store.state.villa_templates:
                raise PurchaseError('该别业模板尚未解锁。')
            if housing.villa.ready is None or housing.villa.ready[0] != land or housing.villa.surface_z is None:
                raise PurchaseError('请等待当前别业地表高度加载完成后再应用模板。')
            previous = store.state.villa_furniture
            if previous and previous['land'] != land:
                raise PurchaseError('别业家具布局与当前土地不一致。')
            version = previous['version'] if previous else 0
            token = sha256(housing.nonce.encode()+inner).hexdigest()
            previous_digest = scheme_apply.layout_digest(previous)
            if store.state.villa_schemes.get('applications', {}).get(token) == [
                    land, version, previous_digest]:
                return [reply()]
            draft = deepcopy(store.state)
            desired = _template_rows(store, land, template, housing.villa.surface_z, draft, rotation,
                                     reserved=reserved_entity_ids(housing, (land,)))
            scheme_apply.settle_inventory(store, draft, previous, desired)
            if version == 2**31-1:
                raise PurchaseError('别业土地操作版本达到上限。')
            desired['version'] = version+1
            placement.validate(desired, draft.furniture)
            digest = scheme_apply.layout_digest(desired)
            if not draft.villa_schemes:
                draft.villa_schemes = dict(slots={}, receipts={}, applications={})
            applications = draft.villa_schemes.setdefault('applications', {})
            notifications = scheme_apply.layout_notifications(
                previous, desired, union_surface=union_surface(store), owner=store.actor)
            observers = edit_observers(housing, land, set(owners.values()))
            if any(view.housing is not housing and len(view.edits)+len(notifications) > MAX_OUTBOX
                   for view in observers):
                raise PurchaseError('同地块成员的别业同步队列已满，请稍后再应用模板。')
            applications[token] = [land, version+1, digest]
            while len(applications) > 128:
                del applications[next(iter(applications))]
            draft.villa_furniture = desired
            bag_changed = draft.items != store.state.items
            store._commit(draft)
        except (PurchaseError, OSError) as error:
            return [reply(-1), build_system_chat(str(error), server_time=int(store.wall_clock()))]

    pending = []
    for view in observers:
        if view.housing is housing:
            pending.extend(view.edits)
            view.edits.clear()
        else:
            view.edits.extend(notifications)
    bag_packets = []
    if bag_changed:
        housing.mall._restore()
        bag_packets = housing.mall.snapshot_packets()
    notice = build_system_chat(f'已应用本地重建别业模板：{TEMPLATE_RULES[template]["name"]}。',
                               server_time=int(store.wall_clock()))
    return sent_updates(housing, [reply(), *pending, *notifications, *bag_packets,
                                  placement.warehouse_snapshot(store.state, store=store), notice])


def reconstructed_request(store, housing, mid, inner):
    if mid == TEMPLATE_QUERY:
        return _template_query(store, inner)
    if mid == TEMPLATE_APPLY:
        return _template_apply(store, housing, inner)
    raise ValueError('Unknown estate template request')
