"""转职和转回时迁移现有称号、成就及领奖引用，不重新发奖。"""
from collections import defaultdict
from functools import cache

from achievement_catalog import catalog
from achievement_progress import completed, quest_completion_counts
from career_transfer_rules import mapped_id, original_tables
from title_item_catalog import resources as title_resources


def resolve_achievement_item(state, achievement):
    """旧门派成就道具的领取和回执都应引用已转入的完成记录。"""
    journal = state.career_transfer
    if not journal:
        return achievement
    done = state.achievements.get('completed', {})
    if str(achievement) not in done:
        for row in original_tables()['mappings']['achievement']['rows']:
            if achievement in row[1:]:
                current = row[journal['after']['career'] + 1]
                if current is not None and str(current) in done:
                    return current
                break
    return achievement


def _title_changes(titles, source, target):
    changes = {}
    for old in dict.fromkeys(row[source + 1] for row in original_tables()['mappings']['title']['rows']):
        key = str(old)
        if key not in titles:
            continue
        try:
            new = mapped_id('title', old, source, target)
            # 转职存档不记录原称号，转回时必须能从目标唯一还原。
            mapped_id('title', new, target, source)
        except ValueError as error:
            name = title_resources()['actor_titles'][key]['definition']['szName']
            raise ValueError(f'称号「{name}」的转职或转回对应关系不唯一，无法保留原称号。') from error
        if new == old:
            continue
        data = title_resources()
        if str(new) in titles:
            name = data['actor_titles'][str(new)]['definition']['szName']
            raise ValueError(f'已拥有称号「{name}」，转职会覆盖原获得时间。')
        if any(data[field].get(key) != data[field].get(str(new))
               for field in ('title_lifetimes', 'title_calendars')):
            name = data['actor_titles'][key]['definition']['szName']
            raise ValueError(f'称号「{name}」转职后无法保留原期限。')
        changes[old] = new
    return changes


@cache
def _condition_uses():
    # 部分门派共用剧情和见闻条件，或在同一成就中重复引用同一个条件。
    uses = defaultdict(list)
    definitions = catalog()['definitions']
    for row in original_tables()['mappings']['achievement']['rows']:
        for aid in row[1:]:
            if aid is not None:
                for slot, (rid, _) in enumerate(definitions[str(aid)]['terms']):
                    uses[rid].append((row[0], slot))
    return uses


def _counter_changes(counters, submitted, old, new, source, target):
    requirements = catalog()['requirements']
    changes = {}
    for slot, (rid, goal) in enumerate(old['terms']):
        key = str(rid)
        if key not in counters:
            continue
        condition = requirements[key]
        kind = condition['eAchvReqType']
        if kind == 14:  # 共用的成就依赖由完成记录判定，不是门派计数。
            continue
        name = old['strAchvName']
        ambiguous = f'成就「{name}」的条件无法逐项对应，不能保留原进度。'
        if new is None:
            raise ValueError(ambiguous)
        if kind == 187:
            # 不同门派的冠、袍、腕、履在条件表中排列不同。
            try:
                fid = mapped_id('fashion', condition['iAchvReqParam1'], source, target)
            except ValueError as error:
                raise ValueError(ambiguous) from error
            matches = [other for other, _ in new['terms']
                       if requirements[str(other)]['iAchvReqParam1'] == fid]
            if len(matches) != 1:
                raise ValueError(ambiguous)
            dest = matches[0]
        else:
            if slot >= len(new['terms']):
                raise ValueError(ambiguous)
            dest, count = new['terms'][slot]
            target_kind = requirements[str(dest)]['eAchvReqType']
            # 雪衣、长生、万象的剧情与门派事件共用一次交任务记录。
            # 只按剧情行对应目标任务，不能再把同一次提交当成两段见闻。
            if kind == 6 and target_kind != 6 and len(_condition_uses()[rid]) > 1:
                continue
            if (count != goal or target_kind != kind
                    or kind != 6 and _condition_uses()[rid] != _condition_uses()[dest]):
                raise ValueError(ambiguous)
        # 不能把两边各自完成的一半见闻拼成可以领奖的完整见闻。
        if any(str(other) in counters and requirements[str(other)]['eAchvReqType'] != 14
               for other, _ in new['terms']):
            # 只有转回时由已交任务自动恢复的同一份剧情进度可以覆盖。
            if not (kind == 6 and counters[key] == counters[str(dest)] and str(dest) in submitted):
                raise ValueError(f'成就「{name}」在两个门派均有进度，不能合并计数。')
        changes[key] = str(dest)
    return changes


def prepare_honors(proposed, source_career, target_career):
    progress = proposed.achievements
    if source_career == target_career or not (progress or proposed.wardrobe_achievements):
        return
    titles = _title_changes(progress.get('titles', {}), source_career, target_career)
    done = completed(proposed)
    receipts = progress.get('experience_receipts', {})
    rewards = {int(key) for key in progress.get('mail', {})}
    rewards.update(aid for ids in receipts.values() for aid in ids)
    counters = progress.get('counters', {})
    submitted = quest_completion_counts(proposed) if counters else {}
    definitions = catalog()['definitions']
    achievements, conditions = {}, {}
    for row in original_tables()['mappings']['achievement']['rows']:
        old, new = row[source_career + 1], row[target_career + 1]
        if old is None:
            continue
        origin = definitions[str(old)]
        if counters:
            destination = definitions[str(new)] if new is not None else None
            conditions.update(_counter_changes(counters, submitted, origin, destination, source_career, target_career))
        if old not in done and old not in rewards:
            continue
        name = origin['strAchvName']
        if new is None:
            raise ValueError(f'目标门派没有对应的「{name}」成就，不能丢弃原记录。')
        if old not in done:
            raise ValueError(f'成就「{name}」有奖励记录但缺少完成记录，无法排除重复领奖。')
        if new in done or new in rewards:
            raise ValueError(f'成就「{name}」在目标门派已有完成或领奖记录，不能合并。')
        achievements[old] = new

    # 全部核对后再改提案。普通成就和邮件用字符串键，衣柜和引用用整数。
    if progress:
        for old, new in titles.items():
            progress['titles'][str(new)] = progress['titles'].pop(str(old))
        for slot, tid in enumerate(progress['selected_titles']):
            if tid in titles:
                progress['selected_titles'][slot] = titles[tid]
        for old, new in conditions.items():
            counters[new] = counters[old]
            if old not in submitted:
                del counters[old]
    for old, new in achievements.items():
        if old in proposed.wardrobe_achievements:
            proposed.wardrobe_achievements[new] = proposed.wardrobe_achievements.pop(old)
        else:
            progress['completed'][str(new)] = progress['completed'].pop(str(old))
        if progress and str(old) in progress['mail']:
            progress['mail'][str(new)] = progress['mail'].pop(str(old))
    for groups in (receipts, proposed.charm.get('pins', {})):
        for ids in groups.values():
            for pos, aid in enumerate(ids):
                if aid in achievements:
                    ids[pos] = achievements[aid]
