"""Persistent player-owned partner progression and formation state."""

import native_partner_catalog


MAX_PARTNERS = 11
MAX_PARTNER_SKILLS = 44
MAX_LEVEL = 200
MAX_PROGRESS = 9
MAX_RECEIPTS = 4096
SAVE_VERSION = 253
PROMOTION_EVENTS = {
    1: (14065, 517175), 2: (14068, 517178), 4: (14066, 517176),
    5: (14067, 517177), 7: (14063, 517173), 8: (14064, 517174),
}


def initial():
    return dict(owned={}, battle_array=[0] * 7, infight=0,
                skills={}, equipment=[], dispatches={}, operations={}, promotion_quests={})


def new_partner():
    return dict(level=1, exp=0, adv_level=1, adv_progress=0, friendly=0,
                advanced=0, last_dispatch=0)


def migrate(state, version):
    if version >= SAVE_VERSION:
        # 神思、羽林宫先使用了253；晋升任务加入前也可能已有锻造保底计数。
        fields_before_promotion_quests = {
            'owned', 'battle_array', 'infight', 'skills',
            'equipment', 'dispatches', 'operations',
        }
        if (version == 253 and type(state) is dict
                and set(state) in (fields_before_promotion_quests,
                                   fields_before_promotion_quests | {'forge_guarantees'})):
            return validate(dict(state, promotion_quests={}))
        return validate(state)
    import copy
    if version >= 52:
        result = copy.deepcopy(state)
        result['promotion_quests'] = {}
        return validate(result)
    if type(state) is not dict or set(state) != {
            'owned', 'battle_array', 'infight_array', 'active_acupoints',
            'skills', 'equipment', 'dispatches', 'operations'}:
        raise ValueError('invalid legacy partner state structure')
    if type(state['owned']) is not dict:
        raise ValueError('invalid legacy owned partner map')
    if state['active_acupoints']:
        raise ValueError('legacy partner acupoint arrays have no verified scalar mapping')
    battle = state['battle_array']
    _id_list(battle, 'battle_array', limit=7, zero=True)
    infight = state['infight_array']
    _id_list(infight, 'infight_array', limit=8, zero=True)
    selected = [value for value in infight if value]
    if len(selected) > 1:
        raise ValueError('legacy partner infight has more than one selected partner')
    result = copy.deepcopy(state)
    result.pop('active_acupoints')
    result.pop('infight_array')
    result['battle_array'] = battle + [0] * (7 - len(battle))
    result['infight'] = selected[0] if selected else 0
    result['promotion_quests'] = {}
    for row in result['owned'].values():
        if type(row) is not dict or set(row) != {
                'level', 'exp', 'adv_level', 'adv_progress', 'favor_exp'}:
            raise ValueError('invalid legacy partner progression')
        if row.pop('favor_exp') != 0:
            raise ValueError('legacy partner favor_exp semantics require migration evidence')
        row.update(friendly=0, advanced=0, last_dispatch=0)
    return validate(result)


