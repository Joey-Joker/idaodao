"""长生栖梧追击与格挡反击的原根LOCAL离线伤害分支白名单。"""
from native_player_combat_skills import CHANGSHENG_RUSH as RUSH, CHANGSHENG_GUARD as GUARD


def allowed(action, *, cast, facts):
    if not cast or facts is None or facts['root'] != facts['phase']:
        return False
    root = facts['root']
    if root == RUSH:
        return action in (
            dict(kind='allow_recast', skill=RUSH, preserve_initial_cooldown=True,
                 do_not_start_root_cd=True, charge_again=False, max_extra_uses=1,
                 source_root=RUSH),
            dict(kind='entry_branch', stage='qiwu', original_source_root=RUSH,
                 original_permission_required=True, source_root=RUSH),
        )
    if root == GUARD:
        return action in (
            dict(kind='allow_recast', skill=GUARD, preserve_initial_cooldown=True,
                 do_not_start_root_cd=True, charge_again=False, max_extra_uses=1,
                 source_root=GUARD),
            dict(kind='entry_branch', stage='guard_counter', original_source_root=GUARD,
                 original_permission_required=True, local_fallback_coefficient_root=RUSH,
                 radius_cm=500, require_fresh_owned_targets=True,
                 grant_hidden_permission=False, source_root=GUARD),
        )
    return False
