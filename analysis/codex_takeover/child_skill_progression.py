"""Skill book progression using original ChildSkillTable costs and experience."""

from collections import Counter
from dataclasses import asdict
from functools import cache
import json
from pathlib import Path

from child_protocol import SKILL_UPGRADE_MAX
from native_purchase_store import Offer, PurchaseError


SOURCE = Path(__file__).resolve().parent / 'static/companions/child_skill_progression_original_20261119.json'
SKILL_ERROR = -120008


@cache
def rules():
    source = json.loads(SOURCE.read_bytes())
    if source['schema'] != 'child-skill-progression-original-v1' or len(source['ranks']) != 1120:
        raise ValueError('Invalid original child skill progression table')
    return {row[0]: row for row in source['ranks']}, source['rolls']


def rank_entry(children, skill):
    if skill not in rules()[0]:
        raise PurchaseError('师妹尚未学会该心法')
    entry = next((row for row in children['skills']['entries'] if row[0] == skill), None)
    if entry is None:
        raise PurchaseError('当前师妹心法等级已变更，请刷新后重试')
    return entry


def receipt_line(store, operation, skill, material, quantity, silver):
    flags = store.policies[material].allowed_flags
    offer = Offer(f'child.skill.{operation}.{skill}', material, quantity, 'silver', silver, min(flags))
    return dict(asdict(offer), quantity=1)


def breakthrough(store, proposed, skill):
    entry = rank_entry(proposed.children, skill)
    materials = rules()[0][skill][5]
    if not materials or entry[2]:
        raise PurchaseError('该心法当前等级无需突破')
    item, quantity = materials[0]
    store._consume_exchange_items(proposed, item, quantity)
    entry[2] = 1
    return [receipt_line(store, 'break', skill, item, quantity, 0)]


def upgrade(store, proposed, skill, attempts, randbelow):
    if not 1 <= attempts <= SKILL_UPGRADE_MAX:
        raise PurchaseError('无效的师妹心法修炼次数')
    children = proposed.children
    skills = children['skills']
    entry = rank_entry(children, skill)
    ranks, rolls = rules()
    weight_total = sum(weight for _, weight in rolls)
    material_ids = {material for row in ranks.values() for material, _ in row[4]}
    stock = Counter({material: sum(item.count for item in store._exchange_candidates(proposed, material))
                     for material in material_ids})
    outcomes, lines = [], []
    failure = None
    for _ in range(attempts):
        current, exp, unlocked = entry
        _, _, threshold, silver, ((material, quantity),), gate, _ = ranks[current]
        if not threshold:
            failure = '该师妹心法已满级'
        elif gate and not unlocked:
            failure = '请先突破当前师妹心法等级'
        elif proposed.wallets.get('silver', 0) < silver:
            failure = '升级师妹心法所需碎银不足'
        elif stock[material] < quantity:
            failure = '升级师妹心法所需材料不足'
        if failure:
            if not outcomes:
                raise PurchaseError(failure)
            outcomes.append((SKILL_ERROR, current, 0, current, exp))
            break

        store._consume_exchange_items(proposed, material, quantity)
        stock[material] -= quantity
        proposed.wallets['silver'] -= silver
        lines.append(receipt_line(store, 'upgrade', current, material, quantity, silver))
        roll = randbelow(weight_total)
        for gained, weight in rolls:
            if roll < weight:
                break
            roll -= weight
        exp += gained
        if exp >= threshold:
            rank = current + 1
            exp = exp - threshold if ranks[rank][2] else 0
            entry[:] = [rank, exp, 0]
            skills['collect_value'] += ranks[rank][6]
            for page in skills['pages']:
                for child in page['children']:
                    for slots in (child['combine'], child['passive']):
                        slots[:] = [rank if equipped == current else equipped for equipped in slots]
        else:
            entry[1] = exp
        outcomes.append((0, current, gained, entry[0], entry[1]))
    return outcomes, lines, failure
