"""预共建关系与土地竞拍共用世界账本。"""
import housing_villa_catalog as catalog

DIFFERENT_UNION = -7812555
DISTRICT_FULL = -7812557
DIFFERENT_DISTRICT = -7812558


def validate(rows, epoch, *, formal=False):
    from native_purchase_store import PurchaseError, integer

    if type(rows) is not list:
        raise PurchaseError('预共建关系账本无效')
    actors = set()
    for row in rows:
        if type(row) is not dict:
            raise PurchaseError('正式共建关系记录无效' if formal else '预共建关系记录无效')
        keys = row.keys()
        if (formal and keys != {'members', 'created'} or not formal and keys not in
                ({'members', 'created'}, {'members', 'created', 'district'},
                 {'members', 'created', 'district', 'begin'})):
            raise PurchaseError('正式共建关系记录无效' if formal else '预共建关系记录无效')
        integer(row['created'], epoch, 2**31-1, '预共建创建时间')
        if not formal and 'begin' in row:
            integer(row['begin'], epoch, 2**31-1, '预共建竞拍开始时间')
        if not formal and 'district' in row and row['district'] is not None:
            address = row['district']
            districts = {(*catalog.local_lands()[rid][:2], int(catalog.lands()[tid]['iDistrictID']))
                         for rid, (_, _, tid) in catalog.local_lands().items()}
            if (type(address) is not list or len(address) != 3
                    or any(type(value) is not int for value in address) or tuple(address) not in districts):
                raise PurchaseError('预共建里弄无效')
        members = row['members']
        if type(members) is not list or not 2 <= len(members) <= 5:
            raise PurchaseError('预共建人数无效')
        for actor in members:
            integer(actor, 1, 2**64-1, '预共建成员')
            if actor in actors:
                raise PurchaseError('角色不能同时加入多个预共建关系')
            actors.add(actor)


def membership(state, actor, *, formal=False):
    key = 'formal_unions' if formal else 'pre_unions'
    return next((row for row in state.get(key, ()) if actor in row['members']), None) if state else None


def district(land):
    grand, sub, tid = catalog.local_lands()[land]
    return grand, sub, int(catalog.lands()[tid]['iDistrictID'])


def bid_error(state, members, land):
    target = district(land)
    if len(members) > int(catalog.lands()[catalog.local_lands()[land][2]]['iHouseCount']):
        return DISTRICT_FULL
    group = membership(state, members[0])
    if group is not None and group.get('district') is not None and tuple(group['district']) != target:
        return DIFFERENT_DISTRICT
    if any(entry[0] in members and district(int(key)) != target for key, entry in state['lots'].items()):
        return DIFFERENT_DISTRICT
    return 0


def bid_districts(state, actor):
    group = membership(state, actor)
    if group is None:
        return set()
    if group.get('district') is not None:
        return {tuple(group['district'])}
    return {district(int(key)) for key, entry in state['lots'].items() if entry[0] in group['members']}


def owned_land(state, actor):
    return next((int(key) for key, entry in state['lots'].items() if entry[0] == actor and entry[4]), None)


def connected(lands):
    if len(lands) < 2:
        return False
    rows = {land: catalog.lands()[catalog.local_lands()[land][2]] for land in lands}
    edges = {land: set() for land in lands}
    for left, a in rows.items():
        ax, ay, aw, ah = (int(a[key]) for key in ('iPosX', 'iPosY', 'iLengthX', 'iLengthY'))
        for right, b in rows.items():
            if right <= left:
                continue
            bx, by, bw, bh = (int(b[key]) for key in ('iPosX', 'iPosY', 'iLengthX', 'iLengthY'))
            horizontal = min(ax+aw, bx+bw) > max(ax, bx) and abs(max(ay, by)-min(ay+ah, by+bh)) == 400
            vertical = min(ay+ah, by+bh) > max(ay, by) and abs(max(ax, bx)-min(ax+aw, bx+bw)) == 400
            if horizontal or vertical:
                edges[left].add(right)
                edges[right].add(left)
    visited = set()
    pending = [lands[0]]
    while pending:
        land = pending.pop()
        if land not in visited:
            visited.add(land)
            pending.extend(edges[land] - visited)
    return len(visited) == len(lands)


def detach(state, actor, *, formal):
    group = membership(state, actor, formal=formal)
    if group is None:
        return ()
    rows = state['formal_unions' if formal else 'pre_unions']
    rows.remove(group)
    remaining = [member for member in group['members'] if member != actor]
    lands = [owned_land(state, member) for member in remaining] if formal else []
    if len(remaining) < 2 or formal and (None in lands or not connected(lands)):
        return ()
    rows.append(dict(group, members=remaining))
    return tuple(remaining)


def settle_closed_districts(state, rounds):
    if not rounds:
        return False
    changed = False
    kept = []
    formal = state.setdefault('formal_unions', [])
    for group in state.get('pre_unions', []):
        begin = group.get('begin')
        if begin is None:
            begin = min((entry[2] for entry in state['lots'].values()
                         if entry[0] in group['members']), default=None)
        target = tuple(group['district']) if group.get('district') is not None else None
        if (target, begin) not in rounds:
            kept.append(group)
            continue
        lands = [owned_land(state, actor) for actor in group['members']]
        if None not in lands and all(district(land) == target for land in lands) and connected(lands):
            formal.append(dict(members=list(group['members']), created=group['created']))
        changed = True
    if changed:
        state['pre_unions'] = kept
    return changed
