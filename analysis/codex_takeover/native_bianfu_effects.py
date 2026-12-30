"""Pure, JSON-reviewable Wudu support intents under approved local policy.

No registry selection, socket dispatch, mutation, timers, process access or
Store. The existing scene owner resolves eligible enemies, validates its own
position/immunity/generation, commits once, then installs these effects.
Numeric origin and locally reconstructed links remain distinct in policy().
"""
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math

POLICY='human-approved-description-bianfu-local-effects-v1'
CONTROL_RADIUS_CM=500
CONTROL_SECONDS=2
QISHA_SECONDS=5
QISHA_SPEED_MULTIPLIER=1.5
# 七杀19005200对自身施放17103201，原子技能选区为2000厘米。
QISHA_THREAT_RADIUS_CM=2000
QISHA_THREAT_MULTIPLIER=.5
QISHA_SPEED_BUFF=171214
POJUN_RECOVERY_BUFF=171091
POJUN_INTERVAL_SECONDS=1
POJUN_SPEND_PERCENT=2
SOURCE='static/advanced_skills/wudu_full_domain_audit.json'


@lru_cache(maxsize=1)
def source_material():
    path=Path(__file__).resolve().parent/SOURCE
    raw=path.read_bytes();data=json.loads(raw)
    rows={r['id']:r for r in data['actual_buff_rows']}
    speed=rows[QISHA_SPEED_BUFF];recovery=rows[POJUN_RECOVERY_BUFF]
    operations=[op for frame in speed['functions']['PersistFunc']['frames']
                for op in frame['operations']]
    found=any(op['operation_name']=='ModifyProperty'and
              [a['value']for a in op['arguments']]==['SpeedWalk','Mul','0.5']
              for op in operations)
    if not found or speed['description']!='提高移动速度50%' or '每秒'not in recovery['description']:
        raise ValueError('Original Bianfu speed/recovery material changed')
    return dict(path=SOURCE,sha256=hashlib.sha256(raw).hexdigest(),
                speed_buff=copy.deepcopy(speed),recovery_buff=copy.deepcopy(recovery))


def policy():
    src=source_material()
    return dict(id=POLICY,authorization='Human explicitly approved missing parameters from existing offline rules',
        contract_precedence='Current visible KnackCfgTable51004 spend/heal description; conflicting decorator-tail pull description retained as difference',
        original=dict(shield_buff=171090,shield_seconds=15,shield_damage_per_resource=.7,
            qisha_speed_buff=QISHA_SPEED_BUFF,qisha_speed_percentage=50,qisha_threat_radius_cm=QISHA_THREAT_RADIUS_CM,
            qisha_speed_operation=['SpeedWalk','Mul','0.5'],
            pojun_recovery_buff=POJUN_RECOVERY_BUFF,pojun_text_interval_seconds=1,
            per_spent_pool_percentage=10,per_threshold_hp_percentage=2),
        local=dict(control_radius_cm=CONTROL_RADIUS_CM,control_seconds=CONTROL_SECONDS,
            control_rule='Reuse existing offline CONTROL duration; no original knockdown/knockup animation ID claimed',
            qisha_source_to_speed_buff='Local relationship to captured native171214',
            qisha_speed_seconds=QISHA_SECONDS,qisha_threat_multiplier=QISHA_THREAT_MULTIPLIER,
            threat_rule='Multiply existing threat by0.5 once; single eligible player remains the target, no fabricated alternate target',
            pojun_spend_percent_of_opening_maximum_per_tick=POJUN_SPEND_PERCENT,
            pojun_minimum_positive_spend=1,pojun_schedule='One tick at most per poll, next due=accepted quote time+1s; missed ticks discarded',
            pojun_heal_counter='Explicit periodic drain only; unrelated skill spends and incoming shield debits are not counted',
            hp_rounding='floor(maxHP*2/100) per completed10% threshold, cap at maximum; never revive HP0'),
        native_control_animation_verified=False,sources=[dict(path=src['path'],sha256=src['sha256']),
            dict(path='static/skills/description_lua_audit.json',kind='visible base skill contract'),
            dict(path='static/knack/catalog.json',kind='visible selected variant contract'),
            dict(path='native_entry_effects.py',kind='existing offline two-second CONTROL duration')])


def _time(value):
    if type(value)not in(int,float)or not math.isfinite(value)or value<0:
        raise ValueError('Finite nonnegative effect quote time required')
    return value


