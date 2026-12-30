"""角色级东陵羽林宫进度、体力与锻造积分。"""
SAVE_VERSION = 253
REWARD_SAVE_VERSION = 254
FORGE_SAVE_VERSION = 255
LOCAL_SAVE_VERSION = 256
CAMPAIGN_SAVE_VERSION = 257
INITIAL_STAMINA = 100
MAX_STAMINA = 800
RECOVER_INTERVAL = 864


def initial(now=0):
    return dict(stamina=INITIAL_STAMINA, stamina_at=now, cleared_nodes=[],
                forge_total_score=0)


def progress(travel):
    return travel.get('yulingong', initial())


def ensure(travel):
    return travel.setdefault('yulingong', initial())


def local_initial():
    from yulingong_smelter import initial as forge_initial
    return dict(nodes={}, camps={}, forge=forge_initial(), receipts={})


def local_progress(travel):
    value = progress(travel)
    return value['local'] if 'local' in value else local_initial()


def ensure_local(travel):
    value = ensure(travel)
    if 'local' not in value:
        value['local'] = local_initial()
    return value['local']


def ensure_campaign(travel):
    from yulingong_season import initial as season_initial
    from yulingong_cycles import initial as cycles_initial

    local = ensure_local(travel)
    if 'season' not in local:
        local['season'] = season_initial()
    if 'cycles' not in local:
        local['cycles'] = cycles_initial()
    return local


def validate_local(value, *, source_version=CAMPAIGN_SAVE_VERSION):
    import re
    import struct
    from yulingong_affixes import validate_nodes
    from yulingong_imprints import validate_camps
    from yulingong_smelter import validate_forge

    campaign_fields = {'season', 'cycles', 'final', 'growth', 'history', 'gear', 'plans', 'hunyuan'}
    if (type(value) is not dict
            or value.keys() - campaign_fields != {'nodes', 'camps', 'forge', 'receipts'}):
        raise ValueError('东陵羽林宫本地规则字段错误')
    if value.keys() & campaign_fields and source_version < CAMPAIGN_SAVE_VERSION:
        raise ValueError('旧版本不能预带羽林宫257扩展字段')
    validate_nodes(value['nodes'])
    validate_camps(value['camps'])
    validate_forge(value['forge'])
    if 'season' in value:
        from yulingong_season import validate_season
        validate_season(value['season'])
    if 'cycles' in value:
        from yulingong_cycles import validate_cycles
        validate_cycles(value['cycles'])
    if 'final' in value:
        from yulingong_final import validate_final
        validate_final(value['final'])
    if 'growth' in value:
        from yulingong_growth import validate_growth
        validate_growth(value['growth'])
    if 'history' in value:
        from yulingong_history import validate_history
        validate_history(value['history'])
    if 'gear' in value:
        from yulingong_gear import validate_gear
        validate_gear(value['gear'])
    if 'plans' in value:
        from yulingong_plans import validate_plans
        validate_plans(value['plans'])
    if 'hunyuan' in value:
        from yulingong_hunyuan import validate_hunyuan
        validate_hunyuan(value['hunyuan'])
    receipts = value['receipts']
    if type(receipts) is not dict or len(receipts) > 256:
        raise ValueError('东陵羽林宫本地交易回执错误')
    for token, packets in receipts.items():
        if (type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None
                or type(packets) is not list or not 1 <= len(packets) <= 2):
            raise ValueError('东陵羽林宫本地交易回执错误')
        for encoded in packets:
            if (type(encoded) is not str or not 24 <= len(encoded) <= 32768
                    or len(encoded) % 2 or re.fullmatch('[0-9a-f]+', encoded) is None):
                raise ValueError('东陵羽林宫本地交易包错误')
            raw = bytes.fromhex(encoded)
            size, mid, duplicate = struct.unpack_from('>III', raw)
            if (size != len(raw) or mid != duplicate
                    or mid not in (0x4398, 0x43B2, 0x43B4, 0x43B6, 0x43E5, 0x43E7, 0x1343)):
                raise ValueError('东陵羽林宫本地交易包错误')


def refreshed(value, now):
    current = dict(value, cleared_nodes=list(value['cleared_nodes']))
    if value['stamina_at'] == 0:
        current['stamina_at'] = now
    else:
        periods = max(0, (now - value['stamina_at']) // RECOVER_INTERVAL)
        current['stamina'] = min(MAX_STAMINA, value['stamina'] + periods)
        current['stamina_at'] += periods * RECOVER_INTERVAL
    return current


def validate(value, *, source_version=CAMPAIGN_SAVE_VERSION):
    fields = {'stamina', 'stamina_at', 'cleared_nodes'}
    if source_version >= FORGE_SAVE_VERSION:
        fields.add('forge_total_score')
    if type(value) is not dict or value.keys() not in (fields, fields | {'local'}):
        raise ValueError('东陵羽林宫存档字段错误')
    if 'local' in value:
        if source_version < LOCAL_SAVE_VERSION:
            raise ValueError('旧版本不能预带羽林宫本地规则')
        validate_local(value['local'], source_version=source_version)
    if (type(value['stamina']) is not int or not 0 <= value['stamina'] <= MAX_STAMINA
            or type(value['stamina_at']) is not int or not 0 <= value['stamina_at'] < 2**63):
        raise ValueError('东陵羽林宫体力存档错误')
    nodes = value['cleared_nodes']
    if type(nodes) is not list or any(type(node) is not int or node <= 0 for node in nodes):
        raise ValueError('东陵羽林宫通关节点存档错误')
    if nodes != sorted(set(nodes)):
        raise ValueError('东陵羽林宫通关节点存档错误')
    if source_version >= FORGE_SAVE_VERSION:
        score = value['forge_total_score']
        if type(score) is not int or not 0 <= score < 2**31:
            raise ValueError('东陵羽林宫锻造积分存档错误')
