"""剧情快捷的原子脚本状态与原传送表派发；客户端展示仍走原任务生命周期。"""
from copy import deepcopy
from hashlib import sha256

CLIENT_CALLS = frozenset(('AddSelfTalkTime', 'AddNpcTalkTime', 'ShowChapterUI',
    'ShowReadText', 'NPCQuestTutorial', 'PlayFullScreenMovie', 'ShowNoviceGuideTip',
    'SetRecommendBtnTwickle', 'TalkToNpc', 'ShowGameInfo2', 'PlaySwfMovie',
    'PlayTutorial', 'DgnEventGuide'))


def programs(qid, phase):
    from native_story_quick import resources, stage_requests
    task = resources()['tasks'][str(qid)]
    def events(node, name):
        for key in (name+'Event', 'q_'+name+'Event'):
            if key in node['events']:
                yield from node['events'][key]['program']
    if phase == 'accept':
        yield from events(task, 'accept')
        if task['stages']:
            yield from events(task['stages'][0], 'accept')
    elif phase == 'complete':
        covered = set()
        for index, stage in enumerate(task['stages']):
            if index:
                yield from events(stage, 'accept')
            for request in stage_requests(task, stage):
                goal = next(row for row in task['objectives'] if int(row['attributes']['requestIndex']) == request)
                yield from events(goal, 'finish')
                covered.add(request)
            yield from events(stage, 'finish')
        for goal in task['objectives']:
            if int(goal['attributes']['requestIndex']) not in covered:
                yield from events(goal, 'finish')
        yield from events(task, 'finish')
        yield from events(task, 'commit')
    else:
        raise ValueError('未知剧情快捷脚本阶段')
    # 本地接取/提交事务分别承接原giveBuffs/BuffReward；追加以保持既有脚本索引。
    block = 'giveBuffs' if phase == 'accept' else 'BuffReward'
    if qid == 39610:
        # 神刀把灵犀写在提交奖励里。离线规则统一在任务期间生效。
        block = 'BuffReward' if phase == 'accept' else 'giveBuffs'
    for row in task['blocks'].get(block, []):
        if int(row['m_nBuffID']):
            yield dict(function='ActorAddBuff',arguments=[int(row['m_nBuffID']),int(row['m_nDuration'])])


def blockers(qid):
    from native_story_quick import resources
    from native_travel_catalog import tables
    from native_story_quick_buffs import supported
    from native_story_quick_scenes import supported as scene_supported
    task = resources()['tasks'][str(qid)]
    reasons = set()
    for phase in ('accept', 'complete'):
        for call in programs(qid, phase):
            fn, args = call['function'], call['arguments']
            if fn == 'ActorAddBuff':
                if not supported(args):
                    reasons.add(f'原Buff {args[0]} 的'+('默认期限未恢复' if args[1] <= 0 else '玩法消费者尚未完整接通'))
            elif fn == 'TransferActorEnterPlane':
                if not scene_supported(qid, args):
                    reasons.add(f'快捷进度进入原副本 {args[0]} 的场景消费者未接通')
            elif fn == 'TranferActor' and args[0] not in tables()[1]:
                reasons.add(f'原传送表缺少 {args[0]}')
            elif fn not in CLIENT_CALLS | {'SetPlotStatus', 'SetEventActived', 'AddGoods', 'TranferActor', 'TransferActorExitPlane'}:
                reasons.add('未接通原脚本 '+fn)
    from native_story_quick import counter_blockers
    reasons.update(counter_blockers(task))
    return tuple(sorted(reasons))


def transfer_token(qid, phase, index):
    return sha256(f'story-quick:{qid}:{phase}:{index}'.encode()).hexdigest()


def finish_quest_buffs(buffs, qid):
    finished = [key for key, row in buffs.items() if row['quest'] == qid and row['until'] is None]
    for key in finished:
        del buffs[key]
    return bool(finished)


