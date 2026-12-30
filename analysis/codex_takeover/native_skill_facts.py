"""Fresh scene-scoped terrain proof and explicit mainquest readiness grant.

Queries owned native terrain; never treats a wire endpoint as arrival. The
readiness11007 is an offline compensation, not quest completion. Scene-only
ledger changes are serialized on the same socket owner as accepted skills.
"""
import math,os
GROUND_TOLERANCE=60


def _same_ground_position(sample,reference):
    return (sample['position'][3]==reference['position'][3]
            and math.dist(sample['physical_position'],reference['physical_position'])<=40)


class SkillFacts:
    def __init__(self,c,terrain,emit,*,clock):
        self.c=c;self.terrain=terrain;self.emit=emit;self.clock=clock
        self.pending=None;self.proof=None;self.next_at=0.
        self.cloud_body_request=None
    def _entry_scope(self,active):
        instance=active['instance']
        if instance:
            world=self.c.world_mobs
            if world is not None and world.active():instance=0
        return active['actor'],active['map_id'],active['scene'],instance
    def grounded(self,scope,sample):
        p=self.proof
        return bool(p and p['scope']==scope and 0<=self.clock()-p['at']<=1.5 and p['grounded']
                    and _same_ground_position(sample,p['sample']))
    def height(self,scope,sample):
        p=self.proof
        if(p and p['scope']==scope and 0<=self.clock()-p['at']<=1.5
           and _same_ground_position(sample,p['sample'])):
            return max(0.,sample['physical_position'][2]-p['ground_z'])
        return None
    def _cancel_ground_query(self):
        job, self.pending = self.pending, None
        self.terrain.cancel_height(job['ticket'])
    def _cloud_body_facts(self,scope,action):
        if action is not None:
            facts=action.observation.facts()
            values=facts['values'] if facts['available'] else {}
            return values.get('original_native_is_air'),values.get('native_height')
        sample=self.terrain.player_sample(scope[2],scope[0],scope[1])
        from native_air_fact import project
        height=None if sample is None else self.height(scope,sample)
        return project(dict(scope=scope),sample).get('original_native_is_air'),height
    def defer_cloud_body(self,inner):
        from native_zhenwu_mechanics import CLOUD_BODY_ROOTS
        from native_shendao_mechanics import CLOUD_BODY_ROOTS as SHENDAO_CLOUD_BODY_ROOTS
        from native_taibai_mechanics import AIR_HEIGHT_LIMITS_CM as TAIBAI_HEIGHTS
        from native_gaibang_mechanics import ZHUIFENG
        spell=int.from_bytes(inner[32:36],'big')
        if spell not in CLOUD_BODY_ROOTS|SHENDAO_CLOUD_BODY_ROOTS|TAIBAI_HEIGHTS.keys()|{12107001,ZHUIFENG}:return None
        active=self.c.power4_scope()
        if active is None or int.from_bytes(inner[16:24],'big')!=active['actor']:return None
        entry=self.c.active[0].entry_skills
        if (entry is None or entry.profile.get('_description_semantics_enabled')is not True
            or not entry.handles(spell)):return None
        scope=self._entry_scope(active)
        from native_career_action_read import active as current_action
        action=current_action(entry)
        airborne,height=self._cloud_body_facts(scope,action)
        if airborne is not True or height is not None:return None

        from skill_protocol import decode_cast_request
        from skill_support import build_cast_failure
        from native_entry_motion import QUERY_SECONDS
        flow=decode_cast_request(inner)['request_flow']
        request_key=(spell,flow)
        if request_key in entry.seen:return []
        stamp=(entry,entry.generation,entry.cancellation_serial,scope)
        row=self.cloud_body_request;now=self.clock()if action is None else action.at
        retired=[]
        if (row is not None and row['stamp'][0] is entry and row['stamp'][3]==scope
                and row['request_key'] not in entry.seen):
            if row['stamp']==stamp and now<row['deadline']:
                return [] if row['inner']==inner else [build_cast_failure(spell,flow)]
            if row['request_key']!=request_key:
                retired.append(build_cast_failure(row['spell'],row['flow']))
        from native_player_combat_weiming import WEIMING,cloud_body_input
        original=cloud_body_input(entry,scope,flow,inner) if spell==WEIMING else inner
        boundary=self.c._request_boundary if action is None else action.boundary
        if boundary is not None:boundary.validate_request(self.c,0x172,inner)
        job=self.pending
        if job is not None:
            sample=self.terrain.player_sample(scope[2],scope[0],scope[1])
            if (job['scope']!=scope
                    or sample is not None and not _same_ground_position(sample,job['sample'])):
                self._cancel_ground_query()
        self.cloud_body_request=dict(inner=inner,original=original,stamp=stamp,
                                     spell=int.from_bytes(original[32:36],'big'),flow=flow,
                                     request_key=request_key,deadline=now+QUERY_SECONDS,boundary=boundary,
                                     inherited_ground_ticket=None if self.pending is None else self.pending['ticket'])
        if self.pending is None:
            # 同次请求只发起地形查询，拿到有效回执后再恢复原施放。
            self.next_at=min(self.next_at,now)
            self.poll(observe_only=True)
        return retired

    def resume_cloud_body(self,dispatch):
        row=self.cloud_body_request
        if row is None:return []
        entry,generation,cancellation,scope=row['stamp']
        if row['request_key'] in entry.seen:
            self.cloud_body_request=None
            return []
        active=self.c.power4_scope()
        from native_career_action_read import active as current_action
        action=current_action(entry)
        if action is not None:
            if row['boundary'] is None:
                from skill_support import build_cast_failure
                self.cloud_body_request=None
                return [build_cast_failure(row['spell'],row['flow'])]
            row['boundary'].validate_request(self.c,0x172,row['inner'])
            if (action.scope!=scope or action.boundary.source is not row['boundary'].source
                    or action.boundary.received_ns<row['boundary'].received_ns):
                raise ValueError('云体恢复须属于原请求连接、场景及后续动作边界')
        now=self.clock()if action is None else action.at
        if (active is None or self.c.active[0].entry_skills is not entry
            or self._entry_scope(active)!=scope):
            self.cloud_body_request=None
            return []
        if (entry.generation!=generation or entry.cancellation_serial!=cancellation
            or now>=row['deadline']):
            from skill_support import build_cast_failure
            self.cloud_body_request=None
            return [build_cast_failure(row['spell'],row['flow'])]
        airborne,height=self._cloud_body_facts(scope,action)
        if airborne is None or airborne and height is None:return []
        self.cloud_body_request=None
        if action is None:return dispatch(0x172,row['original']) or []
        before=action.owner.store.state
        try:return dispatch(0x172,row['original']) or []
        except OSError:
            if action.owner.store.state is before:self.cloud_body_request=row
            raise

    def stop(self):
        active=self.c.power4_scope()
        if not active:return[]
        scope=self._entry_scope(active)
        e=getattr(self.c.active[0],'entry_skills',None)
        if not e or not e.common or e.scope!=scope:return[]
        from native_career_action_read import active as current_action
        action=current_action(e)
        if action is not None:action.before.validate()
        if e.state['status'].get('career_flight_active'):
            # Stopping directional input mid-flight does not end the chain.
            # The flight landing owner still clears it on touchdown.
            if action is None:
                sample=self.terrain.player_sample(scope[2],scope[0],scope[1])
                if not sample or sample.get('native_air',{}).get('value') is not False:return[]
            else:
                facts=action.observation.facts()
                if not facts['available']or facts['values'].get('original_native_is_air')is not False:return[]
        quote=e.common.proposed_stop(e,scope)
        if quote['expected_version']!=e.fresh_state(scope)['version']:return[]
        cancelled=bool(e.pending and e.pending['plan']['spell']in(1101700,1105013))
        quote['state']['version']+=1;e.state=quote['state']
        if cancelled:e.cancel('owned_movement_stop')
        self.proof=None
        if action is not None:
            from native_skill_facts_action import complete_stop
            complete_stop(self,action,quote,cancelled)
        return quote['packets']
    def poll(self,*,observe_only=False):
        c=self.c;now=self.clock();active=c.power4_scope()
        if not active or not self.terrain:self.pending=None;self.proof=None;return[]
        scope=self._entry_scope(active)
        s=self.terrain.player_sample(scope[2],scope[0],scope[1])
        if not s:self.proof=None;return[]
        if self.proof and self.proof['scope']!=scope:self.proof=None
        if self.pending and self.pending['scope']!=scope:self.pending=None
        job=self.pending
        waiting=self.cloud_body_request
        if job is not None and waiting is not None and now<waiting['deadline']:
            entry,generation,cancellation,waiting_scope=waiting['stamp']
            if (c.active[0].entry_skills is entry and waiting_scope==scope
                    and entry.generation==generation and entry.cancellation_serial==cancellation
                    and waiting['request_key'] not in entry.seen and not _same_ground_position(s,job['sample'])):
                self._cancel_ground_query()
                if waiting['inherited_ground_ticket']==job['ticket']:
                    self.next_at=min(self.next_at,now)
        if self.pending:
            job=self.pending
            try:answer=self.terrain.take(job['ticket'])
            except(ValueError,OSError):answer=None;job['deadline']=now
            if answer is not None or now>=job['deadline']:
                if answer is None:self._cancel_ground_query()
                else:self.pending=None
                self.proof=None
                if answer and answer.get('scene')==scope[2]and len(answer.get('points',()))==1:
                    point=answer['points'][0];q=job['point']
                    if(point.get('ok')is True and all(point.get(k)==q[k]for k in('key','x','y'))
                       and point.get('layer',q['layer'])==q['layer']and type(point.get('physical_z'))in(int,float)
                       and math.isfinite(point['physical_z'])and _same_ground_position(s,job['sample'])):
                        self.proof=dict(scope=scope,at=now,sample=s,ground_z=point['physical_z'],
                                        grounded=abs(s['physical_position'][2]-point['physical_z'])<=GROUND_TOLERANCE)
        if not self.pending and now>=self.next_at:
            self.next_at=now+.6;wire=s['position'];point=dict(key='skill-ground-proof',x=round(wire[0]),y=round(wire[1]),layer=wire[3])
            deadline=now+1
            try:ticket=self.terrain.request(scope[2],scope[0],scope[1],[point],wire[2],reply_deadline=deadline)
            except(ValueError,OSError):ticket=None
            if ticket:self.pending=dict(scope=scope,ticket=ticket,point=point,sample=s,deadline=deadline)
        if observe_only:return []
        return self._apply(scope,now,self.grounded(scope,s),s.get('native_air',{}).get('value'))

    def _apply(self,scope,now,grounded,airborne):
        c=self.c
        e=getattr(c.active[0],'entry_skills',None)
        if not e or not e.common:return[]
        landed=[]
        from native_first_jump import CHAIN, clear_chain
        chain=(e.state or {}).get('status',{}).get(CHAIN)
        if (chain and e.scope==scope and chain['scope']==scope and now-chain['started']>=.25
            and grounded and airborne is not True):
            state=e.fresh_state(scope)
            clear_chain(e,state,landed)
            state['version']+=1
            e.state=state
        elif (os.environ.get('TD_FAST_MOVEMENT')=='1' and e.scope==scope and grounded
              and airborne is False and e.state and now<e.state.get('air_until',0)
              and not e.state.get('status',{}).get('owned_air_geometry')):
            state=e.fresh_state(scope)
            state['air_until']=0.
            state['version']+=1
            e.state=state
        if 1101700 not in c.profile.get('skills',()):return landed
        if 1101700 not in c.profile.get('_offline_learning',{}).get('mainquest_compensation_ids',()):return landed
        state=e.fresh_state(scope);packets=[];old=state['version']
        if (not grounded or now<state['air_until'] or now<state['status'].get('career_flight_launch_until',0)
            or e.members(state,e.actor,'ID',11008,now)):return landed
        cleared=state['status'].pop('owned_air_geometry',False)
        motion=getattr(e,'_career_motion_bridge',None)
        before_readiness=None
        if e.members(state,e.actor,'ID',11007,now):
            if not cleared:return landed
        else:
            if not cleared and motion is not None and motion.rows and state==e.state:
                before_readiness=e.state
            e.common.mark_readiness(e,state,packets)
        if e.fresh_state(scope)['version']!=old:return landed
        state['version']+=1;e.scope=scope;e.state=state
        if before_readiness is not None:
            motion.service.ground_readiness_granted(before_readiness,state)
        try:self.emit('offline_common_readiness_granted',actor=e.actor,scene=scope[2],native_grounded=True,
                      quest_completed=False,policy='offline-accumulate-readiness-v1')
        except OSError:pass
        return landed+packets
