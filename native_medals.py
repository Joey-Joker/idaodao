"""Original unlock items and level claims for the installed ordinary medal seasons."""

from copy import deepcopy
from functools import cache
import json
from pathlib import Path
import re

import medal_calendar
from medal_calendar import YUNHAI_BOOK, YUNHAI_SEASON
import medal_protocol as wire


ROOT = Path(__file__).resolve().parent
RESOURCE = ROOT / 'static/mall/medal_resources'
BOOKS = {2460281: ('37.0', 2, 0), 2460282: ('37.0', 3, 1000),
         2460283: ('1012.1001', 2, 1000), YUNHAI_BOOK: (YUNHAI_SEASON, 2, 0)}
CHALLENGE_TICKET = 2460006
MONEY = {1: 'bound_silver', 2: 'bound_points', 13: 'shenbing_soul', 19: 'langwen_smelt_points'}
REWARD_FIELDS = ('freeRewardId', 'payRewardId', 'eliteRewardId')
EMPTY = dict(tier=0, experience=0, claimed={})


@cache
def seasons():
    windows, _ = medal_calendar.catalogue()
    windows = dict(windows)
    windows[YUNHAI_BOOK] = medal_calendar.yunhai_window()
    contents = json.loads((RESOURCE / 'MedalLevelCfgTable_1341133175.xml.rows.json').read_bytes())
    payloads = {str(row['m_nId']): row for row in
                json.loads((RESOURCE / 'common_reward_ptt_decoded_20261112.json').read_bytes())}
    groups = {'37.0': (2460281, 50), '1012.1001': (2460283, 25), YUNHAI_SEASON: (YUNHAI_BOOK, 150)}
    result = {}
    for key, (item, count) in groups.items():
        sid, mid = key.split('.')
        levels = {}
        for entry in contents['rows']:
            row = entry['attributes']
            if (row.get('season_id'), row.get('medal_id')) != (sid, mid):
                continue
            level = int(row['level'])
            if level in levels:
                raise ValueError('Duplicate medal reward level')
            tracks = []
            for field in REWARD_FIELDS:
                rewards = []
                for reward_id in filter(None, row.get(field, '').split(';')):
                    raw = payloads[reward_id]
                    if any(raw[k] for k in ('m_nTitleIdArray', 'm_nAchvIdArray', 'm_nForceIdArray', 'm_nForcePointArray',
                                            'm_nScoreTypeArray', 'm_nScoreNumArray', 'm_nFriendlyValue', 'm_eFriendlyValueOpType',
                                            'm_iFriendlyValueOpId', 'm_nXiuwei', 'm_nTongXinExp',
                                            'm_nMentorPointForAllMaster', 'm_bNeedNotify')):
                        raise ValueError('Unverified medal reward component')
                    if any(binding != 1 for binding in raw['m_nItemBindArray']):
                        raise ValueError('Unverified medal item binding')
                    goods = tuple(zip(raw['m_nItemIdArray'], raw['m_nItemNumArray'], raw['m_nItemBindArray'], strict=True))
                    money = tuple((MONEY[t], n) for t, n in zip(raw['m_nMoneyTypeArray'], raw['m_nMoneyNumArray'], strict=True))
                    rewards.append((raw['m_nId'], goods, money))
                tracks.append(tuple(rewards))
            levels[level] = int(row['levelExp']), tuple(tracks)
        if sorted(levels) != list(range(1, count + 1)):
            raise ValueError('Missing original medal reward levels')
        result[key] = dict(window=windows[item], levels=levels)
    return result


