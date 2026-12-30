"""衍武原表与修习、切换、清除的条件。"""
from functools import cache
import json
from pathlib import Path
from dataclasses import dataclass


@dataclass(frozen=True)
class Rules:
    level: int
    npc_id: int
    pill_id: int
    unlock_or_clear_count: int
    switch_cd_raw: int
    reselect_cd_raw: int
    exchange_costs_raw: tuple[int, ...]
    box_id: int
    box_level: int
    box_cd_ms: int
    bound_pills_per_box: int
    pill_lifetime_seconds: int


def read_rules(contract):
    """输入为已解析的 yanwu_pill_original_contract_20261120.json。"""
    cfg = contract['archive']['dual_career_table']['configuration']
    box = contract['gift_original']
    grant, = box['grants']
    life = contract['pill_original_get_lifetime']
    pill = int(cfg['nReselectItemID'])
    if grant['template_id'] != pill or not grant['bound'] or life['expire_type'] != 2:
        raise ValueError('开盒产物与绑定衍武丹的获得计时规则不一致')
    if int(cfg['nReselectItemNum']) != 1:
        raise ValueError('衍武扩位和清除必须各消耗一枚丹')
    return Rules(
        level=int(cfg['nLevel']), npc_id=int(cfg['nFunctionalNpcId']),
        pill_id=pill,
        # 合同 native_wire.cost_rule 记载解锁提示与清除共用配置。
        unlock_or_clear_count=int(cfg['nReselectItemNum']),
        switch_cd_raw=int(cfg['nCD']), reselect_cd_raw=int(cfg['nReselectCD']),
        exchange_costs_raw=tuple(map(int, cfg['nCareerExchangeCostMoneyNum'].split(';'))),
        box_id=box['id'], box_level=box['min_level'], box_cd_ms=box['cooldown_ms'],
        bound_pills_per_box=grant['count'], pill_lifetime_seconds=life['expire_duration'],
    )


def _level_issues(rules, level):
    return ['level_too_low'] if level < rules.level else []


def unlock_blockers(rules, *, level, at_career_limit, usable_pills):
    issues = _level_issues(rules, level)
    if at_career_limit:
        issues.append('career_limit')
    if usable_pills < rules.unlock_or_clear_count:
        issues.append('pill_shortage')
    return tuple(issues)


def select_blockers(rules, *, level, main, learned, target, has_free_slot):
    """体型不符仅提示确认，仍可修习。target 为已解析的门派，None 表示未选择。"""
    issues = _level_issues(rules, level)
    if not has_free_slot:
        issues.append('no_free_slot')
    if target is None:
        issues.append('missing_target')
    elif target == main or target in learned:
        issues.append('already_learned')
    return tuple(issues)


def switch_blockers(rules, *, level, main, learned, target, body_supported,
                    switch_cd_active, in_contest_queue, busy, money_insufficient):
    issues = _level_issues(rules, level)
    if target is None:
        issues.append('missing_target')
    elif target != main and target not in learned:
        issues.append('not_learned')
    elif not body_supported:
        issues.append('body_mismatch')
    if switch_cd_active:
        issues.append('switch_cd')
    if in_contest_queue:
        issues.append('contest_queue')
    if busy:
        issues.append('switch_busy')
    if money_insufficient:
        issues.append('money_shortage')
    return tuple(issues)


def clear_blockers(rules, *, level, main, active, learned, switch_cd_active,
                   reselect_cd_active, usable_pills):
    """仅检查重选时的清除步骤，不推断清除范围或下一次选修的费用。"""
    issues = _level_issues(rules, level)
    if not learned:
        issues.append('no_secondary')
    if active != main:
        issues.append('not_in_main')
    if switch_cd_active:
        issues.append('switch_cd')
    if reselect_cd_active:
        issues.append('reselect_cd')
    if usable_pills < rules.unlock_or_clear_count:
        issues.append('pill_shortage')
    return tuple(issues)


@cache
def rules():
    path = Path(__file__).resolve().parent/'static/mall/yanwu_pill_original_contract_20261120.json'
    return read_rules(json.loads(path.read_bytes()))
