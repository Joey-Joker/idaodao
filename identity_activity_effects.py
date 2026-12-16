"""Exact activity attributes already consumed by authoritative local adapters.

This list authorizes no new gameplay or rewards. C63 carries original enum
indices; each listed adapter already reads them. Unknown effects stay blocked.
"""
import copy
from identity_catalog import IdentityCatalog,identity_id

_DEFINITIONS={
 'ITAE_SELF_PROPATATION':dict(index=30,consumer='NativePets.Propagation / original2FAD110 learned capability',formula='actual hunter26level1 enables original own male/female propagation; original C63[30] value1',native='2B77EDF capability30; original Talent6085 and PetPropagationTable73; settlement explicit user local genetics'),
 'ITAE_HUNTING_ERCHONG':dict(index=42,consumer='HuntingDetection / native2379FC0 learned capability2FAD110',formula='original learned identity7/talent17/level1 enables Radar animals runtime types0/2/3; C63 stays original0',native='2FAD110 reads capability index42 learned tuple; original1113 state Radar/Param5000; no fake attribute bit'),
 'ITAE_HUNTING_MUMING':dict(index=43,consumer='HuntingDetection original Radar / native2379FC0 learned capability2FAD110',formula='original learned identity7/talent30/level1 enables Radar runtime type1; C63 stays original0',native='2FAD110 reads capability index43 learned tuple; original1113 Radar, not Radar_All'),
 'ITAE_ARCHER_ATK':dict(index=14,consumer='NativeHunting.quote / identity_hunting_talent_policy.calculate_approved',formula='original flat HP points scaled by existing server charge',native='original利刃50/100/200/400/600points; C63[14]; explicit local charge placement'),
 'ITAE_ARCHER_CRIT':dict(index=25,consumer='NativeHunting.quote / identity_hunting_talent_policy.calculate_approved',formula='original4..20percentage points; frozen server shot roll; user-selected150% base',native='original精准4/8/12/16/20percent; C63[25]; original critical arithmetic not recovered'),
 'ITAE_ARCHER_CRIT_ATK':dict(index=26,consumer='NativeHunting.quote / identity_hunting_talent_policy.calculate_approved',formula='original6..30 added to user-selected150 as explicit local percentage points',native='original会心6/12/18/24/30percent; C63[26]; additive composition explicitly user selected'),
 'ITAE_TRAP_RANGE':dict(index=5,consumer='identity_hunting_capture.place',formula='original nEffectRange + C63[5] in centimetres',native='22E86F0 C63 copy; original talent引诱 says0.1m/value10'),
 'ITAE_TRAP_DURATION':dict(index=9,consumer='identity_hunting_capture.place',formula='original nEffectTimeSec + C63[9]',native='22E86F0 C63 copy; original诱猎 says3minutes/value180'),
 'ITAE_ANIMAL_TRAP_COUNT':dict(index=27,consumer='identity_hunting_capture.place',formula='min(5,2+C63[27]); original attr cap3',native='22E86F0 C63 copy; original围捕 adds1trap'),
 'ITAE_TRAP_RATE_BEAST':dict(index=6,consumer='identity_hunting_capture.poll',formula='AT_RUNNING original capture percentage + C63[6], clamped0..100',native='22E86F0 C63 copy; original谋猎 adds5percentage points'),
 'ITAE_PET_COUNT':dict(index=32,consumer='identity_hunting_pet_catalog.capacity / NativePets.capability and adoption',formula='original level pet_num_max + C63[32]',native='2B78B13 ->18E9BB0 +88;2B78BAD adds level resource+18'),
 'ITAE_XING_SHANG_SYS_MONEY_LIMIT':dict(index=92,consumer='identity_merchant.bonus / buy',formula='existing explicit LOCAL base budget * (100+C63[92])//100',native='22E86F0 C63 copy; original一掷千金 says10percent/value10'),
}
SUPPORTED_ACTIVITY_ATTRS=frozenset(_DEFINITIONS)

def definitions():return copy.deepcopy(_DEFINITIONS)

def require_supported(effect,*,catalog=None):
    """Validate exact original valid talent row and its integer ADD attribute.

    Core's ordinary prerequisite/cost/strict SkillData preparation remains
    mandatory. This function does not learn, grant, charge or bypass those gates.
    """
    if type(effect)is not dict or effect.get('type')not in SUPPORTED_ACTIVITY_ATTRS:raise ValueError('activity attribute has no supported authoritative consumer')
    original=effect.get('original');kind=effect['type'];c=catalog or IdentityCatalog()
    if type(original)is not dict:raise ValueError('original activity talent required')
    try:key=(identity_id(original['enIdentityType']),int(original['iTalentID']),int(original['iTalentLevel']))
    except(KeyError,TypeError,ValueError)as error:raise ValueError('activity original talent identity')from error
    if c.talent(*key)!=original or original.get('m_bIsValid','0')not in('1','TRUE'):raise ValueError('activity original talent differs or is disabled')
    definition=_DEFINITIONS[kind];rule=c.attribute_rules[kind]
    if c.attribute_indices[kind]!=definition['index']or rule.get('enCalType','IACT_ADD')!='IACT_ADD':raise ValueError('activity original C63 index/calculation changed')
    slots=[i for i in(1,2)if original.get('enAttrEffect'+str(i))==kind]
    if not slots:raise ValueError('activity attribute absent in original talent')
    try:
        values=[int(original.get('iAttrEffect'+str(i)+'Param1',0))for i in slots]
        low,high=int(rule['iLowerBound']),int(rule['iUpperBound'])
    except(ValueError,KeyError)as error:raise ValueError('activity fractional or missing value/rule')from error
    if any(not 0<=value<=high for value in values)or low!=0:raise ValueError('activity original integer bounds changed')
    source={}
    if kind=='ITAE_SELF_PROPATATION':
        if key!=(7,26,1)or int(original['iID'])!=6085 or values!=[1]:raise ValueError('pet breeding exact original learned capability required')
        source={'capability_source':'original-self-pet-propagation-30','c63_override':False}
    if kind in('ITAE_ARCHER_ATK','ITAE_ARCHER_CRIT','ITAE_ARCHER_CRIT_ATK'):
        from identity_hunting_talent_policy import require_original_effect
        source=require_original_effect(effect)
    if kind in('ITAE_HUNTING_ERCHONG','ITAE_HUNTING_MUMING'):
        from native_identity_hunting_detection import definition as radar_definition
        capability=radar_definition()['capability_index'][str(definition['index'])]
        if key!=(capability['identity_id'],capability['talent_id'],capability['required_level'])or int(original['iID'])!=capability['original_row_id']or values!=[0]:raise ValueError('radar exact original learned capability required')
        source={'capability_source':'original-hunter-radar-evidence-catalog-v2','c63_override':False}
    return dict(type=kind,talent_key=list(key),values=values,**copy.deepcopy(definition),**source)
