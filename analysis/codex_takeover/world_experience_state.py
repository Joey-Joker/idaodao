"""野怪真实死亡待结算记录；与原战斗Store同次保存。"""
import hashlib
import re

MAX_PENDING = 2048
MAX_HISTORY = 4096
TOKEN = re.compile(r'[0-9a-f]{32}\.[0-9a-f]{64}')
POLICY = 'offline-original-npc-base-experience-solo-v1'


def initial():
    return dict(scope='', seen={}, pending=[], history={})


def scope_key(actor, map_id, scene):
    return hashlib.sha256(f'{actor}:{map_id}:{scene}'.encode()).hexdigest()[:32]


def death_key(scope, target, generation):
    return scope + '.' + hashlib.sha256(f'{target}:{generation}'.encode()).hexdigest()


def settlement_key(jobs):
    return jobs[0]['token'][:32] + '.' + hashlib.sha256(':'.join(row['token'] for row in jobs).encode()).hexdigest()


def validate(progress):
    if type(progress) is not dict or set(progress) != set(initial()):
        raise ValueError('野怪阅历存档字段不符')
    scope = progress['scope']
    if type(scope) is not str or scope and re.fullmatch(r'[0-9a-f]{32}', scope) is None:
        raise ValueError('野怪阅历场景标识不符')
    seen = progress['seen']
    if type(seen) is not dict or len(seen) > 32768 or seen and not scope:
        raise ValueError('野怪代际记录不符')
    for point, generation in seen.items():
        if (type(point) is not str or re.fullmatch(r'[1-9][0-9]{0,9}', point) is None
                or type(generation) is not int or not 1 <= generation < 2**31):
            raise ValueError('野怪代际记录值不符')
    jobs = progress['pending']
    if type(jobs) is not list or len(jobs) > MAX_PENDING:
        raise ValueError('待结算野怪记录超过上限')
    if jobs and not scope:
        raise ValueError('待结算野怪缺少原场景标识')
    tokens = set()
    for row in jobs:
        if (type(row) is not dict or set(row) != {'token', 'target', 'generation', 'template', 'base'}
                or type(row['token']) is not str or TOKEN.fullmatch(row['token']) is None
                or any(type(row[k]) is not int for k in ('target', 'generation', 'template', 'base'))
                or not 0 < row['target'] < 2**64 or (row['target'] >> 48) & 15 != 2
                or not 1 <= row['generation'] < 2**31 or not 0 < row['template'] < 2**32
                or not 0 < row['base'] < 2**31
                or row['token'] != death_key(row['token'][:32], row['target'], row['generation'])
                or row['token'] in tokens):
            raise ValueError('待结算野怪身份或基础阅历不符')
        tokens.add(row['token'])
    history = progress['history']
    if type(history) is not dict or len(history) > MAX_HISTORY:
        raise ValueError('野怪阅历回执容量不符')
    for token, amount in history.items():
        if type(token) is not str or TOKEN.fullmatch(token) is None or type(amount) is not int or not 0 <= amount < 2**64:
            raise ValueError('野怪阅历回执不符')
    if jobs and settlement_key(jobs) in history:
        raise ValueError('已结算野怪不能仍在待结算列表')


def _deaths(owner, world):
    """从已验证的伤害草案中读取当前场景的新死亡。"""
    from native_world_mob_runtime import WorldMobRuntime
    if type(owner) is not WorldMobRuntime or world is None:
        return ()
    # 独立技能owner和身份专属目标没有绑定这项原野怪奖励服务。
    if getattr(owner.c, 'world_experience', None) is None:
        return ()
    if not owner.active():
        raise ValueError('野怪阅历来源场景已失效')
    expected = dict(owner=owner.mall.actor, map_id=owner.map_id, scene=owner.scene)
    if any(world[k] != value for k, value in expected.items()):
        raise ValueError('野怪死亡草案场景不一致')
    scope = scope_key(owner.mall.actor, owner.map_id, owner.scene)
    rows = []
    for target, after in world['mobs'].items():
        before = owner.state['mobs'][target]
        if not before['alive'] or after['alive'] or after['hp'][0] != 0:
            continue
        generation = after['generation']
        token = f'{owner.scene}:{target}:{generation}'
        if token not in world['deaths'] or token in owner.state['deaths']:
            raise ValueError('野怪死亡缺少本次真实伤害回执')
        point = owner.points[after['point_id']]
        entry = owner.entries[after['point_id']]
        if (entry['actor'] != target or entry['generation'] != generation
                or before['actor'] != target or before['generation'] != generation
                or before['template_id'] != after['template_id'] or point['template_id'] != after['template_id']):
            raise ValueError('野怪死亡代际或原模板已变化')
        if point.get('family_drunk'):
            continue
        definition = owner._definition(point)
        if point.get('story_group'):
            from story_opening import STORY_MOBS
            record = STORY_MOBS.get(owner.map_id,{}).get(point.get('source_point',point['point_id']))
            verified = record is not None and record[0] == point['template_id']
        else:
            verified = definition['native_verified']
        if not verified or not definition['spawn_allowed']:
            raise ValueError('野怪原定义未获准生成')
        base = int(definition['attributes']['nExperience'])
        if not 0 <= base < 2**31:
            raise ValueError('原怪物基础阅历超出范围')
        if not base and not point.get('story_group') and owner.family_scope is None:
            from story_opening import active_story_groups
            if not point.get('story_credit') or point['point_id'] not in active_story_groups(owner.store.state.story_opening, owner.map_id):
                continue
        rows.append((scope,str(after['point_id']),dict(token=death_key(scope,target,generation),
                     target=target,generation=generation,template=after['template_id'],base=base)))
    return rows


