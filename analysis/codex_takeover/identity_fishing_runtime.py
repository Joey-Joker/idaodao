"""Pure offline fishing session quotes from retained original resources.

POLICY is an explicitly local reconstruction, not recovered official server code.
Original AreaCfg membership substitutes for water raycast eligibility. Original
fish weights/costs/force parameters remain authoritative resource inputs. Caller
atomically saves activity, actual finish debit, fish weight, practice and scoped
receipt before publishing response. No processes, native calls, saves or grants
are performed here. The server supplies draw(), context and a fresh round nonce.
"""
import copy,json,math,re
from pathlib import Path
from identity_fishing_catalog import Catalog
from identity_fishing_regions import RegionCatalog,plane_eligible
import identity_fishing_protocol as wire
from identity_tools import rows as tool_rows

POLICY='offline-original-area-weighted-force-fishing-v1'
LOCAL_BITE_GUARANTEE_SECONDS=25
ACTIVE=frozenset(('waiting','bitten','pulling'))
PHASES=ACTIVE|{'completed','cancelled','timeout'}
NOT_IN_PROC=-196003
INVALID_STATUS=-196001
ALREADY_IN_PROC=-196002
HAS_FINISHED=-196006
FORCE_INVALID=-196014
# FishPolePanel.swf baseline shape width and its 50 ms timer.
PENGUIN_TRACK_WIDTH = 193
POLE_TICKS_PER_SECOND = 20

class FishingRuleError(ValueError):
    def __init__(self,reason,error=INVALID_STATUS):self.reason=reason;self.error=error;super().__init__(reason)

def _i(v,name,lo=0,hi=2**31-1):
    if type(v)is not int or not lo<=v<=hi:raise FishingRuleError('invalid_'+name)
    return v

def _resource_i(v,name,lo=0,hi=2**31-1):
    if type(v)is str and re.fullmatch('-?[0-9]+',v):v=int(v)
    return _i(v,name,lo,hi)

def initial_state():return dict(version=1,session={},completed=0,successes=0,total_weight=0)

def validate_state(value):
    if type(value)is not dict or set(value)!={'version','session','completed','successes','total_weight'}or type(value['version'])is not int or value['version']!=1:raise FishingRuleError('fishing_state_schema')
    for k in ('completed','successes','total_weight'):_i(value[k],k,hi=2**63-1)
    s=value['session']
    if type(s)is not dict or any(type(k)is not str for k in s):raise FishingRuleError('fishing_session_schema')
    if not s:return copy.deepcopy(value)
    allowed={'policy','phase','consumed','server_session','actor_id','scene_id','map_id','region_id','refresh_id','target','rod_id','bait_id','group_plane','plane_bypass','started_at','last_time','fish_id','fallback_fish_id','fish_weight','fallback_weight','success_ticket','take_bonus','upper_cost','bite_at','pull_deadline','pull_started_at','finished_at','force','local_probability','primary_success','caught_fish_id','caught_weight','actual_vitality_cost','cancel_reason','penguin_assist'}
    if set(s)-allowed:raise FishingRuleError('fishing_unknown_session_field')
    if s.get('policy')!=POLICY or s.get('phase')not in PHASES or type(s.get('consumed'))is not bool:raise FishingRuleError('fishing_session_policy_phase')
    if type(s.get('server_session'))is not str or re.fullmatch('[0-9a-f]{32}',s['server_session'])is None:raise FishingRuleError('fishing_server_session')
    for k in ('actor_id','map_id','region_id','refresh_id','fish_id','fallback_fish_id','fish_weight','fallback_weight','success_ticket','started_at','bite_at','pull_deadline','last_time','rod_id','bait_id','take_bonus','upper_cost'):
        _i(s.get(k),k,hi=2**64-1 if k=='actor_id'else 2**31-1)
    if not 0<=s['success_ticket']<100 or not s['started_at']<=s['bite_at']<s['pull_deadline'] or s['last_time']<s['started_at']:raise FishingRuleError('fishing_session_time_draw')
    if type(s.get('scene_id'))is not str or not 1<=len(s['scene_id'])<=128:raise FishingRuleError('fishing_scene_id')
    _i(s.get('group_plane'),'group_plane',-2**31)
    if type(s.get('plane_bypass'))is not bool:raise FishingRuleError('fishing_plane_bypass')
    if type(s.get('target'))is not list or len(s['target'])!=3 or any(type(v)not in(int,float)or not math.isfinite(v)or abs(v)>2**31-1 for v in s['target']):raise FishingRuleError('fishing_target')
    if value['successes']>value['completed']:raise FishingRuleError('fishing_count_invariant')
    if s['phase']=='pulling':_i(s.get('pull_started_at'),'pull_started_at',s['bite_at'],s['pull_deadline'])
    if 'penguin_assist' in s and type(s['penguin_assist']) is not bool:raise FishingRuleError('fishing_penguin_flag')
    if s['consumed']!=(s['phase']not in ACTIVE):raise FishingRuleError('fishing_consumed_phase')
    return copy.deepcopy(value)

