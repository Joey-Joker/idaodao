"""Pure proved Wudu entry conditions/actions, without timer or packet guesses.

Source: runtime_20261031_205835 advanced_skill_full SkillData QSStatements.
The fourth AddBuff argument is named sPersistTime by original XML action
schema, but its numerical time unit is intentionally not asserted here.
No active window, permanent buff, resource write or save operation is performed.
"""
from dataclasses import dataclass
from fractions import Fraction

FEIQUE = 17104001
FEIQUE_CHILDREN = frozenset((17104101,17104201,17104301))
FEIQUE_MARKER = 171041
FREE_COST_MARKER = 171502
QIANXING = 17111001
QIANXING_MARKER = 171110
QIANXING_CHILDREN = frozenset((17111101,17111201,17111301,17111401))
PASSIVES = frozenset((17131101,))


@dataclass(frozen=True)
class OriginalAddBuff:
    buff_id: int
    persist_time_argument: int
    add_layer: int = 1
    by_level: int = 0
    reset_time: int = 1
    dynamic_layer: str = 'None'
    source: str = 'EventSource'
    target: str = 'EventSource'

    def original_arguments(self):
        return (self.source,self.target,str(self.buff_id),str(self.persist_time_argument),
                str(self.add_layer),str(self.by_level),str(self.reset_time),self.dynamic_layer)


@dataclass(frozen=True)
class EntryPlan:
    accepted: bool
    error_message_id: int | None
    custom0_cost: Fraction
    add_buffs: tuple[OriginalAddBuff, ...]


def plan_feique_entry(current_custom0, maximum_custom0, active_buffs=()):
    """Retain exact native 50%-threshold, 0/0.5-max cost and action arguments.

    Fraction defers server integer-rounding semantics to the caller; it does
    not silently round odd resource maxima. Even the no-cost marker does not
    erase the separately authored unconditional50% NeedsCostExtra gate.
    """
    if type(current_custom0) is not int or type(maximum_custom0) is not int:
        raise ValueError('Custom0 values must be integers')
    if maximum_custom0<=0 or not 0<=current_custom0<=maximum_custom0:
        raise ValueError('Custom0 bounds')
    if current_custom0*2<maximum_custom0:
        return EntryPlan(False,25053,Fraction(0),())
    cost=Fraction(0) if FREE_COST_MARKER in active_buffs else Fraction(maximum_custom0,2)
    return EntryPlan(True,None,cost,(OriginalAddBuff(FEIQUE_MARKER,1000),OriginalAddBuff(1065,900)))


def child_status_permits(skill_id,active_buffs):
    """Only original NeedsStatus gates; never select/auto-cast a child."""
    if skill_id in FEIQUE_CHILDREN:
        return FEIQUE_MARKER in active_buffs
    if skill_id in QIANXING_CHILDREN:
        return QIANXING_MARKER in active_buffs
    raise ValueError('No independently proved status gate for this skill')


def original_active_role(skill_id):
    if skill_id in PASSIVES:
        return 'passive_not_active'
    if skill_id==FEIQUE:
        return 'script_entry_adds_buffs_no_direct_behavior'
    if skill_id==QIANXING:
        return 'effect_sound_silhouette_no_attack_animation'
    if skill_id in FEIQUE_CHILDREN|QIANXING_CHILDREN:
        return 'conditional_followup_request'
    raise ValueError('Unknown skill role')