def capture(owner, proposed, world):
    if getattr(owner, 'manor_guard_side', None) is not None:
        from family_manor_guards import capture as capture_guards
        return capture_guards(owner, proposed, world)
    if getattr(owner, 'league_instance', None) is not None:
        from family_league_towers import capture as league_capture
        return league_capture(owner, proposed, world)
    if getattr(owner, 'xiaoye_scope', None) is not None:
        from family_xiaoye import capture_damage
        return capture_damage(owner, proposed, world)
    if getattr(owner, 'feitian_scope', None) is not None:
        from family_feitian import capture_damage
        return capture_damage(owner, proposed, world)
    if getattr(owner, 'haihe_scope', None) is not None:
        from family_haihe import capture_damage
        return capture_damage(owner, proposed, world)
    deaths = _deaths(owner, world)
    drunk = (owner.c.family_drunk.capture(owner, proposed, world)
             if getattr(owner, 'family_drunk', None) is not None else False)
    if deaths and owner.family_scope is not None:
        gathered = owner.c.family_brewing.capture_pirates(proposed, [point for _, point, _ in deaths])
        return gathered or drunk
    progress=proposed.world_experience
    changed=drunk
    for scope,point,job in deaths:
        if progress['scope'] != scope:
            progress['scope'],progress['seen']=scope,{}
        if job['generation'] <= progress['seen'].get(point,0):
            continue
        if job['base'] and len(progress['pending']) >= MAX_PENDING:
            raise ValueError('待结算野怪记录已满，请先完成阅历结算')
        if owner.map_id == 10001 and proposed.story_opening.get('quest') == 19:
            from story_opening import STORY_MOBS
            source_point = owner.points[point].get('source_point',int(point))
            if source_point in STORY_MOBS[10001] and STORY_MOBS[10001][source_point][0] == job['template']:
                elite, novice = divmod(proposed.story_opening['bits'],9)
                elite = min(2, elite + (job['template']==20101023))
                novice = min(8, novice + (job['template']==20101024))
                proposed.story_opening['bits'] = elite*9 + novice
        if owner.map_id==13950 and proposed.story_opening.get('quest')==16819:
            required={4:(23,10160019),5:(22,10160016)}.get(proposed.story_opening['bits'])
            if required==(int(point),job['template']):
                proposed.story_opening['bits']+=1
        if (owner.map_id == 10003 and proposed.story_opening.get('quest') == 28802
                and point == '26' and job['template'] == 20117001):
            proposed.story_opening['bits'] |= 2
        if owner.points[point].get('story_group') or owner.points[point].get('story_credit'):
            from story_gathering import WORLD_DROP_FIELDS,capture_drop
            from story_opening import SCHOOL_MAPS,credit_school_kill
            credit_school_kill(proposed.story_opening, owner.map_id, int(point), job['template'])
            stage = proposed.story_opening.get('quest')
            if stage in WORLD_DROP_FIELDS and SCHOOL_MAPS[stage]==owner.map_id:
                capture_drop(proposed,point,job['template'])
        if job['base']:
            progress['pending'].append(job)
        progress['seen'][point]=job['generation']
        from achievement_events import record
        record(proposed,25,(job['template'],))
        record(proposed,87,(job['template'],))
        changed=True
    return changed


def require_captured(owner, world):
    if getattr(owner, 'manor_guard_side', None) is not None:
        from family_manor_guards import require_damage as require_guard_damage
        return require_guard_damage(owner, world)
    if getattr(owner, 'league_instance', None) is not None:
        from family_league_towers import require_damage as require_league_damage
        return require_league_damage(owner, world)
    if getattr(owner, 'xiaoye_scope', None) is not None:
        from family_xiaoye import require_damage
        return require_damage(owner, world)
    if getattr(owner, 'feitian_scope', None) is not None:
        from family_feitian import require_damage
        return require_damage(owner, world)
    if getattr(owner, 'haihe_scope', None) is not None:
        from family_haihe import require_damage
        return require_damage(owner, world)
    deaths = _deaths(owner, world)
    if getattr(owner, 'family_drunk', None) is not None:
        owner.c.family_drunk.require_captured(owner, world)
    if deaths and owner.family_scope is not None:
        activity = owner.c.family_brewing
        progress = owner.store.state.social['brewing']
        ready = progress['ready_at']
        if (progress['rotation']['ready_round'] != owner.family_wave
                or any(ready.get(point, 0) <= owner.entries[point]['credit_floor'] for _, point, _ in deaths)):
            if activity.pirate_credit_open(int(owner.store.wall_clock() * 1000)):
                raise ValueError('海盗击败记录尚未保存')
        return
    progress=owner.store.state.world_experience
    for scope,point,job in deaths:
        if progress['scope']!=scope or progress['seen'].get(point,0)<job['generation']:
            raise ValueError('野怪死亡尚未保存阅历回执，不能发布死亡状态')
