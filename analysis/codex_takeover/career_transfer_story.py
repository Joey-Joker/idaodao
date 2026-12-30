"""转职只补目标门派的进度，保留普通主线、见闻书和已发奖励的来源。"""
from functools import cache

from career_transfer_rules import original_tables


# 任务组里没有列入开场主线队列的隐藏任务，来自对应的原 QuestTable。
EXTRA_GROUP_QUESTS = {920: (2622,), 936: (2667, 2668, 2669, 26691, 26692, 26693, 26694, 26695, 26696, 26697),
                      939: (3310,)}
HANGZHOU = frozenset((5401, 5411, 5412, 5413, 5417, 5418, 5419, 5470, 5471, 5472))


@cache
def school_progress(career):
    from story_opening import CLOUD_CITY, GROUPS, SCHOOL_PATHS, STAGES

    rows = [r for r in original_tables()['upgrade']['rows'] if r['Career'] == career]
    upgrade = [r for r in rows if r['enumUpgradeType'] == 2]
    groups = {r['QGroupId'] for r in upgrade if r['QGroupId']}
    quests = {r['QuestId'] for r in upgrade if r['QuestId']}
    quests.update(q for q in SCHOOL_PATHS.get(career, CLOUD_CITY) if GROUPS[q] % 900000 in groups)
    quests.update(q for group in groups for q in EXTRA_GROUP_QUESTS.get(group, ()))
    # 首次回门的桥段属于九华的末组，随目标门派的父任务一同关闭。
    quests.update(child for parent in tuple(quests) for child in STAGES.get(parent, ()))
    quests.update(r['QuestId'] for r in rows if r['enumUpgradeType'] == 0 and r['QuestId'] in HANGZHOU)
    if career == 6:
        # 洗髓丹要求补到第五十三回《血衣聚众围少林》，不越过下一回的盗圣传书。
        quests.update(q for q in SCHOOL_PATHS[6] if GROUPS[q] % 900000 == 900)
        quests.update(r['QuestId'] for r in rows if r['enumUpgradeType'] == 1
                      and 25240 <= r['QuestId'] <= 25242)
    return (frozenset(quests), frozenset(e for r in upgrade for e in r['EventIdsArray']),
            frozenset(p for r in upgrade for p in r['PlotIdsArray']))


def story_career(opening, current):
    from story_opening import CLOUD_CITY, SCHOOL_OF, SHAOLIN

    if not opening:
        return current
    qid = opening['quest']
    if qid in CLOUD_CITY:
        return 11
    if str(qid) in SHAOLIN:
        return opening.get('route', 12)
    return opening.get('route', SCHOOL_OF.get(qid, current))


def chapter_entry(career):
    from story_opening import GROUPS, SCHOOL_PATHS
    return {q for q in SCHOOL_PATHS.get(career, ()) if GROUPS[q] % 900000 == 900}


def validate_transfers(records):
    if type(records) is not dict or not records or len(records) > 14:
        raise ValueError('转职门派进度无效')
    for key, quests in records.items():
        if key not in {str(i) for i in range(14)}:
            raise ValueError('转职目标门派无效')
        allowed = school_progress(int(key))[0]
        if key == '6':
            allowed = allowed | chapter_entry(10) | chapter_entry(12)
        if (type(quests) is not list or any(type(q) is not int or q not in allowed for q in quests)
                or quests != sorted(set(quests))):
            raise ValueError('转职补齐的任务不属于对应门派')


def prepare_story(state, role, now):
    from native_quick_events import completed_quests, projection
    from native_story_quick import advance_ordinary, all_completed
    from story_opening import SHARED_STAGES

    target = role['career']
    old = state.story_opening
    route = story_career(old, target)
    done = all_completed(state, role['level'], now)
    imported = school_progress(target)[0]
    if target == 6:
        # 从龙与长生在第五十三回的首段各有自己的少林之难。
        imported |= chapter_entry(route)
    state.quick_events.setdefault('groups', {})
    transfers = state.quick_events.setdefault('transfers', {})
    key = str(target)
    # 手动已提交的付奖任务不能再标成免发奖，否则原存档的奖励回执会失配。
    transfers[key] = sorted(set(transfers.get(key, ())) | (imported - done))
    if old and old['quest'] in completed_quests(state.quick_events):
        advance_ordinary(state, role, now)
        if str(old['quest']) in SHARED_STAGES:
            old['route'] = route
    projection(state)
