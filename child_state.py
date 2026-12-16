"""Persistent native child state shaped for child_protocol.full_data."""

import struct

import child_protocol


MAX_CHILDREN = 3
MAX_SKILL_PAGES = 10


def initial():
    return dict(
        unlocked=3,
        children=[],
        practice=0,
        wardrobe=bytes(1250).hex(),
        skills=dict(
            collect_value=0,
            entries=[],
            selected=0,
            request_ids=[],
            pages=[dict(name='', children=[dict(index=0, combine=[0, 0], passive=[0] * 5)
                                        for _ in range(3)], practice=0)
                   for _ in range(MAX_SKILL_PAGES)],
        ),
        cards=dict(entries=[], collect_value=0),
        last_abandon=0,
        exclusive_quests=[],
    )


def postcard_count(cards):
    return len({card['id'] for card in cards['entries']})


def _exact(value, fields, label):
    if type(value) is not dict or set(value) != set(fields):
        raise ValueError('invalid child state structure: ' + label)


def _list(value, label, *, count=None, limit=None):
    if type(value) is not list or (count is not None and len(value) != count) or (limit is not None and len(value) > limit):
        raise ValueError('invalid child state list: ' + label)


def _wire_types(value, label='root'):
    if type(value) is dict:
        for key, item in value.items():
            _wire_types(item, label + '.' + key)
    elif type(value) is list:
        for index, item in enumerate(value):
            _wire_types(item, label + '[' + str(index) + ']')
    elif type(value) not in (int, str):
        raise ValueError('invalid child state value: ' + label)


def _text(value, label):
    if type(value) is not str:
        raise ValueError('invalid child state text: ' + label)
    try:
        data = value.encode('utf-8')
    except UnicodeEncodeError as error:
        raise ValueError('invalid child state text: ' + label) from error
    if len(data) > 31 or b'\0' in data:
        raise ValueError('invalid child state text: ' + label)


