"""Pure completion transaction after an authoritative fishing outcome is resolved.

This intentionally has no catch-probability, missing-area or cost-source default.
Those original server rules are not recovered. It never accepts a client success
boolean, a client fish ID or client weight. A supplied server resolver must check
the original force rule/RNG and produce a ResolvedCatch tied to this server session.
The parent commits returned state, vitality and inventory atomically; no file IO.
"""
from dataclasses import dataclass
import copy,struct
from native_items import NormalItem,item_wire
from identity_fishing_catalog import catalog

class UnsupportedFishingRules(ValueError):pass

@dataclass(frozen=True)
class ResolvedCatch:
    server_session:str
    success:bool
    fish_id:int|None
    weight:int
    rule_evidence:str

def fish_item_wire(template_id,guid,position,weight,*,flags=0,container=2,count=1):
    """392B0E0 normal+14 iWeight; common39 + normal20 = wire59.

    GeGoodsData2476120 copies normal bytes to runtime+78. Tooltip196C0AA
    reads runtime+8C. Weight is independent of normal bType/subtype.
    """
    if type(weight)is not int or not 0<=weight<=2**31-1:raise ValueError('Fishing item weight bounds')
    raw=item_wire(NormalItem(template_id,guid,count,position,container,flags,0))
    if len(raw)!=63:raise ValueError('Unexpected original normal item codec')
    return raw[:59]+struct.pack('>i',weight)

def quote_completion(session,command,*,actor_id,map_id,position,now,current_vitality,
                     contains_region,validate_conditions,validate_inventory,resolve,
                     cost_source,cost_rule_evidence,resource_catalog=None):
    """Strict original-data transaction contract, not yet a production activity.

    session is parent-created/persisted State.identity.activities['fishing'].
    contains_region(map_id,region_id,position) must use actual original geometry.
    resolve(session,command,fish_row) is server-only; no client verdict is passed.
    cost_source must explicitly select an audited original row source. The current
    audit cannot select per_fish vs basic automatically. No state/input mutation.
    """
    cat=resource_catalog or catalog()
    if set(command)!= {'mid','action','force'}:raise ValueError('Fishing completion contains non-wire outcome fields')
    if command.get('mid')!=0x6403 or command.get('action')!='pull_finish':raise ValueError('Not a fishing completion')
    if type(command.get('force'))is not int or not -2**31<=command['force']<2**31:raise ValueError('Native force scalar')
    if session.get('phase')!='pulling' or session.get('consumed') is not False:raise ValueError('Fishing session not active/already completed')
    if session['actor_id']!=actor_id or session['map_id']!=map_id:raise ValueError('Fishing session actor/map changed')
    if type(now)is not int or not session['bite_at']<=now<=session['pull_deadline']:raise ValueError('Fishing completion outside server window')
    refresh=cat.refresh(session['refresh_id'])
    if int(refresh['nMapId'])!=map_id or session['region_id']not in [int(v)for v in refresh['RegionId'].split(';')]:raise ValueError('Original fishing region mismatch')
    if not callable(contains_region) or not contains_region(map_id,session['region_id'],position):raise ValueError('Outside verified original fishing region')
    fish=cat.fish(session['fish_id']);group=cat.weighted_group(int(refresh['nFishGroupId']))
    if session['pull_deadline']!=session['bite_at']+int(fish['nPullTime']):raise ValueError('Fishing session does not use original pull window')
    if not session['bite_at']<=session['pull_started_at']<=now:raise ValueError('Fishing pull has not started')
    if not callable(validate_conditions)or not validate_conditions(copy.deepcopy(session),copy.deepcopy(refresh),now):raise ValueError('Original fishing condition not verified')
    if not callable(validate_inventory)or not validate_inventory(copy.deepcopy(session),copy.deepcopy(refresh)):raise ValueError('Fishing equipment/bait no longer valid')
    if session['fish_id']not in [i for i,w in group if w>0]:raise ValueError('Fish not in original fishing group')
    if cost_source not in ('per_fish','basic') or not isinstance(cost_rule_evidence,str)or not cost_rule_evidence.strip():raise UnsupportedFishingRules('Explicit cost precedence evidence required')
    if not callable(resolve):raise UnsupportedFishingRules('Original force/outcome resolver required')
    verdict=resolve(copy.deepcopy(session),copy.deepcopy(command),copy.deepcopy(fish))
    if not isinstance(verdict,ResolvedCatch)or verdict.server_session!=session['server_session']or type(verdict.success)is not bool or type(verdict.rule_evidence)is not str or not verdict.rule_evidence.strip():raise ValueError('Fishing authoritative verdict/session mismatch')
    reward=[]
    if verdict.fish_id is not None:
        if type(verdict.fish_id)is not int:raise ValueError('Fishing reward ID scalar')
        allowed={session['fish_id']}if verdict.success else {i for i,w in cat.weighted_group(int(fish['nBackupFishGroup'])) if w>0}
        if verdict.fish_id not in allowed:raise ValueError('Unconfigured fishing reward')
        caught=cat.fish(verdict.fish_id)
        if type(verdict.weight)is not int or not int(caught['nMinWeight'])<=verdict.weight<=int(caught['nMaxWeight']):raise ValueError('Fishing reward weight')
        reward=[dict(fish_id=verdict.fish_id,template_id=int(caught['nItemId']),count=1,weight=verdict.weight)]
    elif verdict.success or verdict.weight!=0:raise ValueError('Missing successful fishing reward')
    cost=cat.costs(session['fish_id'])[cost_source]['success'if verdict.success else 'failure']
    if type(current_vitality)is not int or cost<0 or current_vitality<cost:raise ValueError('Insufficient fishing vitality')
    after=copy.deepcopy(session);after.update(phase='completed',consumed=True,finished_at=now)
    return dict(activity='fishing',after=after,vitality_cost=cost,item_grants=reward,
                reward_lilian=int(fish['nRewardLilian'])if verdict.success else 0,
                provenance=dict(cost_source=cost_source,cost_rule_evidence=cost_rule_evidence,outcome_rule_evidence=verdict.rule_evidence))
