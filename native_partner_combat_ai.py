"""原资源伤害候选的离线选招；不解释原生 AI 条件枚举。"""
import native_partner_summons as summons


def select_attack(entity, distance, now):
    groups = summons._attack_profiles().get(str(entity['npc_id']))
    if groups is None:
        return None
    # 直接伤害与已证实有伤害子技能的入口共用原组优先级。
    candidates = sorted((*groups[0], *groups[2]),
                        key=lambda row: row[:2], reverse=True)
    ready_at = {} if distance is None else entity.get('combat_skill_ready_at', {})
    for _, skill_id, minimum, reach, cooldown_ms in candidates:
        if (distance is None or minimum <= distance <= reach) and now >= ready_at.get(skill_id, 0):
            return skill_id, reach, cooldown_ms
    return None


def commit_attack(entity, profile, now):
    skill_id, _, cooldown_ms = profile
    entity.setdefault('combat_skill_ready_at', {})[skill_id] = now + cooldown_ms / 1000
