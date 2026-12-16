"""原包魅力进度、分类等级和等级物品奖励。"""
from functools import cache
import json
from pathlib import Path

ROOT = Path(__file__).with_name('static') / 'charm'
# 原1FB2D40将成就大类映射为魅力分类；子分类使用dwSeriesId。
ACHIEVEMENT_TYPES = {10: 0, 11: 1, 19: 2, 12: 3, 13: 4}


@cache
def catalog():
    progress = {row['nId']: row for row in json.loads((ROOT / 'CharmProgressRewardTable.json').read_bytes())}
    levels = json.loads((ROOT / 'CharmLevelTable.json').read_bytes())
    rewards = {row['m_nId']: row for row in json.loads((ROOT / 'level_rewards.json').read_bytes())}
    return progress, levels, rewards


@cache
def reward_uses():
    return json.loads((ROOT / 'reward_uses.json').read_bytes())


def values(state):
    from achievement_catalog import catalog as achievements
    from achievement_progress import completed
    main = [0] * 5
    series = {}
    definitions = achievements()['definitions']
    for aid in completed(state):
        row = definitions[str(aid)]
        amount = sum(a for kind, a, b in row['rewards'] if kind == 10)
        if amount:
            main[ACHIEVEMENT_TYPES[row['eAchvType']]] += amount
            sid = row['dwSeriesId']
            series[sid] = series.get(sid, 0) + amount
    return main, series


def level(kind, main, series):
    rows = sorted((row for row in catalog()[1] if row['nCharmType'] == kind), key=lambda row: row['nLevel'])
    current = rows[0]
    for row in rows[1:]:
        if main[kind] < current['nCharmValue'] or series.get(current['nSubCharmType'], 0) < current['nSubCharmValue']:
            break
        current = row
    return current