def prepare(story, proposed, qid, phase, now):
    from native_purchase_store import Offer
    from native_story_quick_buffs import definition, record
    reasons = blockers(qid)
    if reasons:
        raise ValueError('；'.join(reasons))
    effects = proposed.story_quick.setdefault('effects', dict(applied=[], plots={}, events=[], transfers=[]))
    if any(row['quest'] == qid and row['phase'] == phase for row in effects['applied']):
        return []
    buff_changed = phase == 'complete' and finish_quest_buffs(effects.get('buffs', {}), qid)
    for index, call in enumerate(programs(qid, phase)):
        fn, args = call['function'], call['arguments']
        if fn == 'SetPlotStatus':
            effects['plots'][str(args[0])] = args[1]
        elif fn == 'SetEventActived':
            if args[0] not in effects['events']:
                effects['events'].append(args[0])
        elif fn == 'AddGoods':
            tid, count, bound = args
            offer = Offer(f'story.quick.script.{qid}.{phase}.{index}', tid, count, 'points', 0, int(bound))
            store = story.quick.mall.store
            from native_story_quick import deliver_reward
            deliver_reward(store, proposed, offer, source=f'quest.{qid}', now=now)
        elif fn in ('TranferActor', 'TransferActorEnterPlane', 'TransferActorExitPlane'):
            if fn == 'TransferActorEnterPlane' and story.quick.mall.store.state.travel['instance'] is not None:
                raise ValueError('请先离开当前副本再接取快捷剧情')
            if fn == 'TransferActorExitPlane' and qid in (19807, 19808):
                from native_story_quick_scenes import owner
                context = story.quick.mall.store.state.travel['instance']
                if context is not None and owner(context) != 19807:
                    raise ValueError('快捷剧情不能退出其它消费者持有的副本')
            effects['transfers'].append(dict(quest=qid, phase=phase, index=index,
                token=transfer_token(qid, phase, index)))
        elif fn == 'ActorAddBuff':
            group = definition(args[0])['group']
            story.quick_buffs.check_foreign(group,proposed,now)
            effects.setdefault('buffs',{})[str(group)] = record(qid,phase,index,args,now)
            buff_changed = True
        elif fn not in CLIENT_CALLS:
            raise ValueError('未接通原剧情脚本 '+fn)
    effects['applied'].append(dict(quest=qid, phase=phase, at=now))
    return story.quick_buffs.prepare(proposed,now) if buff_changed else []


def validate(effects):
    from native_story_quick import resources
    from native_story_quick_buffs import EARLY_REMOVAL, definition, record
    if (type(effects) is not dict or set(effects) not in
            ({'applied', 'plots', 'events', 'transfers'},{'applied', 'plots', 'events', 'transfers', 'buffs'})
            or type(effects['applied']) is not list or type(effects['plots']) is not dict
            or type(effects['events']) is not list or type(effects['transfers']) is not list):
        raise ValueError('剧情快捷脚本状态无效')
    seen = set(); plots = {}; events = []; transfers = []; buffs = {}
    for row in effects['applied']:
        if (type(row) is not dict or set(row) != {'quest', 'phase', 'at'}
                or type(row['quest']) is not int or str(row['quest']) not in resources()['tasks']
                or type(row['phase']) is not str or row['phase'] not in ('accept', 'complete')
                or type(row['at']) is not int or not 0 < row['at'] < 2**31):
            raise ValueError('剧情快捷脚本来源无效')
        identity = row['quest'], row['phase']
        if identity in seen or row['phase'] == 'complete' and (row['quest'], 'accept') not in seen:
            raise ValueError('剧情快捷脚本阶段重复或缺少接取')
        seen.add(identity)
        if row['phase'] == 'complete':
            finish_quest_buffs(buffs, row['quest'])
        for index, call in enumerate(programs(*identity)):
            fn, args = call['function'], call['arguments']
            if fn == 'SetPlotStatus':
                plots[str(args[0])] = args[1]
            elif fn == 'SetEventActived' and args[0] not in events:
                events.append(args[0])
            elif fn in ('TranferActor', 'TransferActorEnterPlane', 'TransferActorExitPlane'):
                transfers.append(dict(quest=row['quest'], phase=row['phase'], index=index,
                    token=transfer_token(*identity, index)))
            elif fn == 'ActorAddBuff':
                buffs[str(definition(args[0])['group'])] = record(*identity,index,args,row['at'])
    actual_buffs = effects.get('buffs',{})
    if type(actual_buffs) is not dict or actual_buffs.keys() != buffs.keys():
        raise ValueError('剧情快捷Buff来源或绝对截止与原脚本不符')
    for group, value in actual_buffs.items():
        expected = buffs[group]
        if (type(value) is not dict or set(value) not in (expected.keys(), expected.keys() | {'removed_at'})
                or any(type(value[key]) is not type(original) or value[key] != original
                       for key, original in expected.items())):
            raise ValueError('剧情快捷Buff来源或绝对截止与原脚本不符')
        if 'removed_at' in value and (value['buff'] not in EARLY_REMOVAL or type(value['removed_at']) is not int
                                     or value['removed_at'] < value['at']
                                     or value['until'] is not None and value['removed_at'] >= value['until']):
            raise ValueError('剧情快捷Buff解除记录与原效果不符')
    if (any(type(key) is not str or type(value) is not int for key, value in effects['plots'].items())
            or any(type(value) is not int for value in effects['events'])
            or effects['plots'] != plots or effects['events'] != events):
        raise ValueError('剧情快捷剧情/事件状态与原脚本不符')
    outstanding = effects['transfers']
    if (any(type(row) is not dict or set(row) != {'quest', 'phase', 'index', 'token'}
            or type(row['quest']) is not int or type(row['phase']) is not str
            or type(row['index']) is not int or type(row['token']) is not str
            or row not in transfers for row in outstanding)
            or len(outstanding) != len({row['token'] for row in outstanding})):
        raise ValueError('剧情快捷传送队列来源无效')


