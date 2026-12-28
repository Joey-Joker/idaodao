"""Commit prepared transfer inventory and recover the associated role identity."""
from copy import deepcopy
from dataclasses import replace

from build_create_role_probe import Reader
from native_item_lifetime import activate, epoch_seconds
from native_role_store import load_roles, save_roles, validate as validate_role


def validate(journal):
    if journal == {}:
        return
    if (type(journal) is not dict
            or set(journal) - {'training'} != {'before', 'after', 'pending', 'at', 'returning', 'equipment', 'fashion'}
            or type(journal['pending']) is not bool or type(journal['returning']) is not bool
            or type(journal['at']) is not int or epoch_seconds(journal['at']) == 0):
        raise ValueError('无效的转职存档记录')
    for identity in (journal['before'], journal['after']):
        if (type(identity) is not dict or set(identity) != {'career', 'model'}
                or type(identity['career']) is not int or not 0 <= identity['career'] < 14
                or type(identity['model']) is not str or len(identity['model']) > 2928):
            raise ValueError('无效的转职角色模型或门派')
        reader = Reader(bytes.fromhex(identity['model']))
        reader.model()
        reader.end()
    if journal['before']['career'] == journal['after']['career']:
        raise ValueError('转职前后门派相同')
    validate_origins(journal, journal['returning'])


def validate_origins(journal, returned):
    if 'training' in journal:
        from career_transfer_training import validate_training
        validate_training(journal['training'])
    if returned and (journal['equipment'] or journal['fashion'] or 'training' in journal):
        raise ValueError('回转后仍有旧门派来源记录')
    for field, limits in (('equipment', (64, 32, 32)), ('fashion', (31, 31))):
        rows = journal[field]
        if type(rows) is not list:
            raise ValueError('无效的转职来源记录')
        keys = set()
        for row in rows:
            if (type(row) is not list or len(row) != len(limits)
                    or any(type(n) is not int or not 0 < n < 2**bits for n, bits in zip(row, limits))
                    or row[-2] == row[-1] or row[0] in keys):
                raise ValueError('无效的转职来源记录')
            keys.add(row[0])


def commit_confirmed(store, role, command, now, base_profile_for):
    from career_transfer_honors import prepare_honors
    from career_transfer_rules import is_return, transfer_pills
    from career_transfer_skills import prepare_skills
    from career_transfer_story import prepare_story
    from native_career_description_wire import ids_for_sync
    from native_growth_profile import compose_profile
    from role_fashion_projection import _catalog, encode_role_avatar, project_role_appearance

    state = store.state
    if state.travel.get('pending') or state.travel.get('instance'):
        raise ValueError('请先完成传送并离开副本，再进行转职。')
    returning = is_return(state.career_transfer, command.career)
    pill = transfer_pills(state.items, command.career, returning, now)[0]
    definitions = {int(key): row for key, row in _catalog()['fashions'].items()}
    avatar = None

    def prepare(proposed, target):
        nonlocal avatar
        prepare_story(proposed, target, now)
        prepare_skills(proposed, role['career'], target['career'])
        prepare_honors(proposed, role['career'], target['career'])
        zp_slots = proposed.cultivation.get('zhenpai', {}).get('slots')
        if zp_slots:
            from native_zhenpai import base as zhenpai_base
            for pos_key, row in zp_slots.items():
                if int(pos_key) in (0, 1):
                    row['group'] = zhenpai_base(target['career'], int(pos_key), row['level'])['group']
        profile = compose_profile(base_profile_for(target), proposed, fashion_now=now)
        # 重登时也会校验当前诀要的同步数据，必须在扣丹前检查。
        try:
            ids_for_sync(profile)
        except ValueError as error:
            raise ValueError('目标门派的诀要未通过登录校验，已保留原门派和丹药。') from error
        avatar = encode_role_avatar(project_role_appearance(target, proposed, now=now))

    prepare_and_commit(store, role, command.career, command.model.hex(), pill.guid, definitions, prepare)
    return avatar