def _integer(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('invalid partner state field: ' + field)


def _partner_id(value, field):
    _integer(value, 1, MAX_PARTNERS, field)


def _id_list(value, field, *, limit=32, zero=False, max_id=MAX_PARTNERS):
    if type(value) is not list or len(value) > limit:
        raise ValueError('invalid partner state list: ' + field)
    seen = set()
    for item in value:
        _integer(item, 0 if zero else 1, max_id, field)
        if item and item in seen:
            raise ValueError('duplicate partner state entry: ' + field)
        if item:
            seen.add(item)


def validate(state):
    fields = set(initial())
    if type(state) is dict and 'forge_guarantees' in state:
        fields.add('forge_guarantees')
    if type(state) is not dict or set(state) != fields:
        raise ValueError('invalid partner state structure')
    if 'forge_guarantees' in state:
        counters = state['forge_guarantees']
        rules = native_partner_catalog.equipment_guarantees()
        if type(counters) is not dict or not counters or not counters.keys() <= {str(k) for k in rules}:
            raise ValueError('invalid partner forge guarantee groups')
        for key, counts in counters.items():
            if type(counts) is not list or len(counts) != 2:
                raise ValueError('invalid partner forge guarantee counters')
            for count, field in zip(counts, ('nBaoDiNumZi', 'nBaoDiNumJin')):
                _integer(count, 0, max(0, int(rules[int(key)][field]) - 1), 'forge guarantee count')
    owned = state['owned']
    if type(owned) is not dict or len(owned) > MAX_PARTNERS:
        raise ValueError('invalid owned partner map')
    for key, row in owned.items():
        if type(key) is not str or not key.isascii() or not key.isdecimal() or str(int(key)) != key:
            raise ValueError('invalid owned partner key')
        partner_id = int(key)
        _partner_id(partner_id, 'owned partner id')
        if type(row) is not dict or set(row) != set(new_partner()):
            raise ValueError('invalid owned partner progression')
        _integer(row['level'], 1, MAX_LEVEL, 'level')
        _integer(row['exp'], 0, 2**31 - 1, 'exp')
        _integer(row['adv_level'], 1, 6, 'adv_level')
        _integer(row['adv_progress'], 0, MAX_PROGRESS, 'adv_progress')
        _integer(row['advanced'], 0, 1, 'advanced')
        _integer(row['last_dispatch'], 0, 2**31 - 1, 'last_dispatch')
        table = native_partner_catalog.advanced_partners() if row['advanced'] else native_partner_catalog.partners()
        if partner_id not in table:
            raise ValueError('partner has no advanced resource row')
        resource = table[partner_id]
        favor_group = int(resource['favor_set_id'])
        favor_cap = max(int(stage['stage_down']) for (group, _), stage
                        in native_partner_catalog.favor_stages().items() if group == favor_group)
        _integer(row['friendly'], 0, favor_cap, 'friendly')
        cfg = int(resource['levelupcfg'])
        if (cfg, row['adv_level'], row['adv_progress']) not in native_partner_catalog.advancement_rows():
            raise ValueError('invalid partner advancement tuple')
    _id_list(state['battle_array'], 'battle_array', limit=7, zero=True)
    if len(state['battle_array']) != 7:
        raise ValueError('partner battle_array must contain seven slots')
    _integer(state['infight'], 0, MAX_PARTNERS, 'infight')
    for partner_id in [*state['battle_array'], state['infight']]:
        if partner_id and str(partner_id) not in owned:
            raise ValueError('formation references locked partner')
    for field in ('skills',):
        mapping = state[field]
        if type(mapping) is not dict or len(mapping) > MAX_PARTNERS:
            raise ValueError('invalid partner state map: ' + field)
        for key, values in mapping.items():
            if type(key) is not str or not key.isascii() or not key.isdecimal() or str(int(key)) != key:
                raise ValueError('invalid partner state key: ' + field)
            _partner_id(int(key), field + ' partner id')
            _id_list(values, field, limit=4, max_id=MAX_PARTNER_SKILLS)
            allowed = {int(value) for value in native_partner_catalog.partners()[int(key)]['skills'].split(';')}
            if any(value not in allowed for value in values):
                raise ValueError('invalid partner state skill: ' + field)
            if key not in owned:
                raise ValueError('skills reference locked partner')
    equipment = state['equipment']
    if type(equipment) is not list or len(equipment) > 100:
        raise ValueError('invalid partner equipment list')
    seen_equipment = set()
    equipment_by_id = {}
    for row in equipment:
        if type(row) is not dict or set(row) != {'id', 'template_id', 'partner_id', 'slot', 'quality'}:
            raise ValueError('invalid partner equipment row')
        _integer(row['id'], 1, 2**31 - 1, 'equipment id')
        _integer(row['template_id'], 1, 2**32 - 1, 'equipment template')
        if row['template_id'] not in native_partner_catalog.equipment():
            raise ValueError('unknown partner equipment template')
        _integer(row['partner_id'], 0, MAX_PARTNERS, 'equipment partner')
        _integer(row['slot'], 0, 3, 'equipment slot')
        _integer(row['quality'], 0, 255, 'equipment quality')
        if row['partner_id'] and str(row['partner_id']) not in owned:
            raise ValueError('equipment references locked partner')
        if row['id'] in seen_equipment:
            raise ValueError('duplicate partner equipment id')
        seen_equipment.add(row['id'])
        equipment_by_id[row['id']] = row['template_id']
    dispatches = state['dispatches']
    if type(dispatches) is not dict or len(dispatches) > 32:
        raise ValueError('invalid partner dispatch map')
    for key, row in dispatches.items():
        if type(key) is not str or not key.isascii() or not key.isdecimal() or str(int(key)) != key:
            raise ValueError('invalid partner dispatch key')
        _integer(int(key), 1, 2**31 - 1, 'dispatch id')
        if int(key) not in native_partner_catalog.dispatches():
            raise ValueError('unknown partner dispatch id')
        if type(row) is not dict or set(row) != {'partner_ids', 'started_at', 'ready_at', 'claimed'}:
            raise ValueError('invalid partner dispatch record')
        _id_list(row['partner_ids'], 'dispatch partner ids', limit=1)
        if not row['partner_ids']:
            raise ValueError('partner dispatch requires at least one partner')
        if str(row['partner_ids'][0]) not in owned:
            raise ValueError('dispatch references locked partner')
        _integer(row['started_at'], 0, 2**31 - 1, 'dispatch start time')
        _integer(row['ready_at'], row['started_at'], 2**31 - 1, 'dispatch ready time')
        _integer(row['claimed'], 0, 1, 'dispatch claimed')
    operations = state['operations']
    if type(operations) is not dict or len(operations) > MAX_RECEIPTS:
        raise ValueError('invalid partner operation receipts')
    seen_forge_outputs = set()
    for key, row in operations.items():
        if type(key) is not str or len(key) != 64 or any(c not in '0123456789abcdef' for c in key):
            raise ValueError('invalid partner operation key')
        if type(row) is not dict or set(row) != {'action', 'partner_id', 'result'}:
            raise ValueError('invalid partner operation receipt')
        if type(row['action']) is not str or not 1 <= len(row['action']) <= 32:
            raise ValueError('invalid partner operation action')
        _integer(row['partner_id'], 0, MAX_PARTNERS, 'receipt partner id')
        if type(row['result']) is not dict:
            raise ValueError('invalid partner operation result')
        result = row['result']
        if row['action'] == 'forge':
            ids = result.get('equipment_ids')
            if 'equipment_templates' not in result:
                field = f'forge receipt {key} equipment_ids'
                _id_list(ids, field, limit=100, max_id=2**31 - 1)
                if not ids:
                    raise ValueError('empty partner state list: ' + field)
                continue
            templates = result['equipment_templates']
            if (type(ids) is not list or type(templates) is not list
                    or not ids or len(ids) > 100 or len(ids) != len(templates)):
                raise ValueError('invalid partner operation forge result')
            for equipment_id, template_id in zip(ids, templates):
                _integer(equipment_id, 1, 2**31 - 1, 'forge equipment id')
                _integer(template_id, 1, 2**32 - 1, 'forge equipment template')
                if (template_id not in native_partner_catalog.equipment()
                        or equipment_id in seen_forge_outputs
                        or (equipment_id in equipment_by_id
                            and equipment_by_id[equipment_id] != template_id)):
                    raise ValueError('invalid partner operation forge result')
                seen_forge_outputs.add(equipment_id)
    promotion_quests = state['promotion_quests']
    promotable = {int(row['nPartnerId']) for row in native_partner_catalog.tables()['promote']}
    if type(promotion_quests) is not dict or len(promotion_quests) > len(promotable):
        raise ValueError('invalid partner promotion quest map')
    for key, row in promotion_quests.items():
        if type(key) is not str or not key.isascii() or not key.isdecimal() or str(int(key)) != key:
            raise ValueError('invalid partner promotion quest key')
        partner_id = int(key)
        if partner_id not in promotable or key not in owned:
            raise ValueError('promotion quests reference an unavailable partner')
        quest_fields = {'accepted_at', 'video_watched', 'reward_mask'}
        if type(row) is not dict or set(row) not in (quest_fields, quest_fields | {'completed_event_id'}):
            raise ValueError('invalid partner promotion quest record')
        _integer(row['accepted_at'], 0, 2**31 - 1, 'promotion quest accepted time')
        _integer(row['video_watched'], 0, 1, 'promotion video state')
        _integer(row['reward_mask'], 0, 7, 'promotion quest reward mask')
        if row['reward_mask'] not in (0, 1, 3, 7):
            raise ValueError('invalid partner promotion reward order')
        if row['video_watched'] and (row['reward_mask'] & 3) != 3:
            raise ValueError('promotion video precedes its quest reward')
        if 'completed_event_id' in row:
            event_id, _ = PROMOTION_EVENTS[partner_id]
            _integer(row['completed_event_id'], event_id, event_id, 'promotion completed event id')
            if not row['video_watched'] or (row['reward_mask'] & 3) != 3:
                raise ValueError('promotion event precedes its video quest')
    return state
