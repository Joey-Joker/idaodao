"""奖励先在背包提交，再恢复角色等级文件和在线属性；不会重新发奖。"""
import copy
import hashlib
import re
import time
from functools import lru_cache

from native_role_store import load_roles, save_roles

KIND = 'experience_reward_v1'


@lru_cache(maxsize=2)
def recovery_policies(expanded):
    from role_appearance_store import item_policies as appearance_item_policies
    policies = appearance_item_policies()
    if expanded:
        from native_all_dungeon_rewards import item_policies
        return item_policies(policies)
    return dict(policies)


class ExperienceDeliveryError(RuntimeError):
    """奖励已提交，角色文件或在线同步等待恢复。"""


def journal_key(actor, source, token):
    return hashlib.sha256(f'{KIND}:{actor}:{source}:{token}'.encode()).hexdigest()[:32]


def validate_journals(state, actor):
    from gm_online_level import xp_thresholds
    from story_opening import reward_tokens
    from story_meditation_branch import reward_tokens as meditation_tokens
    from story_modern_entry import reward_tokens as modern_tokens
    from native_story_quick import reward_tokens as quick_tokens
    pending = 0
    for key, entry in state.gm_history.items():
        result, command = entry['result'], entry['command']
        if result.get('_kind') != KIND:
            continue
        if (set(command) != {'action', 'source', 'token'} or command['action'] != 'experience_reward'
                or command['source'] not in ('daily', 'weekly', 'welfare', 'world', 'story', 'achievement', 'shensi') or type(command['token']) is not str
                or re.fullmatch(r'[0-9a-f]{32}\.[0-9a-f]{64}', command['token']) is None):
            raise ValueError('升级奖励来源记录错误')
        if (set(result) != {'_kind', '_pending_role_write', 'previous_level', 'level', 'career'}
                or type(result['_pending_role_write']) is not bool
                or any(type(result[field]) is not int for field in ('previous_level', 'level', 'career'))
                or not 1 <= result['previous_level'] < result['level'] <= 200
                or (result['career'], result['level']) not in xp_thresholds()
                or key != journal_key(actor, command['source'], command['token'])):
            raise ValueError('升级恢复记录错误')
        if command['source'] == 'shensi':
            progress = {'history': state.travel['shensi_progress'].get('experience_history', {})}
        else:
            progress = {'daily': state.daily_calendar, 'weekly': state.weekly_calendar,
                        'welfare': state.welfare, 'world': state.world_experience,
                        'story': {'history': [*reward_tokens(state.story_opening),*meditation_tokens(state.story_opening),*modern_tokens(state.story_opening),*quick_tokens(state.story_quick)]},
                        'achievement': {'history': state.achievements.get('experience_receipts', {})}}[command['source']]
        if command['token'] not in progress['history']:
            raise ValueError('升级记录缺少对应奖励回执')
        if command['source'] == 'world' and progress['history'][command['token']] <= 0:
            raise ValueError('野怪升级缺少实际入账阅历')
        if command['source'] == 'shensi' and progress['history'][command['token']] <= 0:
            raise ValueError('神思之战升级缺少实际入账阅历')
        if result['_pending_role_write']:
            pending += 1
            if not state.actor_experience or state.actor_experience['level'] != result['level']:
                raise ValueError('待恢复的等级与已保存阅历不一致')
            if state.actor_experience['current'] >= xp_thresholds()[(result['career'], result['level'])]:
                raise ValueError('待恢复的升级余量超过目标等级阈值')
    if pending > 1:
        raise ValueError('同一角色存在多个未恢复的阅历升级')


def recover_store(store):
    pending = [(key, row) for key, row in store.state.gm_history.items()
               if row['result'].get('_kind') == KIND and row['result']['_pending_role_write']]
    if not pending:
        return None
    validate_journals(store.state, store.actor)
    key, row = pending[0]
    result = row['result']
    path = store.path.parent / 'offline_roles.json'
    roles = load_roles(path)
    role = next((r for r in roles if r['actor_id'] == store.actor), None) if roles is not None else None
    if role is None or role['career'] != result['career']:
        raise ValueError('升级恢复角色不存在或职业已改变')
    if role['level'] not in (result['previous_level'], result['level']):
        raise ValueError('角色等级与已提交升级冲突，不能覆盖其他改级')
    if role['level'] != result['level']:
        save_roles(path, [dict(r, level=result['level']) if r['actor_id'] == store.actor else r for r in roles])
    proposed = copy.deepcopy(store.state)
    proposed.gm_history[key]['result']['_pending_role_write'] = False
    store._commit(proposed)
    return dict(row['command'])


def recover_roles(root, roles, policies):
    from career_transfer_store import recover_store as recover_transfer
    from role_appearance_store import store_path
    from native_purchase_store import PurchaseStore
    for role in roles:
        path = store_path(root, role['actor_id'])
        if not path.exists():
            continue
        store = PurchaseStore(path, role['actor_id'], policies)
        transfer = recover_transfer(store)
        if transfer is not None:
            role.update(transfer)
        changed = recover_store(store) is not None
        from gm_levels import execute_level_store
        intents = [(key, row) for key, row in store.state.gm_history.items()
                   if row['command'].get('action') == 'set_level' and row['result'].get('_pending_role_write')]
        for key, row in intents:
            execute_level_store(store, policies, role, row['command'], key)
            changed = True
        if changed:
            saved = load_roles(store.path.parent / 'offline_roles.json')
            role['level'] = next(r['level'] for r in saved if r['actor_id'] == role['actor_id'])


