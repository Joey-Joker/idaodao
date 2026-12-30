"""获批离线功力规则：真实历史峰值及每周固定的本地前十均值。"""
import copy
import json
from pathlib import Path

SCHEMA = 'tianya-offline-power-history'
METRICS = ('gongli', 'zhanli')


def week_start(now):
    day = (int(now) + 28800) // 86400
    return (day - (day + 3) % 7) * 86400 - 28800


def validate(data):
    fields = {'schema', 'version', 'actors', 'week', 'averages'}
    if (type(data) is not dict or data.keys() not in (fields, fields | {'charm'})
            or data['schema'] != SCHEMA or data['version'] != 1
            or type(data['actors']) is not dict
            or type(data['week']) is not int or data['week'] < 0
            or set(data['averages']) != set(METRICS)):
        raise ValueError('Invalid local power history')
    for actor, record in data['actors'].items():
        if (not actor.isdecimal() or not 0 < int(actor) < 2**64
                or type(record) is not dict or set(record) != {'since', *METRICS}
                or type(record['since']) is not int or record['since'] <= 0):
            raise ValueError('Invalid local power history actor')
        if any(type(record[k]) is not int or not 0 <= record[k] < 2**31 for k in METRICS):
            raise ValueError('Invalid local power history score')
    if any(type(data['averages'][k]) is not int or not 0 <= data['averages'][k] < 2**31 for k in METRICS):
        raise ValueError('Invalid weekly local power average')
    if 'charm' in data:
        snapshot = data['charm']
        if (type(snapshot) is not dict or snapshot.keys() != {'week', 'average'}
                or type(snapshot['week']) is not int or snapshot['week'] < 0
                or type(snapshot['average']) is not int or not 0 <= snapshot['average'] < 2**31):
            raise ValueError('Invalid weekly local charm average')


def _read(path):
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return dict(schema=SCHEMA, version=1, actors={}, week=0,
                    averages=dict.fromkeys(METRICS, 0))
    if len(raw) > 65536:
        raise ValueError('Oversized local power history')
    data = json.loads(raw)
    validate(data)
    return data


def observe(history, ratings, now):
    if not history:
        history.update(since=int(now), **{k: ratings[k] for k in METRICS})
        return True
    changed = False
    for key in METRICS:
        if ratings[key] > history[key]:
            history[key] = ratings[key]
            changed = True
    return changed


def _save(path, data):
    from native_role_store import _write_roles
    validate(data)
    _write_roles(path, json.dumps(data, ensure_ascii=False, sort_keys=True,
                                allow_nan=False).encode('utf-8'))


def observe_store(store, ratings):
    from native_purchase_store import purchase_save_guard
    path = store.path.parent / 'offline_power_history.json'
    with purchase_save_guard:
        data = _read(path)
        changed = observe(data['actors'].setdefault(str(store.actor), {}), ratings, store.wall_clock())
        if changed:
            _save(path, data)
        return changed


def _top_mean(values):
    top = sorted(values, reverse=True)[:10]
    return sum(top) // len(top)


def weekly_inputs(path, scores, actor, now, *, charms=None):
    """scores仅接收真实本地名册中已保存角色的当前权威评分。"""
    from native_purchase_store import purchase_save_guard
    path = Path(path)
    with purchase_save_guard:
        data = _read(path)
        before = copy.deepcopy(data)
        for rid, ratings in scores.items():
            observe(data['actors'].setdefault(str(rid), {}), ratings, now)
        week = week_start(now)
        if data['week'] < week:
            for key in METRICS:
                data['averages'][key] = _top_mean(data['actors'][str(rid)][key] for rid in scores)
            data['week'] = week
        if charms is not None and ('charm' not in data or data['charm']['week'] < week):
            data['charm'] = dict(week=week, average=_top_mean(charms.values()))
        if data != before:
            _save(path, data)
        history = data['actors'][str(actor)]
        result = dict(average=data['averages']['gongli'], averages=dict(data['averages']),
                      ratings=dict(scores[actor]), highest_gongli=history['gongli'],
                      highest_zhanli=history['zhanli'], week=data['week'])
        if charms is not None:
            result.update(charm=charms[actor], average_charm=data['charm']['average'])
        return result


def local_inputs(session, items_type, profile_for, *, with_charm=False):
    from family_manor_imprints import active_selection
    from native_gongli_ranking import _role_data
    from native_growth_profile import compose_profile
    from native_role_store import load_roles
    from wardrobe_achievements import role_charm
    store = session.active[2].store
    roles = load_roles(store.path.parent / 'offline_roles.json')
    if roles is None:
        roles = [session.role]
    if not roles or session.role['actor_id'] not in {r['actor_id'] for r in roles}:
        raise ValueError('Local power mean requires the authoritative local role roster')
    now = store.wall_clock()
    scores = {}
    charms = {} if with_charm else None
    for role in roles:
        base, saved = _role_data(session, role, items_type, profile_for)
        ratings = (session.profile['_ratings'] if role['actor_id'] == session.role['actor_id'] else
                   compose_profile(base, saved, fashion_now=now,
                                   manor_imprints=active_selection(saved, now))['_ratings'])
        scores[role['actor_id']] = {k: ratings[k] for k in METRICS}
        if charms is not None:
            charms[role['actor_id']] = role_charm(saved)
    return weekly_inputs(store.path.parent / 'offline_power_history.json', scores,
                         session.role['actor_id'], now, charms=charms)
