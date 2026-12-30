"""雷藏P3持久草稿；六式与伤害参数由原Seals提供。"""
import copy
import hashlib
import json
import random


INTERVAL_MS = {11617: 40000, 11618: 30000}
BOUNDS = {11617: (0, 40), 11618: (30, 65)}
RELEASE_GAP_MS = 55000
WARNING_MS = 5000


def in_phase(mid, hp):
    low, high = BOUNDS[mid]
    return hp[1] * low < hp[0] * 100 <= hp[1] * high


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def initial(mid, now):
    at = round(now * 1000)
    return dict(map_id=mid, start_ms=at, cycle=0, round=0, layers=[],
                next_stack_ms=at + INTERVAL_MS[mid], next_release_ms=at + RELEASE_GAP_MS,
                last_release_ms=0, warning=None, release=None, index=0)


def advance(saved, now, token, forms):
    """一次返回一份叠层或预警草稿。已开始释放由原受方回执推进。"""
    if saved['warning'] is not None or saved['release'] is not None:
        return None
    at = round(now * 1000)
    warning_at = saved['next_release_ms'] - WARNING_MS
    stack_at = saved['next_stack_ms']
    state = copy.deepcopy(saved)
    if len(state['layers']) < 3 and stack_at <= min(at, warning_at):
        used = {forms[name][0] for name in state['layers']}
        available = tuple(name for name, row in forms.items() if row[0] not in used)
        rng = random.Random(f'{token}:{state["cycle"]}:{len(used)}')
        state['layers'].append(rng.choice(available))
        state['next_stack_ms'] += INTERVAL_MS[state['map_id']]
        return state, 'stack'
    if not state['layers'] or at < warning_at:
        return None
    state['round'] += 1
    state['warning'] = dict(round=state['round'], at_ms=at,
                            impact_ms=max(state['next_release_ms'], at + WARNING_MS),
                            forms=list(state['layers']))
    return state, 'warning'


def seal(saved, now, targets, damage_for, center):
    """同一实际释放时刻与受方位置封存全部逐式事件。"""
    at = round(now * 1000)
    warning = saved['warning']
    if warning is None or saved['release'] is not None or at < warning['impact_ms']:
        raise ValueError('叠印尚未到本轮实际释放时刻')
    state = copy.deepcopy(saved)
    hits = []
    for index, form in enumerate(warning['forms']):
        serial = (state['round'] - 1) * 3 + index + 1
        for target in targets:
            row = copy.deepcopy(target)
            row.update(serial=serial, form=form,
                       damage=damage_for(form, row['position'], center,
                                         row['maximum'], row['selection']))
            hits.append(row)
    release = dict(round=state['round'], at_ms=at, forms=list(warning['forms']), hits=hits)
    release['seal'] = fingerprint(release)
    state.update(release=release, index=0, last_release_ms=at,
                 next_release_ms=at + RELEASE_GAP_MS)
    return state


def consume(saved):
    state = copy.deepcopy(saved)
    if state['release'] is None or state['index'] >= len(state['release']['hits']):
        raise ValueError('叠印当前逐式事件已经完成')
    state['index'] += 1
    return state


def complete(saved):
    release = saved['release']
    if release is None or saved['index'] != len(release['hits']):
        raise ValueError('叠印仍有原受方事件未完成')
    state = copy.deepcopy(saved)
    if len(release['forms']) == 3:
        state['layers'] = []
        state['cycle'] += 1
        state['next_stack_ms'] = release['at_ms'] + INTERVAL_MS[state['map_id']]
    state.update(warning=None, release=None, index=0)
    return state


def validate_saved(state, forms):
    required = {'map_id', 'start_ms', 'cycle', 'round', 'layers', 'next_stack_ms',
                'next_release_ms', 'last_release_ms', 'warning', 'release', 'index'}
    if type(state) is not dict or set(state) != required or state['map_id'] not in INTERVAL_MS:
        raise ValueError('叠印存档字段不符')
    for key in ('start_ms', 'cycle', 'round', 'next_stack_ms', 'next_release_ms', 'last_release_ms', 'index'):
        if type(state[key]) is not int or not 0 <= state[key] < 2**64:
            raise ValueError('叠印时间或序号不符')
    layers = state['layers']
    if (type(layers) is not list or len(layers) > 3 or any(name not in forms for name in layers)
            or len({forms[name][0] for name in layers}) != len(layers)):
        raise ValueError('叠印必须来自原三系六式且每系最多一式')
    warning = state['warning']
    if warning is not None:
        if (type(warning) is not dict or set(warning) != {'round', 'at_ms', 'impact_ms', 'forms'}
                or warning['round'] != state['round'] or warning['forms'] != layers
                or not layers or type(warning['at_ms']) is not int
                or type(warning['impact_ms']) is not int
                or warning['impact_ms'] < warning['at_ms'] + WARNING_MS):
            raise ValueError('叠印预警字段或期限不符')
    release = state['release']
    if release is None:
        if state['index'] != 0:
            raise ValueError('叠印无释放却携带游标')
        return
    if (warning is None or type(release) is not dict
            or set(release) != {'round', 'at_ms', 'forms', 'hits', 'seal'}
            or release['round'] != state['round'] or release['forms'] != warning['forms']
            or type(release['at_ms']) is not int or release['at_ms'] < warning['impact_ms']
            or release['at_ms'] != state['last_release_ms']
            or state['next_release_ms'] != release['at_ms'] + RELEASE_GAP_MS
            or type(release['hits']) is not list or not 0 <= state['index'] <= len(release['hits'])
            or fingerprint({key: value for key, value in release.items() if key != 'seal'}) != release['seal']):
        raise ValueError('叠印原释放封存被改写')
    seen = set()
    for row in release['hits']:
        fields = {'lease', 'actor', 'scene', 'position', 'maximum', 'selection', 'serial', 'form', 'damage'}
        if (type(row) is not dict or set(row) != fields or row['form'] not in release['forms']
                or type(row['actor']) is not int or type(row['scene']) is not str
                or len(row['scene']) != 32 or any(ch not in '0123456789abcdef' for ch in row['scene'])
                or type(row['lease']) is not str or type(row['maximum']) is not int or row['maximum'] <= 0
                or type(row['damage']) is not int or row['damage'] < 0
                or type(row['position']) is not list or len(row['position']) != 4
                or row['selection'] is not None and row['selection'] not in {value[0] for value in forms.values()}
                or row['serial'] != (release['round'] - 1) * 3 + release['forms'].index(row['form']) + 1
                or (row['lease'], row['serial']) in seen):
            raise ValueError('叠印原逐式事件字段不符')
        seen.add((row['lease'], row['serial']))