def commit_reward_state(store, proposed, villa_state=None):
    if villa_state is None:
        store._commit(proposed)
        return
    from native_purchase_store import FamilySavePending, commit_family_saves

    try:
        commit_family_saves(store.path.parent, [(store, proposed)], villa_state=villa_state)
    except FamilySavePending as error:
        raise ExperienceDeliveryError('签到奖励和别业成长已登记，等待存档恢复：' + str(error)) from error


def commit_reward(mall, role, proposed, source, token, experience, *, villa_state=None):
    if proposed.actor_experience and proposed.actor_experience['level'] != role['level']:
        if experience is None:
            raise ValueError('当前入口未绑定角色升级服务，整份奖励未领取')
        if villa_state is not None:
            return experience.commit(proposed, source, token, villa_state=villa_state)
        return experience.commit(proposed, source, token)
    commit_reward_state(mall.store, proposed, villa_state)
    return []


class ExperienceRewards:
    def __init__(self, coordinator, emit):
        self.c, self.emit = coordinator, emit
        self.runtime_pending = False
        self.delivery = None
        self.next_poll = 0

    @property
    def pending(self):
        return self.runtime_pending or any(row['result'].get('_kind') == KIND and row['result']['_pending_role_write']
                                           for row in self.c.active[2].store.state.gm_history.values())

    def commit(self, proposed, source, token, *, villa_state=None):
        from native_level_projection import prepare
        import daily_calendar_state
        c = self.c
        mall, role = c.active[2], c.role
        if not c.scene_ready or proposed.travel.get('pending'):
            raise ValueError('请等待角色进入地图并完成传送后领取升级奖励')
        if self.pending or any(row['result'].get('_pending_role_write') for row in mall.store.state.gm_history.values()):
            raise ValueError('已有等级事务尚未恢复')
        if len(proposed.gm_history) >= 4096:
            raise ValueError('等级事务记录已满')
        saved = load_roles(mall.store.path.parent / 'offline_roles.json')
        current = next((r for r in saved if r['actor_id'] == mall.actor), None) if saved is not None else None
        if current is None or (current['career'], current['level']) != (role['career'], role['level']):
            raise ValueError('角色文件已发生等级或职业变化，整份奖励未领取')
        value = proposed.actor_experience
        target = dict(role, level=value['level'])
        daily_calendar_state.prepare(proposed, target['level'], mall.store.wall_clock(), c.calendar.daily.catalog)
        prepare(c, role, target, proposed, rescale=True, left_exp=value['current'])
        key = journal_key(mall.actor, source, token)
        proposed.gm_history[key] = dict(command=dict(action='experience_reward', source=source, token=token),
                                       result=dict(_kind=KIND, _pending_role_write=True,
                                                   previous_level=role['level'], level=target['level'], career=role['career']))
        commit_reward_state(mall.store, proposed, villa_state)
        self.runtime_pending = True
        self.delivery = dict(source=source, token=token)
        return self.recover(deliver=False)

    def recover(self, *, deliver=True):
        if not self.pending:
            return []
        c = self.c
        mall, role = c.active[2], c.role
        try:
            command = recover_store(mall.store)
            if command is not None:
                self.delivery = command
            self.runtime_pending = True
            saved = load_roles(mall.store.path.parent / 'offline_roles.json')
            target = next((r for r in saved if r['actor_id'] == mall.actor), None) if saved is not None else None
            if target is None or target['career'] != role['career']:
                raise ValueError('升级同步角色不存在或职业已改变')
            import actor_experience_state
            from native_level_projection import prepare, publish
            value = actor_experience_state.view(mall.store.state, target)
            previous = role
            if self.delivery is not None and mall.store.state.actor_experience:
                key = journal_key(mall.actor, self.delivery['source'], self.delivery['token'])
                result = mall.store.state.gm_history[key]['result']
                if result['level'] == target['level']:
                    previous = dict(role, level=result['previous_level'])
            prepared = prepare(c, previous, target, copy.deepcopy(mall.store.state), rescale=False, left_exp=value['current'])
            packets = publish(c, mall, role, prepared)
            packets.append(actor_experience_state.packet(mall.store.state, role))
            if deliver and self.delivery is not None:
                source, token = self.delivery['source'], self.delivery['token']
                state = mall.store.state
                if source == 'daily':
                    packets.extend(c.calendar.daily.responses(state.daily_calendar, state.daily_calendar['history'][token]))
                elif source == 'weekly':
                    packets.extend(c.calendar.weekly.responses(bytes.fromhex(state.weekly_calendar['history'][token]), state.weekly_calendar))
                elif source == 'welfare':
                    packets.extend(c.welfare.responses(bytes.fromhex(state.welfare['history'][token]), state.welfare))
                elif source in ('story', 'achievement'):
                    mall._restore()
                    packets.extend([*mall.snapshot_packets(), mall.money(), c.calendar.force_quick.snapshot(state)])
                else:
                    packets.extend(c.world_experience.responses(token))
            self.runtime_pending = False
            self.delivery = None
            self.emit('experience_level_synced', actor=mall.actor, level=role['level'], current=value['current'])
            return packets
        except (OSError, ValueError) as error:
            self.runtime_pending = True
            raise ExperienceDeliveryError('奖励已保存，升级同步等待恢复：' + str(error)) from error

    def poll(self):
        if time.monotonic() < self.next_poll:
            return []
        try:
            return self.recover()
        except ExperienceDeliveryError as error:
            self.next_poll = time.monotonic() + 1
            self.emit('experience_level_delivery_pending', actor=self.c.role['actor_id'], reason=str(error))
            return []