def force_probability(row,force,bonus=0):
    """Named local formula over original integer percent parameters; no /10000.

    Within original force interval: maxTake - abs(delta)*decay. Outside: failTake.
    Original equipped-bait and active-refresh bonuses add, then clamp0..100.
    The official server's decay/bonus precedence is not claimed recovered.
    """
    _i(force,'force',0,100);_i(bonus,'take_bonus',0,1000)
    center=_resource_i(row['nStandardForce'],'standard_force',0,100);left=_resource_i(row['nLeftDev'],'left_dev');right=_resource_i(row['nRightDev'],'right_dev')
    maximum=_resource_i(row['nMaxTakeProb'],'maximum_take_probability',0,100);failure=_resource_i(row['nFailTakeProb'],'failed_take_probability',0,100)
    decay=_resource_i(row['nDecayRate'],'decay_rate')
    if center-left<=force<=center+right:base=maximum-abs(force-center)*decay
    else:base=failure
    return max(0,min(100,base+bonus))


def penguin_stop_force(row, offset):
    width = PENGUIN_TRACK_WIDTH
    ticks = int(row['nOnceCostTime']) * POLE_TICKS_PER_SECOND
    left = int(row['nStandardForce']) - int(row['nLeftDev'])
    # Pole.Update stops on the first tick strictly past the green zone's left edge plus the Lua offset.
    stop = ticks * (width * left + 100 * offset) // (100 * width) + 1
    return (200 * stop + ticks) // (2 * ticks)  # ActionScript Math.round for positive values.