def prepare_and_commit(store, role, target_career, target_model, pill_guid, fashion_definitions, prepare_progress):
    """Commit one authorized, confirmed transfer under the existing role owner."""
    from career_transfer_rules import (
        is_return, ordinary_pill, prepare_equipment_wardrobe_and_longzhu, timing_issue, transfer_genders, transfer_model,
        transfer_pill_id,
    )
    from native_purchase_store import purchase_save_guard, transaction_lock

    with transaction_lock(store), purchase_save_guard:
        store.assert_current_save()
        before = {'career': role['career'], 'model': role['model']}
        after = {'career': target_career, 'model': target_model}
        if role['actor_id'] != store.actor or target_career == role['career']:
            raise ValueError('转职角色或目标门派错误')
        current = next((r for r in load_roles(store.path.parent / 'offline_roles.json') or []
                        if r['actor_id'] == store.actor), None)
        if current is None or {k: v for k, v in current.items() if k != 'last_login'} != {k: v for k, v in role.items() if k != 'last_login'}:
            raise ValueError('转职确认后角色资料已经更改，请重新登录')
        validate_role(dict(role, **after))
        prior = store.state.career_transfer
        dual = store.state.dual_career
        if dual and (dual['main'] != role['career'] or dual['active'] != role['career']):
            raise ValueError('请先切回主门派再转职。')
        now = epoch_seconds(store.wall_clock())
        if prior and (prior['pending'] or prior['after']['career'] != before['career']):
            raise ValueError('角色身份与上次转职记录不一致，请重新登录')
        if issue := timing_issue(store.state, now):
            raise ValueError(issue[1])
        if target_career not in transfer_genders():
            raise ValueError('不存在对应门派的转职规则')
        if type(pill_guid) is not int:
            raise ValueError('转职丹药实例无效')
        pill = next((item for item in store.state.items if item.guid == pill_guid), None)
        forward = transfer_pill_id(target_career, False)
        backward = transfer_pill_id(target_career, True)
        if not ordinary_pill(pill) or pill.template_id not in (forward, backward):
            raise ValueError('背包中没有对应的转职丹药')
        activate(pill, now)
        returning = is_return(prior, target_career)
        if pill.template_id != (backward if returning else forward):
            raise ValueError('回转需要使用对应的初心丹药' if returning else '回转目标必须是原门派')
        origins = None
        if returning:
            origins = dict(source=target_career, target=role['career'],
                           equipment={guid: (old, new) for guid, old, new in prior['equipment']},
                           fashion=dict(prior['fashion']))
        after['model'] = transfer_model(role, store.state, target_career, bytes.fromhex(target_model),
                                        prior['before'] if returning else None)
        if any(row['result'].get('_pending_role_write') for row in store.state.gm_history.values()):
            raise ValueError('角色仍有等级变更待恢复，请重新登录')

        proposed, provenance = prepare_equipment_wardrobe_and_longzhu(
            store.state, role['career'], target_career, fashion_definitions, returning=origins)
        from career_transfer_training import prepare_training
        training = prepare_training(proposed.children['children'], role['career'], target_career,
                                    undo=prior.get('training', ()) if returning else ())
        if dual:
            proposed.dual_career.update(main=target_career, active=target_career, learned=[], selected_at=0)
        prepare_progress(proposed, dict(role, **after))
        selected = [item for item in proposed.items if item.guid == pill_guid]
        if selected != [pill] or not ordinary_pill(selected[0]):
            raise ValueError('转职迁移时所选丹药已变动，未提交转职')
        proposed.items = [item if item.guid != pill_guid else replace(item, count=item.count - 1)
                          for item in proposed.items if item.guid != pill_guid or item.count > 1]
        proposed.career_transfer = dict(
            before=before, after=after, pending=True, at=now, returning=returning,
            equipment=[] if returning else [[guid, old, new] for guid, (old, new) in sorted(provenance['equipment'].items())],
            fashion=[] if returning else [list(row) for row in sorted(provenance['fashion'].items())])
        if training and not returning:
            proposed.career_transfer['training'] = training
        store._commit(proposed)
        return recover_store(store)


def recover_store(store):
    from native_purchase_store import purchase_save_guard, transaction_lock

    with transaction_lock(store), purchase_save_guard:
        journal = store.state.career_transfer
        if not journal or not journal['pending']:
            return None
        store.assert_current_save()
        path = store.path.parent / 'offline_roles.json'
        roles = load_roles(path) or []
        role = next((r for r in roles if r['actor_id'] == store.actor), None)
        if role is None:
            raise ValueError('找不到待恢复的转职角色')
        identity = {'career': role['career'], 'model': role['model']}
        if identity not in (journal['before'], journal['after']):
            raise ValueError('角色资料与待恢复的转职记录冲突')
        if identity != journal['after']:
            role.update(journal['after'])
            save_roles(path, roles)
        proposed = deepcopy(store.state)
        proposed.career_transfer['pending'] = False
        store._commit(proposed)
        return dict(journal['after'])
