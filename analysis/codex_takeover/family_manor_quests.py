"""地盘建筑委任的配置、任务状态和原生消息。"""
from functools import cache
import json
from pathlib import Path
import struct

from actor_activity_state import DAY, day_start
from skill_protocol import response


DISCARD_REQ, DISCARD_RSP = 0x5034, 0x5035
INFO_REQ, INFO_RSP = 0x5036, 0x5037
ACCEPT_REQ, ACCEPT_RSP = 0x5038, 0x5032
SUBMIT_REQ, SUBMIT_RSP, BUILD_REWARD = 0x5039, 0x5033, 0x503a
ACTIONS = {ACCEPT_REQ, DISCARD_REQ, SUBMIT_REQ}
UNLOCK_AT = 1438480800  # LevelSealTable 阶段5，2015-08-02 10:00 北京时间


@cache
def rules():
    path = Path(__file__).resolve().parent / 'static/social/family_manor_quests.json'
    return json.loads(path.read_bytes())


def initial():
    return dict(day=0, completed=0, extra=0, build=0, cooldown=0, active=None)


def state(saved, now, family_id, membership):
    today = day_start(now)
    result = dict(saved)
    if today > saved['day']:
        result.update(day=today, completed=0, extra=0, build=0)
    active = result['active']
    if active is not None and (active['family'] != family_id or active['membership'] != membership
                               or now >= active['expires']):
        result['active'] = None
    return result


def cooldown(progress, now):
    common = rules()['common']
    expires = progress['cooldown']
    return (expires if expires > now else 0, expires - now + common['step'] > common['max_cd'])


def multiplier(progress):
    common = rules()['common']
    return common['boost'] if progress['completed'] < common['boost_count'] else 1


def rewards_for(active, building, progress, has_union):
    common = rules()['common']
    row = rules()['quests'][str(active['quest'])]
    base = row['contribution'] * multiplier(progress)
    exp = cost = extra = 0
    if (progress['build'] < common['build_daily'] and building['build_points'] >= row['build_points']):
        exp, cost = row['build_exp'], row['build_points']
    has_extra = progress['extra'] < common['extra_daily']
    if has_extra:
        extra = row['extra_contribution']
    fund = (common['extra_money'], common['extra_jade']) if has_union and has_extra else (0, 0)
    rewards = [('ii', (6, base))]
    if cost:
        rewards.extend((('iii', (4, active['slot'], exp)), ('ii', (5, cost))))
    if extra:
        rewards.append(('ii', (10, extra)))
    if fund[0]:
        rewards.append(('iqi', (8, *fund)))
    return base+extra, exp, cost, extra, fund, rewards