class FishingRuntime:
    def __init__(self,draw,*,catalog=None,regions=None,products=None):
        if not callable(draw):raise ValueError('Authoritative server randbelow required')
        self.draw=draw;self.c=catalog or Catalog();self.g=regions or RegionCatalog()
        self.products=(products if products is not None else json.loads((Path(__file__).resolve().parent/'static/identity/fishing_products_catalog.json').read_text(encoding='utf-8'))['items'])
        for f in self.c.rows('Data.Table.Fish.FishTable','nFishId').values():
            p=self.products.get(f['nItemId'])
            if not p or p['kind']!='normal'or p['binding']not in(0,1,2)or p['acquisition_flags']!=int(p['binding']==2):raise ValueError('Original fish product/binding coverage')
        table=self.c.document['tables']['Data.Table.Fish.FishingBiteTable']
        def walk(n):
            yield n['attributes']
            for child in n['children']:yield from walk(child)
        curves={}
        for r in walk(table):
            if 'nSecond'in r:curves.setdefault(r['enumBiteAreaType'],{})[int(r['nSecond'])]=int(r['nBiteProb'])
        if len(curves)!=3 or any(v!=next(iter(curves.values()))for v in curves.values()):raise ValueError('Original water-type bite curves diverge; no biome default allowed')
        self.curve=next(iter(curves.values()))
        if set(self.curve)!=set(range(1,26))or any(not 0<=v<=100 for v in self.curve.values()):raise ValueError('Original integer bite curve bounds')
        basic=self.c.document['tables']['Data.Table.Fish.FishBasicTable']
        b=[r for r in walk(basic)if 'nBiteDelaySec'in r]
        if len(b)!=1:raise ValueError('Original FishBasic singleton')
        self.delay=int(b[0]['nBiteDelaySec']);self.wait=int(self.c.document['client_config']['FishingWaitTime'])
        if not 1<=self.delay<=self.wait==LOCAL_BITE_GUARANTEE_SECONDS:raise ValueError('Local bite scheduling policy/original seconds mismatch')
        self.bait_rows=self.c.rows('Data.Table.Fish.FishEquipTable','nItemId')

    def _draw(self,n):return _i(self.draw(n),'server_random_draw',0,n-1)
    def _fish(self,gid):return self.c.choose(gid,self._draw(sum(w for _,w in self.c.weighted_group(gid))))
    def _weight(self,fid):
        r=self.c.fish(fid);low,high=int(r['nMinWeight']),int(r['nMaxWeight'])
        if not 0<=low<=high<=2**31-1:raise FishingRuleError('original_fish_weight_bounds')
        return low+self._draw(high-low+1)if r['boolWeightRandom']=='TRUE'else low
    def bite_delay_for(self,bonus):
        """Local elapsed-second interpretation, using original equal3-biome curves.

        Basic nBiteDelaySec10 sets earliest attempt. At25sec the local policy
        guarantees a bite even though original configured last probability95.
        """
        _i(bonus,'bite_bonus',0,1000)
        for sec in range(self.delay,self.wait):
            if self._draw(100)<max(0,min(100,self.curve[sec]+bonus)):return sec
        return self.wait
    def _plan(self,before,after,packets=(),*,cost=0,grants=(),reason=None,primary_success=None):
        validate_state(after);s=after['session']
        return dict(policy=POLICY,expected_activity=copy.deepcopy(before),after=after,response=list(packets),vitality_cost=cost,
                    item_grants=list(grants),receipt_scope=s.get('server_session'),reason=reason,primary_success=primary_success,
                    practice_event='fishing_completed'if primary_success is not None else None)

    def _eligibility(self,s,context,now):
        if type(context)is not dict:raise FishingRuleError('trusted_fishing_context_required')
        if (context.get('actor_id'),context.get('scene_id'),context.get('map_id'))!=(s['actor_id'],s['scene_id'],s['map_id']):raise FishingRuleError('fishing_context_changed')
        if context.get('equipment_verified')is not True or context.get('rod_id')!=s['rod_id']or context.get('bait_id',0)!=s['bait_id']:raise FishingRuleError('fishing_tools_changed')
        if context.get('condition_verified')is not True:raise FishingRuleError('fishing_original_condition_not_verified')
        if not plane_eligible(s['group_plane'],context['plane'],bypass=s['plane_bypass']):raise FishingRuleError('fishing_plane_changed')
        if not self.g.contains(s['map_id'],s['region_id'],s['target']):raise FishingRuleError('fishing_original_area_mismatch')
        pos=context.get('position')
        if not isinstance(pos,(tuple,list))or len(pos)!=3 or any(type(x)not in (int,float)or not math.isfinite(x)for x in pos):raise FishingRuleError('fishing_actor_position')
        if math.hypot(pos[0]-s['target'][0],pos[1]-s['target'][1])>1450:raise FishingRuleError('fishing_original_cast_range')
        if now<s['last_time']:raise FishingRuleError('fishing_clock_rollback')

    def start(self,state,context,*,now,nonce,vitality):
        before=validate_state(state);_i(now,'epoch_seconds');_i(vitality,'vitality')
        if before['session']and now<before['session']['last_time']:raise FishingRuleError('fishing_clock_rollback')
        if before['session'].get('phase')in ACTIVE:raise FishingRuleError('fishing_already_active',ALREADY_IN_PROC)
        if type(nonce)is not str or re.fullmatch('[0-9a-f]{32}',nonce)is None or nonce==before['session'].get('server_session'):raise FishingRuleError('fresh_server_fishing_nonce_required')
        refresh=self.c.refresh(_i(context.get('refresh_id'),'refresh_id',1));mid=int(refresh['nMapId']);aid=_i(context.get('region_id'),'region_id',1)
        if aid not in [int(x)for x in refresh['RegionId'].split(';')]or context.get('map_id')!=mid:raise FishingRuleError('original_refresh_map_region')
        rod=_i(context.get('rod_id'),'rod_id',1);bait=_i(context.get('bait_id',0),'bait_id')
        if rod not in {tid for tid,row in tool_rows().items()if 4 in row['equipment']['positions']}:raise FishingRuleError('original_fishing_rod_required')
        # Omitted bait requirement is explicitly local zero-requirement policy;
        # its original schema default has not been independently recovered.
        required=int(refresh.get('nFishBaitId','0'))
        if required and bait!=required:raise FishingRuleError('original_required_bait_missing')
        if bait and bait not in self.bait_rows:raise FishingRuleError('original_bait_resource_missing')
        target=context.get('target')
        if not isinstance(target,(tuple,list))or len(target)!=3:raise FishingRuleError('original_fishing_target_required')
        s=dict(policy=POLICY,phase='waiting',consumed=False,server_session=nonce,actor_id=_i(context.get('actor_id'),'actor_id',1,2**64-1),
               scene_id=context.get('scene_id'),map_id=mid,region_id=aid,refresh_id=int(refresh['nId']),target=list(target),rod_id=rod,bait_id=bait,
               group_plane=context.get('group_plane'),plane_bypass=context.get('plane_bypass'),started_at=now,last_time=now)
        self._eligibility(s,context,now)
        fid=self._fish(int(refresh['nFishGroupId']));fish=self.c.fish(fid)
        upper=max(int(fish['nSuccHuoliCost']),int(fish['nFailHuoliCost']))
        if vitality<upper:raise FishingRuleError('fishing_vitality_upper_bound_lacking')
        bonus=int(refresh['nTakeProbInc'])+(int(self.bait_rows[bait]['nTakeProbInc'])if bait else 0)
        bite_second=self.bite_delay_for(int(refresh['nBiteProbInc']))
        fallback=self._fish(int(fish['nBackupFishGroup']))
        s.update(fish_id=fid,fallback_fish_id=fallback,fish_weight=self._weight(fid),fallback_weight=self._weight(fallback),success_ticket=self._draw(100),
                 take_bonus=bonus,upper_cost=upper,bite_at=now+bite_second,pull_deadline=now+bite_second+int(fish['nPullTime']))
        after=copy.deepcopy(before);after['session']=s
        return self._plan(before,after,[wire.start_notice()],reason='local_area_proxy_started')

    def poll(self,state,context,*,now):
        before=validate_state(state);s=before['session'];_i(now,'epoch_seconds')
        if s.get('phase')not in ACTIVE:return None
        try:self._eligibility(s,context,now)
        except FishingRuleError as e:
            if e.reason=='fishing_clock_rollback':raise
            same_scene=(context.get('actor_id'),context.get('scene_id'),context.get('map_id'))==(s['actor_id'],s['scene_id'],s['map_id'])
            return self.cancel(before,now=now,reason=e.reason,ack=same_scene)
        if now>s['pull_deadline']:
            after=copy.deepcopy(before);after['session'].update(phase='timeout',consumed=True,last_time=now)
            return self._plan(before,after,[wire.timeout_notice()],reason='original_pull_window_expired')
        if s['phase']=='waiting'and now>=s['bite_at']:
            after=copy.deepcopy(before);after['session'].update(phase='bitten',last_time=now)
            f=self.c.fish(s['fish_id']);packet=wire.bite_notice(1,s['fish_id'],s['bite_at'],int(f['nStandardForce']),int(f['nLeftDev']),int(f['nRightDev']),int(f['nPullTime']),int(f['nOnceCostTime']))
            return self._plan(before,after,[packet],reason='local_bite_schedule')
        return None

    def cancel(self,state,*,now,reason='cancelled',ack=True):
        before=validate_state(state);_i(now,'epoch_seconds')
        if before['session'].get('phase')not in ACTIVE:raise FishingRuleError('fishing_not_active',NOT_IN_PROC)
        if now<before['session']['last_time']:raise FishingRuleError('fishing_clock_rollback')
        after=copy.deepcopy(before);after['session'].update(phase='cancelled',consumed=True,last_time=now,cancel_reason=str(reason)[:128])
        return self._plan(before,after,[wire.result(0x6406,0)]if ack else [],reason=reason)

    def command(self,state,command,context,*,now,vitality,penguin_assist=False):
        before=validate_state(state);s=before['session'];_i(now,'epoch_seconds');_i(vitality,'vitality')
        if command.get('mid')==0x6405:return self.cancel(before,now=now)
        if s.get('phase')not in ACTIVE:raise FishingRuleError('fishing_not_active_or_finished',HAS_FINISHED if s.get('consumed')else NOT_IN_PROC)
        self._eligibility(s,context,now)
        if now>s['pull_deadline']:raise FishingRuleError('fishing_pull_window_expired',NOT_IN_PROC)
        after=copy.deepcopy(before);a=after['session']
        if command.get('mid')==0x6401:
            if command.get('action')!='pull_start'or s['phase']!='bitten':raise FishingRuleError('fishing_not_bitten',INVALID_STATUS)
            pull_time = int(self.c.fish(s['fish_id'])['nPullTime'])
            a.update(phase='pulling', pull_started_at=now, pull_deadline=now+pull_time, last_time=now)
            if penguin_assist:
                a['penguin_assist'] = True
            return self._plan(before,after,[wire.result(0x6402,0)],reason='pull_started')
        if command.get('mid')!=0x6403 or set(command)!={'mid','action','force'}or command['action']!='pull_finish':raise FishingRuleError('invalid_fishing_finish_request')
        if s['phase']!='pulling' or now<s['pull_started_at']:raise FishingRuleError('fishing_pull_not_started',INVALID_STATUS)
        if type(command['force'])is not int or not 0<=command['force']<=100:raise FishingRuleError('invalid_force',FORCE_INVALID)
        force=command['force'];f=self.c.fish(s['fish_id'])
        if s.get('penguin_assist') and now - s['pull_started_at'] >= int(f['nOnceCostTime']):
            frozen = penguin_stop_force(f, self.c.document['client_config']['PenguinFishDistanceOffset'])
            # DoFetchPole reflects the stored tick once the countdown passes the first sweep.
            if force == 100 - frozen:
                force = frozen
        prob=force_probability(f,force,s['take_bonus'])
        success=s['success_ticket']<prob;cost=int(f['nSuccHuoliCost'if success else'nFailHuoliCost'])
        if vitality<cost:raise FishingRuleError('fishing_finish_vitality_lacking')
        fid=s['fish_id']if success else s['fallback_fish_id'];weight=s['fish_weight']if success else s['fallback_weight'];caught=self.c.fish(fid)
        a.update(phase='completed',consumed=True,last_time=now,finished_at=now,force=force,local_probability=prob,primary_success=success,caught_fish_id=fid,caught_weight=weight,actual_vitality_cost=cost)
        after['completed']+=1;after['successes']+=int(success);after['total_weight']+=weight
        product=self.products[caught['nItemId']]
        grants=[dict(template_id=int(caught['nItemId']),amount=1,fish_weight=weight,flags=product['acquisition_flags'])]
        out=self._plan(before,after,[wire.result(0x6404,0),wire.reward_notice(0,fid,weight)],cost=cost,grants=grants,reason='completed',primary_success=success)
        out.update(reward_lilian=int(f['nRewardLilian'])if success else 0,visual_skill=97087 if success else 97088,charged_fish_id=s['fish_id'])
        return out
