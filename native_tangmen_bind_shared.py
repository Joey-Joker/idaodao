"""困百骸七杀仅施术者对原非玩家目标增伤；旧共享接点不再发布或消费易伤。"""
from native_career_mechanic_state import selected_knack

KEY='tangmen_bind_vulnerability'
ROOT=14112001
GROUP=14112200
FACTOR=1.3


def own_damage_factor(profile,own,scope,target,generation,*,target_is_player,now):
    if (target_is_player is not False or not selected_knack(profile,GROUP)
        or tuple(own.get('scope',()))!=tuple(scope)):
        return 1.
    binding=own.get('statuses',{}).get('bind')
    if (binding and binding.get('qisha')is True and now<binding['until']
        and target==binding['target']and generation is not None
        and generation==binding['target_generation']):
        return FACTOR
    return 1.


def source_view(owner,e,now):
    return {}


def stage_cast(owner,e,facts,action,patches):
    return patches


def values(registry,target,now):
    # 已存在的共享快照也不能把“自身对其”扩成队友或通用受伤倍率。
    return {}
