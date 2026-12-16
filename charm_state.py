"""与角色背包共同提交的魅力领奖和置顶记录。"""
SAVE_VERSION = 249


def ensure(state):
    if not state.charm:
        state.charm = dict(progress=[], levels={}, pins={})
    return state.charm


def validate(state):
    if state.charm == {}:
        return
    from achievement_catalog import catalog as achievements
    from charm_catalog import ACHIEVEMENT_TYPES, catalog
    from achievement_progress import completed
    data = state.charm
    if type(data) is not dict or set(data) not in ({'progress', 'levels', 'pins'}, {'progress', 'levels', 'pins', 'snapshots'}):
        raise ValueError('魅力存档字段错误')
    if 'snapshots' in data:
        from charm_snapshots import validate as validate_snapshots
        validate_snapshots(data['snapshots'])
    progress, levels, _ = catalog()
    claimed = data['progress']
    if (type(claimed) is not list
            or any(type(rid) is not int or rid not in progress for rid in claimed)
            or len(claimed) != len(set(claimed))):
        raise ValueError('魅力进度领奖记录错误')
    if type(data['levels']) is not dict or any(
            kind not in {str(i) for i in range(5)} or type(value) is not int
            or value not in {r['nLevel'] for r in levels if str(r['nCharmType']) == kind and r['nRewardId']}
            for kind, value in data['levels'].items()):
        raise ValueError('魅力等级领奖记录错误')
    pins = data['pins']
    if type(pins) is not dict or len(pins) > 5:
        raise ValueError('魅力置顶分类错误')
    owned = completed(state)
    definitions = achievements()['definitions']
    for kind, ids in pins.items():
        if (kind not in {str(i) for i in range(5)} or type(ids) is not list or len(ids) > 10
                or any(type(aid) is not int or aid not in owned
                    or ACHIEVEMENT_TYPES.get(definitions[str(aid)]['eAchvType']) != int(kind)
                    or not any(k == 10 for k, a, b in definitions[str(aid)]['rewards']) for aid in ids)
                or len(ids) != len(set(ids))):
            raise ValueError('魅力置顶成就错误')
