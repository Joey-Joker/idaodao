"""馥郁原技能的施放边界与自身动作事件；未闭合的命中/位移明确留待执行。"""
from functools import cache
import math

from native_fybattle_skill_resources import resources, effect_resources


def milliseconds(seconds):
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError('馥郁原动作时间无效')
    return round(seconds * 1000)


def cooldown(skill_id):
    source = resources()
    if skill_id not in source['roots']:
        return None
    row = source['rows'][str(skill_id)]
    # 原1B069CD为非子段入口绑定自身ID；不为隐藏段猜测别名。
    if row['original_fields']['m_eGroupType'] == 2:
        raise ValueError('馥郁入口意外变成隐藏连招段')
    return dict(id=skill_id, cd_id=skill_id, native_cd_ms=int(row['cdLength']),
        groups=[dict(id=g, duration_ms=int(ms), factor=factor)
            for g, ms, factor in zip(row['gcdGroups']['values'], row['gcdLengths']['values'],
                                    row['gcdFactors']['values'], strict=True)])


# 这些由客户端原Behavior执行表现；服务端的控制Buff单独在账本执行。
VISUAL_SETS = frozenset((
    'm_vecAnimationBehaviorSet', 'm_kStateAnimationSet', 'm_vecEffectBehaviorSet',
    'm_vecSoundBehaviorSet', 'm_vecSoundMoodBehaviorSet', 'm_kImpulseBeheaviorSet',
    'm_vecCurveBeheaviorSet', 'm_kResidueEffectBehaviorSet', 'm_kMotionBlurEffectBehaviorSet',
    'm_kDissolveEffectBehaviorSet', 'm_kReconstructEffectBehaviorSet', 'm_kTrailEffectBehaviorSet',
    'm_vecDisappearSet', 'm_vecCameraSet', 'm_vecShowAttackAreaSet',
    'm_vecChangeMorphemeStateSet', 'm_vecSkillCastActionSet', 'm_vecSkillCastNameSet',
    'm_vecPostFxSet', 'm_vecWeaponBehaviorSet', 'm_vecSwitchWeaponMountBehaviorSet',
    'm_vecEquipmentMountBehaviorSet', 'm_vecEquipmentAnimBehaviorSet',
    'm_vecPetInteractiveBehaviorSet', 'm_vecDirectionBehaviorSet',
    'm_vecFadeInEffectBehaviorSet', 'm_vecSkillHelpBehaviorSet', 'm_vecPopTalkBehaviorSet',
    'm_kDimmarkEffectSet', 'm_kKeyEventBehaviorSet', 'm_kSilhouetteBehaviorSet',
    'm_kChainEffectBehaviorSet', 'm_kShowUIBehaviorSet', 'm_kDynamicHpColorBehaviorSet',
    'm_kAssEffectBehaviorSet', 'm_kChangeTargetColorBehaviorSet', 'm_kHeaderInfoBehaviorSet',
    'm_kFlowingColorBehaviorSet', 'm_kFlowingWaterBehaviorSet', 'm_kMembraneBehaviorSet',
    'm_kCustomEffectBehaviorSet', 'm_kResetClothBehaviorSet', 'm_kOperaCameraBehaviorSet',
    'm_kExportCameraBehaviorSet', 'm_kShadowBehaviorSet', 'm_kWeatherBehaviorSet',
    'm_kDofBehaviorSet', 'm_kEnvTimeBehaviorSet', 'm_kClothEventBehaviorSet',
    'm_kFullScreenMotionBlurBehaviorSet', 'm_kFaceTearBehaviorSet', 'm_kBodyBloodBehaviorSet',
    'm_kTimeStretchBehaviorSet', 'm_kCastBarBehaviorSet', 'm_kWeaponStateBehaviorSet',
    'm_kBurnOutMatBehaviorSet', 'm_kIceStormBehaviorSet',
))
CONTROL_BUFFS = frozenset((1002, 1024, 141039))


@cache
def plan(skill_id):
    source = resources()
    row = source['rows'][str(skill_id)]
    reasons = []
    if row['original_fields']['m_eGroupType'] != 0 or row['subSkills']['values']:
        reasons.append('original_sequence_executor_pending')
    if row['selection']['method'] not in (2, 5) or row['selection']['cooperatorType']:
        reasons.append('owned_selected_target_executor_pending')
    for name, function in row['functions'].items():
        if name != 'NeedsStatusFunc' and function['frames']:
            reasons.append('original_callback_executor_pending:' + name)
        for frame in function['frames'] if name == 'NeedsStatusFunc' else ():
            if any(op['operation_name'] not in ('IsHaveBuff', 'Not', 'And', 'Or', 'None')
                   for op in frame['conditions']):
                reasons.append('original_condition_facts_pending')
            if any(op['operation_name'] not in ('BlockEvent', 'ErrorMsg') for op in frame['operations']):
                reasons.append('original_condition_operation_pending')
    events, duration = [], 0
    if not row['behaviorID']:
        reasons.append('original_behavior_dispatch_pending')
    else:
        action = effect_resources()['skill_behaviors'][str(row['behaviorID'])]
        for element in action['mBehaviorElements']:
            if element['mPuppetInfos'] or element['mAffectedInfos']:
                reasons.append('original_owned_unit_executor_pending')
            for info in element['mAttackerInfos']:
                duration = max(duration, milliseconds(info['m_fTime']))
                signatures = []
                for case in info['mBehaviorCases']:
                    current = []
                    for name, values in case['mBehaviorAtom'].items():
                        if not isinstance(values, list):
                            continue
                        enabled = [value for value in values if value['mEnable']]
                        if name in VISUAL_SETS or not enabled:
                            continue
                        if name == 'm_vecBuffBehaviorSet':
                            for value in enabled:
                                bid = value['m_nBuffID']
                                lifetime = milliseconds(value['m_fTime'])
                                if bid not in CONTROL_BUFFS or not lifetime:
                                    reasons.append('original_self_buff_executor_pending:' + str(bid))
                                current.append((milliseconds(value['m_fLeftTime']), bid, lifetime))
                        elif name == 'm_kAdjustDirBehaviorSet':
                            if any(value['mRefTarget'] != 6 or value['mRefAngle'] or value['mAdjustPitch']
                                   or value['mAdjustYaw'] for value in enabled):
                                reasons.append('original_direction_executor_pending')
                        elif name == 'm_kAdjustPosBehaviorSet':
                            # 两个原开关均关闭时没有跟随点或交互点位移。
                            if any(value['mAdjustToInteractPos'] or value['mAdjustToFollowPos']
                                   for value in enabled):
                                reasons.append('original_position_executor_pending')
                        else:
                            reasons.append('original_action_executor_pending:' + name)
                    signatures.append(tuple(current))
                # 不猜enSex枚举；仅接受各原case的服务端事件完全相同的动作。
                if not signatures or len(set(signatures)) != 1:
                    reasons.append('original_case_selection_pending')
                else:
                    events.extend(signatures[0])
    events = sorted(events)
    duration = max([duration, *(offset + lifetime for offset, _, lifetime in events)])
    return dict(skill_id=skill_id, ready=not reasons, reasons=sorted(set(reasons)),
        events=tuple(events), duration_ms=duration)


@cache
def ready_roots():
    return frozenset(sid for sid in resources()['roots'] if plan(sid)['ready'])