def plot_status(progress, plot_id):
    return progress.get('effects', {}).get('plots', {}).get(str(plot_id), 0)


def event_active(progress, event_id):
    return event_id in progress.get('effects', {}).get('events', ())


def publish(story, plan):
    from native_story_quick_buffs import Projection
    if type(plan) is Projection:
        return [*story.quick_buffs.install(plan),*poll(story)]
    return [*plan, *poll(story)]


def plot_packets(progress, extra_plots=None):
    import struct
    from skill_protocol import response
    values=dict(progress.get('effects', {}).get('plots', {}))
    if extra_plots is not None:values.update(extra_plots)
    return [response(0x4F6C, struct.pack('>ii', int(key), value))
            for key, value in sorted(values.items(), key=lambda row:int(row[0]))]


def poll(story):
    from native_purchase_store import transaction_lock
    from native_travel_catalog import tables, transfer_location
    from native_story_quick_scenes import enter, return_completed
    quick = story.quick
    store = quick.mall.store
    with transaction_lock(store):
        state = store.state
        if not state.story_quick or 'effects' not in state.story_quick:
            return []
        if state.story_quick['effects'].get('buffs') or story.quick_buffs.published is not None:
            packets = story.quick_buffs.sync()
            if packets:
                return packets
        from native_quick_events import combined_plots
        plots = tuple(sorted(combined_plots(state).items()))
        if quick.c.scene_ready and story.quick_effects_plots != plots:
            story.quick_effects_plots = plots
            packets = plot_packets(state.story_quick,combined_plots(state))
            if packets:
                return packets
        queue = state.story_quick['effects']['transfers']
        if not quick.c.scene_ready or state.travel['pending']:
            return []
        packets = return_completed(story)
        if packets or not queue:
            return packets
        head = queue[0]
        call = list(programs(head['quest'], head['phase']))[head['index']]
        fn, args = call['function'], call['arguments']
        token = head['token']
        context = state.travel['instance']
        if state.travel['history'].get(token) == 'complete' or fn == 'TransferActorExitPlane' and context is None:
            draft = deepcopy(state)
            draft.story_quick['effects']['transfers'].pop(0)
            store._commit(draft)
            return []
        if fn == 'TranferActor':
            if context is not None:
                return []
            return quick.c.travel.story_transfer(args[0], transfer_location(tables()[1][args[0]]), token=token)
        if fn == 'TransferActorEnterPlane':
            return enter(story, head, args)
        if context['plane_id'] != args[0]:
            raise ValueError('剧情快捷退出脚本与当前原副本不符')
        return quick.c.instances._leave(bytes.fromhex(token), token=token)