def apply_gift_rules(catalog):
    from gift_catalog import compile_row

    original = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    for item, (key, tier, exp) in BOOKS.items():
        row = original[str(item)]
        sid, mid = key.split('.')
        if row['condition'] or row['batch_max'] != 1 or row['extra_type'] != 0:
            raise ValueError('Changed original medal unlock item')
        if item == YUNHAI_BOOK:
            bonus = f'AddGoods({CHALLENGE_TICKET},3,true)'
            if row['other_effect'] != f'LuaActorMedalUnlock({sid},{mid}) {bonus}':
                raise ValueError('原云海令解锁和畅行券奖励脚本已变更')
            rule = compile_row(dict(row, other_effect=bonus),
                               {str(item): dict(kind='normal'), str(CHALLENGE_TICKET): dict(kind='normal')},
                               {item: 2, CHALLENGE_TICKET: 2})
        else:
            if re.fullmatch(rf'LuaUnlockMedal\(\s*{sid},\s*{mid},\s*{tier}\s*\)', row['other_effect']) is None:
                raise ValueError('Changed original medal unlock item')
            rule = compile_row(dict(row, other_effect=f'AddGoods({item},1,true)'),
                               {str(item): dict(kind='normal')}, {item: 2})
            rule['grants'] = []
        rule.update(script=row['other_effect'], mode='native_medal_unlock',
                    medal=dict(key=key, tier=tier, experience=exp))
        catalog['items'][str(item)] = rule
        catalog['unsupported'].pop(str(item), None)


def validate(data):
    if type(data) is not dict:
        raise ValueError('Invalid medal state')
    if not data:
        return
    configs = seasons()
    for key, row in data.items():
        if (key not in configs or type(row) is not dict or set(row) != {'tier', 'experience', 'claimed'}
                or type(row['tier']) is not int or row['tier'] not in (0, 2, 3)
                or (key != '37.0' and row['tier'] == 3)
                or type(row['experience']) is not int or not 0 <= row['experience'] < 2**31
                or type(row['claimed']) is not dict):
            raise ValueError('Invalid seasonal medal')
        levels = configs[key]['levels']
        for level, mask in row['claimed'].items():
            if not isinstance(level, str) or not level.isascii() or not level.isdecimal():
                raise ValueError('Invalid seasonal medal claim level')
            entry = levels.get(int(level))
            allowed = (1 << max(1, row['tier'])) - 1
            if (str(int(level)) != level or entry is None or entry[0] > row['experience']
                    or type(mask) is not int or not 1 <= mask <= allowed
                    or any(mask & (1 << i) and not track for i, track in enumerate(entry[1]))):
                raise ValueError('Invalid seasonal medal claim')


def unlock(state, rule):
    from native_purchase_store import PurchaseError

    key, tier = rule['key'], rule['tier']
    current = state.medals.get(key, EMPTY)
    if current['tier'] >= tier:
        raise PurchaseError('该战令档位已解锁，道具未消耗。')
    state.medals[key] = dict(current, tier=tier, experience=current['experience'] + rule['experience'])


def query_packet(key, row, error=0):
    sid, mid = map(int, key.split('.'))
    rewards = [(int(level), *(int(bool(mask & (1 << i))) for i in range(3)))
               for level, mask in sorted(row['claimed'].items(), key=lambda pair: int(pair[0]))]
    return wire.build_query(sid, mid, experience=row['experience'], paid=int(row['tier'] >= 2),
                            pay_locked=0, rewards=rewards, elite=int(row['tier'] == 3), error=error)


@cache
def wallet_caps():
    from gift_simple_rules import bound_silver_capacity, gift_money_capacity, langwen_smelt_capacity

    limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    rules = (bound_silver_capacity(limits), gift_money_capacity(limits, 13), langwen_smelt_capacity(limits))
    return {rule['currency']: rule['maximum'] for rule in rules}


def claim_level(store, proposed, key, level, selected):
    from native_purchase_store import MAX_MONEY, Offer, PurchaseError

    current = proposed.medals.get(key, EMPTY)
    required, tracks = seasons()[key]['levels'][level]
    # 原客户端一键领取会同时选择三个档位，仅结算已解锁且有奖励的档位。
    selected &= ((1 << max(1, current['tier'])) - 1)
    selected &= sum(bool(track) << index for index, track in enumerate(tracks))
    if current['experience'] < required:
        raise PurchaseError(f"战令经验不足，当前 {current['experience']}，需要 {required}。")
    if not selected:
        raise PurchaseError('尚未满足该战令奖励的领取条件。')
    previous = current['claimed'].get(str(level), 0)
    pending = selected & ~previous
    for index, track in enumerate(tracks):
        if not pending & (1 << index):
            continue
        for reward_id, goods, money in track:
            for item, count, bound in goods:
                offer = Offer(f'medal.{key}.{level}.{index}.{reward_id}.{item}', item, count, 'points', 0, bound)
                store._offer(offer)
                store._deliver(proposed, offer, 1)
            for wallet, amount in money:
                total = proposed.wallets.get(wallet, 0) + amount
                if total > wallet_caps().get(wallet, MAX_MONEY):
                    raise PurchaseError('领取战令奖励将超过货币持有上限。')
                proposed.wallets[wallet] = total
    claimed = previous | selected
    if pending:
        proposed.medals[key]['claimed'][str(level)] = claimed
    return claimed, pending


