"""天地风云联赛个人奖励及原系统邮件内容。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re

from actor_activity_state import DAY
from family_league import ROUND_WINDOWS, battle_result
from family_league_towers import BASES, TARGETS, base_fallen_at


SAVE_VERSION = 149
HONOR_REQUIRED = 20
LOSER_ENEMY_BASE_LIMIT = 475000
# Event 50003 has equivalent versions of these callbacks for its result tiers.
WIN_MUSIC, LOSS_MUSIC = 675458, 675473
WIN_LOW_HONOR, LOSS_LOW_HONOR, ENEMY_BASE_HP_NOTICE = 675468, 675487, 675483
MAIL_DELIVERED_NOTICE = 697350
EXPIRE_SECONDS = 365 * DAY
VICTORY_PACKAGE = 1802630
FIRST_SILVER = 1803304
# The local realm supports level 200. Use the original server >150 band.
FIRST_REGION = 1803312
REGIONS = range(FIRST_REGION, FIRST_REGION + 9)
SILVERS = range(FIRST_SILVER, FIRST_SILVER + 8)
SOURCE = Path(__file__).parent / 'static/mall/medal_resources/common_reward_ptt_decoded_20261112.json'
POLICY_SOURCE = Path(__file__).parent / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
DROP_SOURCE = Path(__file__).parent / 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json'
VICTORY_GIFT = 1001588
VICTORY_GIFT_MODE = 'native_league_victory'
COURAGE_GIFT, COURAGE_POOL = 1001823, 31250
COURAGE_POOL_SHA256 = '98723cd4042dfacfcaf5dff87b3d696c12392aa1432918827fcc9d4903f9b88f'
SPIRIT_CHOICE, SPIRIT_MIN_LEVEL = 3333099, 120
SPIRIT_BOXES = (3333071, 3333074, 3333075)
VICTORY_SCRIPT_SHA256 = '628ee3acef9a310393c251700dead8e3b419334ee75be1026d0513ec3010e039'


@cache
def packages():
    wanted = {VICTORY_PACKAGE, *REGIONS, *SILVERS}
    result = {}
    for row in json.loads(SOURCE.read_bytes()):
        package = row['m_nId']
        if package not in wanted:
            continue
        items = tuple(zip(row['m_nItemIdArray'], row['m_nItemNumArray'], row['m_nItemBindArray'], strict=True))
        money = tuple(zip(row['m_nMoneyTypeArray'], row['m_nMoneyNumArray'], strict=True))
        if package in SILVERS:
            if items or len(money) != 1 or money[0][0] != 1 or money[0][1] <= 0:
                raise ValueError('联赛碎银奖励配置不符。')
        elif money or not items or any(tid <= 0 or count <= 0 or binding != 1 for tid, count, binding in items):
            raise ValueError('联赛战区或胜利礼盒配置不符。')
        if package in result:
            raise ValueError('联赛个人奖励配置重复。')
        result[package] = items, money[0][1] if money else 0
    if result.keys() != wanted:
        raise ValueError('联赛个人奖励配置不完整。')
    return result


def reward_ids(stage, code, side):
    region = FIRST_REGION + stage
    if code == 9:
        return (region,)
    winner = 1 if code <= 4 else 2
    severity = (code - 1) % 4
    if side == winner:
        return region, FIRST_SILVER + severity, VICTORY_PACKAGE
    return region, FIRST_SILVER + 7 - severity


def settled_at(match, damage):
    _, _, start, end, _ = ROUND_WINDOWS[match.get('round', 1) - 1]
    if not match['pair'][1]:
        return match['week'] + start
    return base_fallen_at(damage) or match['week'] + end


def _personal_result(actor, match, battle):
    stats, damage, _ = battle
    bye = not match['pair'][1]
    code, _ = battle_result(battle, bye=bye)
    side = match['side']
    winner = 3 if code == 9 else 1 if code <= 4 else 2
    lost = winner not in (side, 3)
    if not bye and stats[1][actor][7] < HONOR_REQUIRED:
        return code, winner, LOSS_LOW_HONOR if lost else WIN_LOW_HONOR
    if lost:
        enemy = BASES[2-side]
        if TARGETS[enemy].hp - damage.get(enemy, (0, 0, 0))[0] > LOSER_ENEMY_BASE_LIMIT:
            return code, winner, ENEMY_BASE_HP_NOTICE
    return code, winner, None


def outcome(actor, match, battle):
    code, _, denial = _personal_result(actor, match, battle)
    return code if denial is None else None


def result_notices(actor, match, battle):
    if actor not in battle[0][1]:
        return []
    _, winner, denial = _personal_result(actor, match, battle)
    notices = [] if winner == 3 else [WIN_MUSIC if winner == match['side'] else LOSS_MUSIC]
    if denial is not None:
        notices.append(denial)
    return notices


def validate(inbox, participation):
    from social_state import _integer

    if type(inbox) is not dict or not inbox.keys() <= participation.keys():
        raise ValueError('联赛个人奖励缺少参赛记录。')
    for instance, row in inbox.items():
        if type(row) is not dict or row.keys() != {'sent', 'stage', 'code', 'read_at', 'claimed', 'level'}:
            raise ValueError('无效联赛个人奖励回执。')
        match = participation[instance]
        _, _, starts, ends, _ = ROUND_WINDOWS[match.get('round', 1) - 1]
        _integer(row['sent'], match['week'] + starts, match['week'] + ends, 'league_rewards.sent')
        _integer(row['stage'], 0, 0 if match.get('playoff') else 8, 'league_rewards.stage')
        _integer(row['code'], 1, 9, 'league_rewards.code')
        _integer(row['level'], 1, 200, 'league_rewards.level')
        if 'level' in match and row['level'] != match['level']:
            raise ValueError('联赛奖励等级与参赛记录不一致。')
        _integer(row['read_at'], row['sent'] if row['read_at'] else 0, 2**31 - 1, 'league_rewards.read_at')
        if type(row['claimed']) is not bool or row['claimed'] and not row['read_at']:
            raise ValueError('无效联赛个人奖励领取状态。')


def incoming(inbox, participation, actor, now):
    rows = []
    for instance, receipt in inbox.items():
        sent = receipt['sent']
        expires = min(2**31 - 1, sent + EXPIRE_SECONDS)
        if not sent <= now < expires:
            continue
        match = participation[instance]
        items, flags, silver = {}, {}, 0
        for package in reward_ids(receipt['stage'], receipt['code'], match['side']):
            grants, money = packages()[package]
            silver += money
            for tid, count, binding in grants:
                if tid == SPIRIT_CHOICE and receipt['level'] < SPIRIT_MIN_LEVEL:
                    continue
                items[tid] = items.get(tid, 0) + count
                flags[tid] = binding
        text = '这是您参加天地风云联赛所获得的奖励。'
        if silver:
            text += f'领取附件时同时获得碎银{silver // 10000}金。'
        digest = sha256(f'family-league-mail:{actor}:{instance}'.encode()).digest()
        mail = (1 << 48) | int.from_bytes(digest[:6], 'big')
        rows.append(dict(id=mail, sent=sent, expires=expires, sender='系统', title='天地风云联赛奖励',
                         text=text, attachments=tuple(items.items()), attachment_flags=flags, bound_silver=silver,
                         read_at=receipt['read_at'], claimed=receipt['claimed'], league_reward=instance))
    return rows


@cache
def item_lifetimes():
    policies = json.loads(POLICY_SOURCE.read_bytes())
    durations = {tid: 2 * DAY for tid in (1001823, *range(1002694, 1002703))}
    durations.update(dict.fromkeys(SPIRIT_BOXES, 7 * DAY))
    results = {}
    for tid, duration in durations.items():
        row = policies[str(tid)]
        if (row['expire_type'], row['expire_duration'], row['expire_type2'], row['expire_duration2'],
                row['expire_cron_bytes'], row['expire_cron2_bytes']) != (2, duration, 0, 0, 0, 0):
            raise ValueError('联赛礼盒的原取得时效配置发生变化。')
        results[str(tid)] = row
    return results


@cache
def victory_gift():
    from gift_catalog import ROOT, compile_row

    key = str(VICTORY_GIFT)
    row = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items'][key]
    script = row['other_effect']
    if sha256(script.encode()).hexdigest() != VICTORY_SCRIPT_SHA256:
        raise ValueError('风云联赛胜利礼盒的原脚本发生变化。')
    entries = [tuple(map(int, match)) for match in re.findall(r'\{(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)\}', script)]
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads(POLICY_SOURCE.read_bytes())
    bindings = {tid: policies[str(tid)]['binding'] for tid in (VICTORY_GIFT, *(entry[1] for entry in entries))}
    literals = ';'.join(f'AddGoods({tid},1)' for _, tid, _, _, _, _ in entries)
    rule = compile_row(dict(row, other_effect=literals), items, bindings)
    choices, completed = [], {}
    for grant, (weapon, tid, first, last, soul, part) in zip(rule['grants'], entries, strict=True):
        # Reuse the offline LuaRandomInt convention 0..n-1 used for material gifts.
        choices.append(dict(drop_id=0, reward_id=tid, weight=min(last, 599) - first + 1, grants=[grant]))
        completed[tid] = (weapon, part, soul)
    rule.update(script=script, mode=VICTORY_GIFT_MODE, grants=[], batch_max=1,
                weighted_draws=[dict(control_id=0, batch_scaled=False, total_weight=599, choices=choices)],
                league_victory_chapters=completed,
                cached_wallets=[dict(currency='shenbing_soul', count=25)])
    return rule


@cache
def spirit_choice_gift():
    from gift_catalog import ROOT
    from select_gift_catalog import compile_select

    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    resources = json.loads((ROOT / 'static/gifts/choice_bag_resources_20261101_103857.json').read_bytes())
    return compile_select(rows[str(SPIRIT_CHOICE)], items, resources, timed_rewards=SPIRIT_BOXES)


@cache
def courage_gift():
    from gift_catalog import ROOT, compile_row
    from gift_decoded_cached_rules import probability
    from gift_simple_rules import gift_money_capacity

    row = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items'][str(COURAGE_GIFT)]
    if row['other_effect'] != f'LuaActorUseRandomBox({COURAGE_POOL})' or '神魄：210点' not in row['explain']:
        raise ValueError('联赛奋勇礼原脚本或神魄说明发生变化。')
    pool, = (entry for entry in json.loads(DROP_SOURCE.read_bytes()) if entry['m_nId'] == COURAGE_POOL)
    encoded = json.dumps(pool, sort_keys=True, separators=(',', ':')).encode()
    if sha256(encoded).hexdigest() != COURAGE_POOL_SHA256:
        raise ValueError('联赛奋勇礼原掉落配置发生变化。')

    parcel, = pool['m_vecNpcDropParcels']
    money_group, tokens_group, rare_group, voucher_group = parcel['m_vecNpcDropItemGroups']
    money, = money_group['m_vecNpcDropItems']
    tokens, = tokens_group['m_vecNpcDropItems']
    rare, = rare_group['m_vecNpcDropItems']
    voucher, = voucher_group['m_vecNpcDropItems']
    # The original tooltip gives 210 souls. The pool supplies 160 one-soul
    # tokens and a guaranteed 50-unit currency node. This mapping is scoped
    # to pool 31250 and leaves the original tokens as items in the bag.
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads(POLICY_SOURCE.read_bytes())
    physical = (tokens, voucher, rare)
    bindings = {tid: policies[str(tid)]['binding']
                for tid in (COURAGE_GIFT, *(node['m_nItemId'] for node in physical))}
    literals = ';'.join(f"AddGoods({node['m_nItemId']},{node['m_nCount']},true)" for node in physical)
    rule = compile_row(dict(row, other_effect=literals), items, bindings)
    token_grant, voucher_grant, rare_grant = rule['grants']
    chance = probability(rare_group['m_fPosibility'])
    rule.update(mode='native_cached_random', script=row['other_effect'], grants=[token_grant, voucher_grant],
                wallet_grants=[dict(currency='shenbing_soul', count=money['m_nCount'])], batch_max=1,
                wallet_capacity_checks=[gift_money_capacity(
                    json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits'],13)],
                cached_pools=[dict(pool_id=COURAGE_POOL, groups=[
                    dict(parcel_index=0, group_index=2, probability=chance, rounds=rare_group['m_nRound'],
                         total_weight=rare['m_nWeight'],
                         choices=[dict(index=0, weight=rare['m_nWeight'], grants=[rare_grant])])
                ])])
    return rule


def apply_league_gifts(catalog):
    for rule in (victory_gift(), spirit_choice_gift(), courage_gift()):
        key = str(rule['id'])
        catalog['items'][key] = deepcopy(rule)
        catalog['unsupported'].pop(key, None)