def effects_for_transition(transition):
    """Return pure intents. None of these dictionaries picks client targets.

    Native Buff intent IDs are retained resources, not fabricated knockdown
    markers. Owner must append/add/remove those through its existing Buff
    ledger to handle profile, scene, expiration and failure atomically.
    """
    from native_wudu_bianfu import ENTRY,CANCEL,QISHA,POJUN
    now=_time(transition.at)
    scope=transition.after.scope or transition.before.scope or transition.key[0]
    if not isinstance(scope,tuple)or len(scope)!=4:
        raise ValueError('Transition has no exact owned scope')
    actor=scope[0];controls=[];buffs=[];speed=[];threat=[];removals=[]
    source_material() # Validate the exact captured IDs before returning wire intents.
    if transition.kind=='open'and transition.after.variant==QISHA:
        until=now+QISHA_SECONDS
        buffs.append(dict(target=actor,buff=QISHA_SPEED_BUFF,source=actor,source_skill=ENTRY,
            lifetime_ms=QISHA_SECONDS*1000,until=until,relationship='local-approved',native_id_proved=True))
        speed.append(dict(actor=actor,source_skill=ENTRY,buff=QISHA_SPEED_BUFF,
            multiplier=QISHA_SPEED_MULTIPLIER,until=until,scope=list(scope)))
        threat.append(dict(actor=actor,source_skill=ENTRY,radius_cm=QISHA_THREAT_RADIUS_CM,
            multiplier=QISHA_THREAT_MULTIPLIER,one_shot=True,scope=list(scope)))
    elif transition.kind=='open'and transition.after.variant==POJUN:
        buffs.append(dict(target=actor,buff=POJUN_RECOVERY_BUFF,source=actor,source_skill=ENTRY,
            lifetime_ms=15000,until=transition.after.until,relationship='local-approved',native_id_proved=True))
    if transition.control:
        if transition.control not in('knockdown','knockup'):
            raise ValueError('Unproved control intent kind')
        controls.append(dict(actor=actor,source_skill=CANCEL if transition.control=='knockdown'else ENTRY,
            kind=transition.control,radius_cm=CONTROL_RADIUS_CM,seconds=CONTROL_SECONDS,
            until=now+CONTROL_SECONDS,scope=list(scope),
            action_lock=True,npc_stop=True,native_control_buff=None,native_animation_verified=False))
    if transition.before.instance and not transition.after.instance and transition.before.variant==POJUN:
        removals.append(dict(target=actor,buff=POJUN_RECOVERY_BUFF,source_skill=ENTRY,scope=list(scope)))
    bundle=dict(policy=POLICY,scope=list(scope),at=now,native_buffs=buffs,remove_native_buffs=removals,
                speed=speed,remove_speed=[],threat=threat,controls=controls)
    if transition.kind in('scene_changed','role_changed','dead','knack_changed','logout'):
        cleanup=cleanup_effects(scope,now,transition.kind)
        bundle['remove_native_buffs']=cleanup['remove_native_buffs']
        bundle['remove_speed']=cleanup['remove_speed']
    return bundle


def cleanup_effects(scope,now,reason):
    """Clear owned support sources even after the golden shield was cancelled.

    The independent five-second speed Buff may still exist when the shield
    itself has already closed. Caller filters its own ledger by source and
    removes only matching instances; no foreign Buff deletion is authorized.
    """
    from native_wudu_bianfu import ENTRY
    now=_time(now)
    if not isinstance(scope,tuple)or len(scope)!=4 or type(scope[0])is not int or scope[0]<=0:
        raise ValueError('Exact owned cleanup scope required')
    if reason not in('scene_changed','role_changed','dead','knack_changed','logout'):
        raise ValueError('Exact support cleanup cause required')
    actor=scope[0]
    return dict(policy=POLICY,scope=list(scope),at=now,native_buffs=[],
        remove_native_buffs=[dict(target=actor,buff=buff,source_skill=ENTRY,scope=list(scope),owned_only=True)
                             for buff in(QISHA_SPEED_BUFF,POJUN_RECOVERY_BUFF)],
        speed=[],remove_speed=[dict(actor=actor,source_skill=ENTRY,buff=QISHA_SPEED_BUFF,scope=list(scope))],
        threat=[],controls=[])