def claim_expired_rewards(mall):
    from native_medal_challenges import catalogue, recover_signins, COMPLETE, CLAIMED
    from native_purchase_store import PurchaseError, transaction_lock
    from native_system_chat import build_system_chat

    store = mall.store
    with transaction_lock(store):
        now = store.wall_clock()
        proposed = deepcopy(store.state)
        changed = set()
        challenge_count = reward_count = 0
        try:
            store.assert_current_save()
            recover_signins(proposed, now)
            groups, challenges = catalogue()
            for challenge, row in challenges.items():
                if now < groups[row.group][2] or proposed.medal_challenges.get(str(challenge)) != COMPLETE:
                    continue
                current = proposed.medals.get(row.medal, EMPTY)
                proposed.medals[row.medal] = dict(deepcopy(current), experience=current['experience']+row.experience)
                proposed.medal_challenges[str(challenge)] = CLAIMED
                changed.add(row.medal)
                challenge_count += 1
            for key, config in seasons().items():
                if now < config['window'][1] or key not in proposed.medals:
                    continue
                for level, (required, _) in config['levels'].items():
                    if proposed.medals[key]['experience'] < required:
                        continue
                    _, pending = claim_level(store, proposed, key, level, 7)
                    if pending:
                        changed.add(key)
                        reward_count += pending.bit_count()
            if proposed != store.state:
                store._commit(proposed)
        except PurchaseError as error:
            return [build_system_chat('战令补领失败，'+str(error), server_time=int(now))]
        if not changed:
            return []
        mall._restore()
        packets = []
        for key in sorted(changed):
            sid, mid = map(int, key.split('.'))
            current = store.state.medals[key]
            packets.extend((wire.build_experience(sid, mid, current['experience']), query_packet(key, current)))
        if reward_count:
            packets.extend((*mall.snapshot_packets(), mall.money()))
        packets.append(build_system_chat(f'已补领到期战令的 {challenge_count} 项挑战经验和 {reward_count} 份等级奖励。',
                                         server_time=int(now)))
        return packets


def handle_request(mall, message, inner):
    from native_purchase_store import PurchaseError, transaction_lock
    from native_system_chat import build_system_chat

    store = mall.store
    try:
        request = wire.decode_request(message, inner, store.actor)
    except ValueError:
        return []
    sid, mid = request['season_id'], request['medal_id']
    key = f'{sid}.{mid}'
    config = seasons().get(key)
    current = store.state.medals.get(key, EMPTY)
    now = store.wall_clock()
    available = config is not None and config['window'][0] <= now
    if message == wire.QUERY_REQ:
        return [query_packet(key, current, 0 if available else -120008)]
    level = request['level']
    flags = tuple(request[k] for k in ('free', 'paid', 'elite'))
    selected = sum(flag << i for i, flag in enumerate(flags))

    def response(result, mask):
        return wire.build_reward(sid, mid, level, free=mask & 1, paid=(mask >> 1) & 1,
                                 elite=(mask >> 2) & 1, error=result)

    with transaction_lock(store):
        try:
            store.assert_current_save()
            if not available or level not in config['levels'] or not selected:
                raise PurchaseError('该战令奖励当前不可领取。')
            proposed = deepcopy(store.state)
            claimed, pending = claim_level(store, proposed, key, level, selected)
            if not pending:
                return [response(0, claimed)]
            store._commit(proposed)
        except PurchaseError as error:
            return [response(-120008, 0), build_system_chat(str(error), server_time=int(now))]
        mall._restore()
        return [response(0, claimed), *mall.snapshot_packets(), mall.money()]