def validate(state):
    fields = ('unlocked', 'children', 'practice', 'wardrobe', 'skills', 'cards',
              'last_abandon', 'exclusive_quests')
    if 'lesson_progress' in state:
        fields += ('lesson_progress',)
    if 'tour_progress' in state:
        fields += ('tour_progress',)
    if 'pending_chats' in state:
        fields += ('pending_chats',)
    if 'care_updated' in state:
        fields += ('care_updated',)
    _exact(state, fields, 'root')
    _wire_types(state)
    unlocked = state['unlocked']
    if type(unlocked) is not int or not 0 <= unlocked <= MAX_CHILDREN:
        raise ValueError('invalid child unlocked count')
    children = state['children']
    if type(children) is not list or len(children) > min(unlocked, MAX_CHILDREN):
        raise ValueError('invalid child list size')
    from native_child_catalog import index
    power_rows = index('powers')
    child_ids, child_indexes = set(), set()
    child_fields = ('rid', 'index', 'created', 'name', 'nickname', 'trend', 'trend_changed',
                    'powers', 'prime', 'fashion', 'model', 'growth', 'lesson', 'tour',
                    'combine_slots', 'passive_slots', 'limits', 'level', 'exp', 'flavor', 'quest')
    for row in children:
        _exact(row, child_fields, 'child')
        rid, index = row['rid'], row['index']
        if type(rid) is not int or not 1 <= rid <= 2**64 - 1 or rid in child_ids:
            raise ValueError('invalid or duplicate child rid')
        if type(index) is not int or not 0 <= index <= unlocked or index in child_indexes:
            raise ValueError('invalid or duplicate child index')
        child_ids.add(rid)
        child_indexes.add(index)
        _text(row['name'], 'child name')
        _text(row['nickname'], 'child nickname')
        _list(row['powers'], 'child powers', count=11)
        for slot, power in enumerate(row['powers']):
            _list(power, 'child power pair', count=2)
            power_row = power_rows[slot + 1]
            lower, upper = int(power_row['iLowerBound']), int(power_row['iUpperBound'])
            if (any(type(value) is not int for value in power)
                    or power[1] != upper or not lower <= power[0] <= upper):
                raise ValueError('invalid child power value')
        _list(row['prime'], 'child prime', count=8)
        _exact(row['fashion'], ('changed', 'selected', 'sets'), 'child fashion')
        _list(row['fashion']['sets'], 'child fashion sets', count=30)
        for fashion_set in row['fashion']['sets']:
            _list(fashion_set, 'child fashion set', count=35)
        _list(row['growth'], 'child growth', count=4)
        _exact(row['lesson'], ('start', 'cy', 'wy', 'cy_master', 'wy_master'), 'child lesson')
        for field in ('cy', 'wy'):
            _list(row['lesson'][field], 'child lesson ' + field, limit=3)
        for lesson_row in (*row['lesson']['cy'], *row['lesson']['wy']):
            _exact(lesson_row, ('id', 'prime_get', 'power_get'), 'child lesson result')
            _list(lesson_row['prime_get'], 'child lesson prime', limit=8)
            _list(lesson_row['power_get'], 'child lesson power', limit=11)
        _list(row['tour'], 'child tour', count=2)
        _list(row['combine_slots'], 'child combine slots', count=2)
        _list(row['passive_slots'], 'child passive slots', count=5)
        _list(row['limits'], 'child limits', limit=20)
        for limit in row['limits']:
            _list(limit, 'child limit row', count=3)
        _list(row['flavor'], 'child flavor', count=4)
        _exact(row['quest'], ('updated', 'entries', 'exclusive_count'), 'child quest')
        _list(row['quest']['entries'], 'child quest entries', limit=3)
        for entry in row['quest']['entries']:
            _list(entry, 'child quest entry', count=4)

    if 'care_updated' in state:
        from child_care import daily_boundary
        from native_child_catalog import common
        cursor = state['care_updated']
        if type(cursor) is not dict or not cursor or not cursor.keys() <= set(map(str, child_ids)):
            raise ValueError('invalid child care owners')
        for value in cursor.values():
            if type(value) is not int or not 0 <= value <= 2**31 - 1 or daily_boundary(value) != value:
                raise ValueError('invalid child care settlement time')
        for row in children:
            if str(row['rid']) not in cursor:
                continue
            flavor, used, maximum, updated = row['flavor']
            if (not 1 <= flavor <= 6 or maximum != int(common()['iWeeklyFavorTime'])
                    or not 0 <= used <= maximum or not 0 < updated <= 2**31 - 1):
                raise ValueError('invalid child weekly food state')
    if 'lesson_progress' in state:
        progress = state['lesson_progress']
        if type(progress) is not dict or not progress or not progress.keys() <= set(map(str, child_ids)):
            raise ValueError('invalid child lesson progress owners')
        for row in children:
            rid = str(row['rid'])
            if rid not in progress:
                continue
            lesson = row['lesson']
            if type(progress[rid]) is not int or not 0 <= progress[rid] < 6 or lesson['start'] <= 0:
                raise ValueError('invalid current child lesson progress')
            for key in ('cy', 'wy'):
                _list(lesson[key], 'booked child lessons', count=3)
                for result in lesson[key]:
                    _list(result['prime_get'], 'booked child prime result', count=8)
                    _list(result['power_get'], 'booked child power result', count=11)

    if 'tour_progress' in state:
        from child_adventures import trees
        journeys = state['tour_progress']
        if type(journeys) is not dict or not journeys or not journeys.keys() <= set(map(str, child_ids)):
            raise ValueError('invalid child tour owners')
        for rid, journey in journeys.items():
            keys = ('group', 'tree', 'node', 'active', 'completed', 'records')
            _exact(journey, (*keys, 'route') if 'route' in journey else keys, 'tour')
            if journey['active'] not in (0, 1) or not 0 <= journey['group'] <= 6:
                raise ValueError('invalid child tour flags')
            tree = trees().get(str(journey['tree']))
            if journey['tree']:
                if tree is None or journey['node'] not in {int(n['m_iID']) for n in tree['nodes']}:
                    raise ValueError('invalid child tour node')
            elif journey['node'] or journey['active']:
                raise ValueError('invalid child tour without tree')
            _list(journey['completed'], 'completed trees', limit=len(trees()))
            _list(journey['records'], 'recorded nodes', limit=4096)
            for entry in journey['records']:
                _list(entry, 'recorded node', count=2)
            if 'route' in journey:
                _list(journey['route'], 'tour route', limit=50)
                if journey['route'] and (tree is None or any(
                        n not in {int(r['m_iID']) for r in tree['nodes']} for n in journey['route'])):
                    raise ValueError('invalid child tour route')
    if 'pending_chats' in state:
        from native_child_catalog import index
        pending = state['pending_chats']
        if type(pending) is not dict or not pending or not pending.keys() <= set(map(str, child_ids)):
            raise ValueError('invalid child chat owners')
        if any(type(value) is not int or value not in index('chats') for value in pending.values()):
            raise ValueError('invalid child chat id')
    skills_fields = ('collect_value', 'entries', 'selected', 'pages')
    if 'request_ids' in state['skills']:
        skills_fields += ('request_ids',)
    _exact(state['skills'], skills_fields, 'skills')
    skills = state['skills']
    _list(skills['entries'], 'child skill entries', limit=100)
    if 'request_ids' in skills:
        _list(skills['request_ids'], 'child skill request ids', limit=4096)
        if (any(type(value) is not str or len(value) != 64
                or any(char not in '0123456789abcdef' for char in value)
                for value in skills['request_ids'])
                or len(skills['request_ids']) != len(set(skills['request_ids']))):
            raise ValueError('invalid child skill request ids')
    if type(skills['selected']) is not int or not 0 <= skills['selected'] < MAX_SKILL_PAGES:
        raise ValueError('invalid selected child skill page')
    for entry in skills['entries']:
        _list(entry, 'child skill entry', count=3)
    _list(skills['pages'], 'child skill pages', count=MAX_SKILL_PAGES)
    for page in skills['pages']:
        _exact(page, ('name', 'children', 'practice'), 'child skill page')
        _text(page['name'], 'skill page name')
        _list(page['children'], 'child skill slots', count=3)
        for entry in page['children']:
            _exact(entry, ('index', 'combine', 'passive'), 'child skill slot')
            _list(entry['combine'], 'child skill combine', count=2)
            _list(entry['passive'], 'child skill passive', count=5)

    _exact(state['cards'], ('entries', 'collect_value'), 'cards')
    _list(state['cards']['entries'], 'child cards', limit=100)
    for entry in state['cards']['entries']:
        _exact(entry, ('id', 'sources'), 'child card')
        if type(entry['id']) is not int or entry['id'] <= 0:
            raise ValueError('invalid child card id')
        _list(entry['sources'], 'child card sources', limit=3)
        for source in entry['sources']:
            _list(source, 'child card source', count=2)
    _list(state['exclusive_quests'], 'exclusive child quests', limit=10)
    for entry in state['exclusive_quests']:
        _list(entry, 'exclusive child quest', count=2)

    try:
        child_protocol.full_data(state)
    except (AttributeError, KeyError, OverflowError, struct.error, TypeError, UnicodeError, ValueError) as error:
        raise ValueError('invalid child state wire data: ' + str(error)) from error
    return state


def migrate(state, version):
    if version < 53:
        return initial()
    if type(state) is not dict:
        raise ValueError('invalid child state structure: root')
    import copy
    result = copy.deepcopy(state)
    if type(result.get('skills')) is not dict:
        raise ValueError('invalid child state structure: skills')
    result['skills'].setdefault('request_ids', [])
    return validate(result)
