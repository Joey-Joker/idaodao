"""Recoverable offline GM level writes across role and inventory JSON files.

Caller holds the shared offline ownership lock. A durable intent precedes the
role write; completion and HP/MP alignment then commit in the inventory save.
"""
import copy,re
from native_role_store import load_roles,save_roles
from career_profiles import load_profiles
from progression_state import scaled_powers

def execute_level(mall,role,command,request_id,*,prepare=None,online=False):
    result=execute_level_store(mall.store,mall.catalog.policies,role,command,request_id,prepare=prepare,online=online)
    mall._restore()
    return result


def execute_level_store(store,policies,role,command,request_id,*,prepare=None,online=False):
    from gm_core import validate_command,backup_store
    validate_command(command,policies)
    if command['action']!='set_level' or not re.fullmatch('[0-9a-f]{32}',request_id):raise ValueError('无效等级命令')
    if role['actor_id']!=store.actor:raise ValueError('等级角色不匹配')
    path=store.path.parent/'offline_roles.json'
    from actor_experience_rewards import recover_store
    recover_store(store)
    roles=load_roles(path) or []
    current=next((r for r in roles if r['actor_id']==store.actor),None)
    if current is None:raise ValueError('角色不存在')
    old=store.state.gm_history.get(request_id)
    if old:
        if old['command']!=command:raise ValueError('请求编号已用于其他操作')
        result=dict(old['result'])
        if result.get('failed'):raise ValueError(result['message'])
        if not result.get('_pending_role_write'):return {k:v for k,v in result.items() if not k.startswith('_')},[]
    else:
        if len(store.state.gm_history)>=4096:raise ValueError('GM 操作记录已满')
        result={'message':f"等级已保存为{command['level']}，下次进入游戏生效",'level':command['level'],
                'previous_level':current['level'],'requires_relogin':True,'_pending_role_write':True}
    target=command['level']
    if current['level'] not in (result['previous_level'],target):
        result.update(_pending_role_write=False,failed=True,message='角色已被其他操作改级，本次请求已取消')
        proposed=copy.deepcopy(store.state);proposed.gm_history[request_id]={'command':copy.deepcopy(command),'result':result}
        store._commit(proposed);raise ValueError(result['message'])
    # Preflight target attributes/state/native encoders before journalling or
    # changing either file. The caller owns the same thread for this whole call.
    proposed=copy.deepcopy(store.state)
    proposed.actor_experience={}
    if prepare:profile=prepare(dict(current,level=target),proposed)
    else:
        from gm_online_level import align_identity
        import time
        align_identity(proposed,dict(current,level=target),now=int(time.time()))
        from native_growth_profile import compose_profile
        profile=compose_profile(load_profiles(target)[current['career']],proposed)
        proposed.powers=scaled_powers(proposed.powers,profile)
    store._validate(proposed)
    if not old:
        intent=copy.deepcopy(store.state)
        intent.gm_history[request_id]={'command':copy.deepcopy(command),'result':result}
        backup_store(store,request_id);store._commit(intent)
    if current['level']!=target:
        folder=store.path.parent/'gm_backups';folder.mkdir(exist_ok=True)
        backup=folder/f'roles_{store.actor}_{request_id}.json'
        if not backup.exists():
            import os
            with backup.open('xb') as stream:
                stream.write(path.read_bytes());stream.flush();os.fsync(stream.fileno())
        save_roles(path,[dict(r,level=target) if r['actor_id']==store.actor else r for r in roles])
    proposed.gm_history=copy.deepcopy(store.state.gm_history)
    result=dict(result,_pending_role_write=False)
    if online:result.update(message=f'在线等级已修改为{target}，属性已同步',requires_relogin=False)
    proposed.gm_history[request_id]['result']=result
    store._commit(proposed)
    return {k:v for k,v in result.items() if not k.startswith('_')},[]
