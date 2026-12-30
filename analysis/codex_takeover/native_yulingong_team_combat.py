"""明确的本地GM战斗动作；共享资源行/HP/波次，逐成员沿现有业务结算。

hit/hurt是本地宿主伤害命令，不能当作原生技能、几何命中或敌人AI的证明。
调用方已围栏实际成员和所有Store，在同一journal内提交全部分离草稿。
"""
import native_yulingong as game
from native_dungeon_runtime import actor_id


def fail(draft, *, now):
    context = draft.travel['instance']
    context['phase'] = 'complete'
    challenge = context['yulingong']
    if 'wood' in challenge:
        challenge['wood']['phase'] = 'failed'
    if 'fire' in challenge:
        fire = challenge['fire']
        fire['phase'] = 'failed'
        if fire['started_at'] is None:
            fire['started_at'] = now
        fire['updated_at'] = now
    game.prepare_failure(draft, now=now)


def apply(drafts, source_index, command, *, now):
    contexts = [draft.travel['instance'] for draft in drafts]
    context = contexts[0]
    if context['phase'] != 'active':
        raise ValueError('羽林宫共享战斗尚未开始或已经结束')
    rows = game.battle_rows(context)
    operation = command['operation']
    if operation in ('hit', 'capture', 'wood_battle', 'fire') and drafts[source_index].powers[0][0] <= 0:
        raise ValueError('重伤成员不能操作羽林宫共享战斗')
    if operation in ('hit', 'capture', 'hurt'):
        if type(command['boss_id']) is not int:
            raise ValueError('羽林宫共享目标槽位须为整数')
        row = next((row for row in rows if row['boss_id'] == command['boss_id']), None)
        if row is None or row['wave'] != context['yulingong']['wave']:
            raise ValueError('羽林宫共享目标不在当前波次')
        target = actor_id(context['id'], row['boss_id'])
        if target in context['dead']:
            raise ValueError('羽林宫共享目标已经死亡')
        if operation == 'capture':
            if row['template_id'] not in game.WOOD_CAPTURE_TEMPLATES:
                raise ValueError('羽林宫捕捉对象不是树灵')
            for draft in drafts:
                game.prepare_death(draft, rows, target, root=341015, now=now)
                draft.travel['instance']['hp'][str(target)] = [0, row['max_hp']]
            return
        amount = command['amount']
        if type(amount) is not int or not 1 <= amount < 2**31:
            raise ValueError('羽林宫本地宿主伤害须为正整数')
        if operation == 'hurt':
            draft = drafts[source_index]
            hp, maximum = draft.powers[0]
            draft.powers[0] = (max(0, hp - amount), maximum)
            if all(draft.powers[0][0] == 0 for draft in drafts):
                for draft in drafts:
                    fail(draft, now=now)
            return
        if row['template_id'] in game.WOOD_CAPTURE_TEMPLATES:
            raise ValueError('树灵须沿本地捕捉命令扣环')
        current = context['hp'].get(str(target), [row['max_hp'], row['max_hp']])[0]
        remaining = max(0, current - amount)
        for draft in drafts:
            draft.travel['instance']['hp'][str(target)] = [remaining, row['max_hp']]
            if remaining == 0:
                game.prepare_death(draft, rows, target, now=now)
    elif operation == 'wood_battle':
        if context['yulingong'].get('wood', {}).get('phase') != 'capture':
            raise ValueError('羽林宫震木不在捕捉阶段')
        for current in contexts:
            current['yulingong']['wood']['phase'] = 'boss'
            current['yulingong']['wave'] = 1
    elif operation == 'fire':
        if 'fire' not in context['yulingong']:
            raise ValueError('羽林宫当前场景不是离火')
        from yulingong_fire import action
        for draft in drafts:
            action(draft, command['action'], now)
            game.prepare_victory(draft, rows, now=now)
            if draft.travel['instance']['phase'] == 'complete':
                game.prepare_failure(draft, now=now)
    elif operation == 'tick':
        for draft in drafts:
            current = draft.travel['instance']
            if 'fire' in current['yulingong']:
                from yulingong_fire import tick
                tick(draft, now)
            elif 'wood' in current['yulingong'] and now >= current['created'] + game.WOOD_BATTLE_SECONDS:
                current['yulingong']['wood']['phase'] = 'failed'
                current['phase'] = 'complete'
            if current['phase'] == 'complete':
                game.prepare_failure(draft, now=now)
    else:
        raise ValueError('未知羽林宫共享战斗操作')