def assign(progress, *, actor, level, family, membership, site, slot, building_level, now, primary=False):
    config = rules()
    available = [(int(qid), row) for qid, row in config['quests'].items()
                 if row['primary'] == primary and row['min_level'] <= level <= row['max_level']
                 and row['building_level'] == (0 if primary else min(4, building_level))]
    if not available:
        raise ValueError('当前等级没有可接取的地盘委任。')
    index = actor + day_start(now)//DAY + slot + progress['completed']
    quest, row = available[index % len(available)]
    active = dict(quest=quest, family=family, membership=membership, site=site, slot=slot,
                  expires=now+config['common']['max_cd'])
    if primary:
        if 'linked_quest' in row:
            related = row['linked_quest']
        else:
            candidates = [int(qid) for qid, linked in config['linked'].items() if linked['group'] == row['linked_group']]
            related = candidates[(index//len(available)) % len(candidates)]
        return dict(active, related=related, point=0)
    items = config['recycle'][str(row['recycle'])]
    return dict(active, item=items[(index//len(available)) % len(items)])


def live_field(social, now):
    from native_social import _membership_key

    active = social['manor_quest']['active']
    family = social['family_id']
    if (active is not None and 'related' in active and active['family'] == family and now < active['expires']
            and active['membership'] == _membership_key(social, family, social['joined_at'])):
        return active
    return None


def field_snapshot(social, level, now):
    from quest_protocol import AcceptedQuest

    active = live_field(social, now)
    if active is None:
        return ()
    quest = active['related']
    group = rules()['linked'][str(quest)]['group']
    accepted_at = active['expires'] - rules()['common']['max_cd']
    return (AcceptedQuest(quest, group, accepted_at, accepted_at, 0, 1,
                          (int(bool(active['point'])), 0, 0, 0, 0, 0, 0, 0), level, 0, 0),)


def _accepted(active, rewards):
    if active is None:
        return bytes(20)
    entry = struct.pack('>3i', active['quest'], 2, active['slot'])
    if 'item' in active:
        row = rules()['quests'][str(active['quest'])]
        goals = struct.pack('>4i', 1, 1, active['item'], row['quantity'])
    else:
        goals = bytes(4)
    return (entry + goals + struct.pack('>i', len(rewards))
            + b''.join(struct.pack(f'>{fmt}', *values) for fmt, values in rewards) + bytes(4))


def info(progress, now, rewards=()):
    expires, full = cooldown(progress, now)
    active = progress['active']
    return response(INFO_RSP, struct.pack('>2i', expires, multiplier(progress))
                    + _accepted(active, rewards) + struct.pack('>iB', active.get('related', 0) if active else 0, full))


def result(mid, slot=0, quest=0, *, active=None, rewards=(), error=0, expires=0, full=False, multiple=1):
    if mid == ACCEPT_REQ:
        return response(ACCEPT_RSP, struct.pack('>2i', slot, error) + _accepted(active, rewards)
                        + struct.pack('>i', active.get('related', 0) if active else 0))
    if mid == DISCARD_REQ:
        return response(DISCARD_RSP, struct.pack('>2i', slot, error))
    return response(SUBMIT_RSP, struct.pack('>4iBi', slot, quest, error, expires, full, multiple))


def build_reward(quest, slot, exp, cost):
    return response(BUILD_REWARD, struct.pack('>4i', quest, slot, exp, cost))


def validate(progress):
    from social_state import _integer

    if type(progress) is not dict or progress.keys() != initial().keys():
        raise ValueError('无效领地委任存档')
    common = rules()['common']
    _integer(progress['day'], 0, 2**31-1, 'manor_quest.day')
    _integer(progress['cooldown'], 0, 2**31-1, 'manor_quest.cooldown')
    _integer(progress['completed'], 0, 2**31-1, 'manor_quest.completed')
    for key, limit in (('extra', common['extra_daily']), ('build', common['build_daily'])):
        _integer(progress[key], 0, min(limit, progress['completed']), f'manor_quest.{key}')
    if progress['day'] and day_start(progress['day']) != progress['day']:
        raise ValueError('无效领地委任账期')
    active = progress['active']
    if active is None:
        return
    fields = {'quest', 'family', 'membership', 'site', 'slot', 'expires'}
    if type(active) is not dict or active.keys() not in (fields | {'item'}, fields | {'related', 'point'}):
        raise ValueError('无效已接领地委任')
    for name in ('quest', 'site', 'slot', 'expires'):
        _integer(active[name], 1, 2**31-1, f'manor_quest.active.{name}')
    _integer(active['family'], 1, 2**64-1, 'manor_quest.active.family')
    membership = active['membership']
    if type(membership) is not list or len(membership) != 2:
        raise ValueError('无效领地委任帮派身份')
    _integer(membership[0], 1, 2**31-1, 'manor_quest.joined')
    _integer(membership[1], 0, 4096, 'manor_quest.departures')
    config = rules()
    row = config['quests'].get(str(active['quest']))
    if row is None:
        raise ValueError('无效领地委任编号')
    if 'item' in active:
        _integer(active['item'], 1, 2**31-1, 'manor_quest.active.item')
        if 'recycle' not in row or active['item'] not in config['recycle'][str(row['recycle'])]:
            raise ValueError('无效领地委任材料')
    else:
        from family_commission import field_resources

        _integer(active['related'], 1, 2**31-1, 'manor_quest.active.related')
        _integer(active['point'], 0, 2**31-1, 'manor_quest.active.point')
        linked = config['linked'].get(str(active['related']))
        if (linked is None or not row['primary'] or active['related'] != row.get('linked_quest')
                and linked['group'] != row.get('linked_group')):
            raise ValueError('无效地盘委任关联任务')
        if active['point'] and (len(linked['targets']) != 2 or not any(p['instance_id'] == active['point']
                for p in field_resources()['entities'][str(linked['targets'][0])]['points'])):
            raise ValueError('无效地盘委任采集点')
