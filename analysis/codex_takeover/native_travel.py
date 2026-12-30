"""Native map-button transitions with atomic reservation and load confirmation.

Original route and cooldown-skip fees are retained. The local payment policy
spends bound silver before silver. A map change is not saved as successful
until the owning map-load finish arrives.
"""
import copy,hashlib,time,uuid
from cooldown_protocol import CooldownRow, build_cooldown_instance
from static.travel.travel_protocol import decode_teleport,teleport_response
from family_drunk_state import pending_party,visit_encounter
from native_travel_catalog import route
from pet_passive import max_effect
from travel_state import location,receipt

# Original FullSkill row 2105001. The map UI reads this base skill's cooldown.
MAP_TELEPORT_SKILL = 2105001
MAP_TELEPORT_COOLDOWN_MS = 780000
MAP_TELEPORT_IN_CD = -129009

class Travel:
    def __init__(self,mall,role,nonce,emit,begin_scene,initial_location,*,terrain=None,clock=time.monotonic,
                 encounter_profile_hooks=None):
        self.mall=mall;self.actor=role['actor_id'];self.role=role;self.nonce=nonce;self.emit=emit
        self.begin_scene=begin_scene;self.terrain=terrain;self.clock=clock;self.deadline=None;self.scene=None;self.ground_pending=False
        self.height_request=None;self.ground=None;self.correction_at=None;self.ground_retry_at=0
        if mall.actor!=self.actor:raise ValueError('Travel actor mismatch')
        location(initial_location)
        self.location=copy.deepcopy(mall.store.state.travel['location'] or initial_location)
        self.fybattle_packets=[]
        self.fybattle_profile=None
        self.encounter_profile_hooks=encounter_profile_hooks
        self._recover()
        previous=self.mall.store.state.travel.get('instance')
        self.disconnected_instance=copy.deepcopy(previous)
        self.restored_instance_id=0
        resume_yulingong=False
        if previous and 'yulingong' in previous:
            from native_yulingong import wood_reward_open
            resume_yulingong=(previous['phase']=='active'
                              or wood_reward_open(previous,self.mall.store.wall_clock()))
        if (previous and 'mechanics'in previous and previous['mechanics']['kind']=='langke_azhu'
                and previous['mechanics']['state']['reason']!='exit'):
            # 阿筑唯一Store保存有效在线时间，离线时长不推进机关。
            proposed=copy.deepcopy(self.mall.store.state);context=proposed.travel['instance']
            state=context['mechanics']['state'];state.update(paused=True,marks=[])
            state['epoch']+=1;state['serial']+=1;context['session']=nonce
            self.location=copy.deepcopy(context['location'])
            self._commit(proposed,uuid.uuid4().hex);self.restored_instance_id=context['id']
            self.emit('instance_disconnect_resume_pending',actor=self.actor,instance=context['id'],elapsed=state['elapsed'])
        elif resume_yulingong:
            proposed=copy.deepcopy(self.mall.store.state);context=proposed.travel['instance']
            context['session']=nonce
            if context['phase']=='active':
                from native_yulingong import prepare_fixed_reward
                prepare_fixed_reward(proposed)
            self.location=copy.deepcopy(context['location'])
            self._commit(proposed,uuid.uuid4().hex);self.restored_instance_id=context['id']
            self.emit('instance_disconnect_resume_pending',actor=self.actor,instance=context['id'])
        elif previous and (previous['map_id'],previous['plane_id']) in ((10042,10101),(10041,10100),(10043,10102),(10044,10103),(13700,517300),(14602,522302),(10051,501300),(10300,501301),(10301,501304),(10304,501305),(10500,502300),(10501,502301),(10502,502302),(10503,502303),(10504,502304),(12300,515300),(12304,515304)):
            proposed=copy.deepcopy(self.mall.store.state);context=proposed.travel['instance']
            context['session']=nonce
            self.location=copy.deepcopy(context['location'])
            self._commit(proposed,uuid.uuid4().hex);self.restored_instance_id=context['id']
            self.emit('instance_disconnect_resume_pending',actor=self.actor,instance=context['id'])
        elif previous:
            # Original planes disallow restoring a disconnected private map.
            store=self.mall.store
            from native_purchase_store import purchase_save_guard
            from story_places import return_location
            with purchase_save_guard:
                proposed=copy.deepcopy(store.state)
                if 'hunyuan' in proposed.travel['instance']:
                    from native_yulingong_hunyuan import prepare_departure
                    prepare_departure(proposed,proposed.travel['instance'])
                proposed.travel['instance']=None
                if 'manor_match' in previous:
                    from family_manor_treasure import drop_on_exit
                    drop_on_exit(store.path.parent, proposed, previous, self.actor, int(store.wall_clock()))
                self.location=return_location(previous);proposed.travel['location']=copy.deepcopy(self.location)
                self._commit(proposed,uuid.uuid4().hex)
            self.emit('instance_disconnect_return',actor=self.actor,location=self.location)

    def pause_instance(self):
        context=self.mall.store.state.travel.get('instance')
        if context is None:return
        if 'manor_match' in context:
            from family_manor_treasure import drop_on_exit
            from native_purchase_store import purchase_save_guard

            store=self.mall.store
            with purchase_save_guard:
                proposed=copy.deepcopy(store.state)
                if drop_on_exit(store.path.parent, proposed, context, self.actor, int(store.wall_clock())):
                    self._commit(proposed,uuid.uuid4().hex)
            return
        if 'mechanics'not in context:return
        state=context['mechanics']['state']
        if state['paused']or state['closed']:return
        proposed=copy.deepcopy(self.mall.store.state);state=proposed.travel['instance']['mechanics']['state']
        state['paused']=True
        if context['mechanics']['kind']=='langke_azhu':state['marks']=[]
        state['epoch']+=1;state['serial']+=1
        self._commit(proposed,uuid.uuid4().hex)
        self.emit('instance_disconnect_paused',actor=self.actor,instance=context['id'],elapsed=state['elapsed'])

    def _commit(self,proposed,label):
        from gm_core import backup_store
        from native_fybattle_lifecycle import prepare_transition
        fybattle_packets=prepare_transition(self.mall.store.state,proposed)
        prepared=(self.fybattle_profile.prepare_transition_profile(self.mall.store.state,proposed)
                  if self.fybattle_profile is not None else None)
        encounter_profile=(self.encounter_profile_hooks[0](proposed)
                           if prepared is None and self.encounter_profile_hooks is not None else None)
        if prepared is not None:fybattle_packets.extend(prepared[1])
        backup_store(self.mall.store,'travel_'+label)
        self.mall.store._commit(proposed);self.mall._restore()
        if prepared is not None:self.fybattle_profile.install_profile(prepared)
        self.fybattle_packets=fybattle_packets
        return self.encounter_profile_hooks[1](encounter_profile) if encounter_profile is not None else []

    def _refund(self,proposed):
        pending=proposed.travel['pending']
        for currency,amount in pending['costs'].items():proposed.wallets[currency]=proposed.wallets.get(currency,0)+amount
        if 'yulingong_stamina' in pending:
            from yulingong_state import MAX_STAMINA, progress, refreshed
            state=refreshed(progress(proposed.travel),int(self.mall.store.wall_clock()))
            state['stamina']=min(MAX_STAMINA,state['stamina']+pending['yulingong_stamina'])
            proposed.travel['yulingong']=state
        context=proposed.travel.get('instance')
        if context and 'drunk_visit' in context and context['admission']==pending['token']:
            del proposed.social['drunk_challenge']['visits'][pending['token']]
        from native_fybattle_lifecycle import restore_entry
        restore_entry(proposed,pending)
        receipt(proposed.travel,pending['token'],'refunded');proposed.travel['pending']=None
        if pending.get('scope','world')!='world':
            if context and 'hunyuan' in context:
                from native_yulingong_hunyuan import prepare_departure
                prepare_departure(proposed,context)
            proposed.travel['instance']=copy.deepcopy(pending.get('previous_instance'))
        return pending

    def _recover(self):
        store=self.mall.store
        travel=store.state.travel
        if travel['pending'] is None:return
        party=pending_party(travel)
        if party is None:
            self._recover_pending()
            return
        from native_social import _read,social_lock
        from native_purchase_store import transaction_lock
        with social_lock(store.path.parent),transaction_lock(store):
            store.assert_current_save()
            scene=travel['instance']
            leader=_read(store.path.parent,party['leader'])['drunk_challenge']['visits'].get(party['key'])
            committed=(leader is not None and leader.get('party_members')==party['members']
                and leader['encounter']==visit_encounter(scene) and leader['home']==scene['drunk_visit']['home'])
            self._recover_pending(committed=committed)

    def _recover_pending(self,*,committed=False):
        proposed=copy.deepcopy(self.mall.store.state)
        if committed:
            pending=proposed.travel['pending']
            proposed.travel['instance']['phase']='active'
            receipt(proposed.travel,pending['token'],'complete')
            proposed.travel['pending']=None
            target=pending['target']
        else:
            pending=self._refund(proposed)
            target=pending['origin']
        self._commit(proposed,pending['token']);self.location=copy.deepcopy(target)
        self.emit('travel_recovered',actor=self.actor,location=self.location)

    def observe(self,movement):
        if self.deadline is None and movement.sampled:
            self.location.update(zip(('x','y','z','layer'),movement.position))

    def current_location(self):
        """Copy the current native position for a return-point reservation.

        Skill motion can advance without a new C2S path. Never capture its
        stale movement-cache position when a fresh owned terrain sample exists.
        The terrain provider enforces scene/actor/map freshness itself.
        """
        result=copy.deepcopy(self.location)
        if self.deadline is None and self.terrain and self.scene:
            sample=self.terrain.player_sample(self.scene,self.actor,result['map_id'])
            if sample:
                result.update(zip(('x','y','z','layer'),sample['position']))
                location(result)
        return result

    def sync_cooldown(self):
        cooldown = self.mall.store.state.travel.get('map_teleport_cooldown')
        if cooldown is None:
            return []
        remaining = min(cooldown['duration_ms'], cooldown['until_ms'] - int(self.mall.store.wall_clock() * 1000))
        if remaining <= 0:
            return []
        return [build_cooldown_instance([CooldownRow(1, MAP_TELEPORT_SKILL, remaining, cooldown['duration_ms'])])]

    def handle_request(self,mid,inner):
        if mid!=0x4e25:return None
        command=decode_teleport(inner,self.actor);point=command['teleport_id']
        token=hashlib.sha256(self.nonce.encode()+inner).hexdigest()
        progress=self.mall.store.state.travel
        if token in progress['history'] or (progress['pending'] and progress['pending']['token']==token):return []
        try:
            if progress['pending']:raise ValueError('A map transition is already loading')
            if progress.get('instance'):raise ValueError('Leave the private instance before map teleporting')
            if command['skip_cd'] not in (0,1):raise ValueError('Invalid map teleport cooldown bypass')
            target=route(point)
            if self.mall.store.state.powers[0][0]<=0:raise ValueError('Cannot teleport while dead')
            now = int(self.mall.store.wall_clock() * 1000)
            previous_cooldown = progress.get('map_teleport_cooldown')
            cooldown_active = previous_cooldown and now < previous_cooldown['until_ms']
            paid_skip = int(bool(command['skip_cd'] and cooldown_active))
            if cooldown_active and not paid_skip:
                return [teleport_response(point,error=MAP_TELEPORT_IN_CD), *self.sync_cooldown()]
            proposed=copy.deepcopy(self.mall.store.state)
            remaining=target['cost']+(target['skip_cd_cost'] if paid_skip else 0);costs={}
            for currency in ('bound_silver','silver'):
                debit=min(remaining,proposed.wallets.get(currency,0));remaining-=debit
                if debit:proposed.wallets[currency]-=debit;costs[currency]=debit
            if remaining:raise ValueError('Insufficient silver for original teleport fee')
            reduction_seconds = max_effect(proposed, 'PST_TELEPORT_CD')
            duration_ms = MAP_TELEPORT_COOLDOWN_MS - reduction_seconds * 1000
            proposed.travel['pending']=dict(token=token,origin=copy.deepcopy(self.location),target=target['location'],
                costs=costs,teleport_id=point,skip_cd=paid_skip,
                map_teleport_cooldown={'until_ms':now+duration_ms,'duration_ms':duration_ms})
            # Render and validate every native response before reserving money.
            scene=self.begin_scene(target['location'],prepare=True)
            self._commit(proposed,token)
            self.location=copy.deepcopy(target['location']);self.deadline=self.clock()+60
            self.begin_scene(self.location,prepare=False)
            self.emit('travel_started',actor=self.actor,teleport_id=point,target=self.location,costs=costs)
            return [teleport_response(point,skip_cd=paid_skip),*scene,self.mall.money()]
        except ValueError as error:
            self.emit('travel_rejected',actor=self.actor,teleport_id=point,error=str(error))
            return [teleport_response(point,error=-1,skip_cd=command['skip_cd'])]

    def accepts_load(self,map_id):return map_id==self.location['map_id']

    def story_transfer(self,transfer_id,target,*,token=None,legacy_land_cd=None):
        """按原始落点传送，与普通地图共用加载回执与超时恢复。"""
        location(target)
        state=self.mall.store.state
        if state.travel['pending'] or state.travel['instance']:
            return []
        if token is None:
            token=uuid.uuid4().hex + uuid.uuid4().hex
        elif state.travel['history'].get(token)=='complete':
            return []
        packets=self.begin_scene(target,prepare=True)
        proposed=copy.deepcopy(state)
        proposed.travel['pending']=dict(token=token,origin=self.current_location(),target=dict(target),
                                        costs={},teleport_id=transfer_id,skip_cd=0)
        if legacy_land_cd is not None:
            proposed.travel['pending']['legacy_land_cd']=legacy_land_cd
        self._commit(proposed,token)
        self.location=dict(target)
        self.deadline=self.clock()+60
        self.begin_scene(target,prepare=False)
        return packets

    def change_instance(self,target,context,token,acknowledgements=(),*,entry_key=None,replace_instance=False,bound_silver_cost=0,
                        manor_early_exit=False,prepare_entry=None,yulingong_stamina=0,exit_recovery=None,retry_refunded=False):
        """Use the same load/rollback transaction for a validated entry or exit."""
        location(target)
        progress=self.mall.store.state.travel
        if progress['pending']:raise ValueError('A map transition is already loading')
        status=progress['history'].get(token)
        if status=='complete' or (context is not None and status is not None and not (retry_refunded and status=='refunded')):return []
        proposed=copy.deepcopy(self.mall.store.state);previous=copy.deepcopy(progress.get('instance'))
        costs={}
        if bound_silver_cost:
            if proposed.wallets.get('bound_silver',0) < bound_silver_cost:raise ValueError('碎银不足。')
            proposed.wallets['bound_silver']-=bound_silver_cost
            costs['bound_silver']=bound_silver_cost
        scope='instance_enter' if context is not None else 'instance_exit'
        if (context is not None and (previous is not None) != replace_instance) or (context is None and previous is None):
            raise ValueError('Invalid instance entry/exit state')
        if previous and 'hunyuan' in previous and (context is None or context['id']!=previous['id']):
            from native_yulingong_hunyuan import prepare_departure
            prepare_departure(proposed,proposed.travel['instance'])
            previous=copy.deepcopy(proposed.travel['instance'])
        instance_id=context['id'] if context else 0
        proposed.travel['instance']=copy.deepcopy(context)
        if context is not None:proposed.travel['location']=copy.deepcopy(context['origin'])
        origin=self.location
        if context is not None and 'drunk_visit' in context:
            visit=context['drunk_visit']
            origin=visit['return']
            proposed.social['drunk_challenge']['visits'][token]=dict(
                encounter=visit_encounter(context),home=visit['home'],at=context['created'],damage=[0,0],early=0)
        proposed.travel['pending']=dict(token=token,origin=copy.deepcopy(origin),target=copy.deepcopy(target),
            costs=costs,teleport_id=0,skip_cd=0,scope=scope,previous_instance=previous)
        if yulingong_stamina:proposed.travel['pending']['yulingong_stamina']=yulingong_stamina
        if entry_key is not None:proposed.travel['pending']['entry_key']=entry_key
        if manor_early_exit:
            from family_manor_treasure import drop_on_exit
            store=self.mall.store
            proposed.travel['pending']['manor_early_exit']=True
            drop_on_exit(store.path.parent, proposed, previous, self.actor, int(store.wall_clock()))
        if context is not None and prepare_entry is not None:prepare_entry(proposed)
        if exit_recovery is not None:exit_recovery.prepare(proposed)
        scene=self.begin_scene(target,prepare=True,instance_id=instance_id)
        if exit_recovery is not None:scene=exit_recovery.scene_packets(scene)
        profile_packets=self._commit(proposed,token);self.location=copy.deepcopy(target);self.deadline=self.clock()+60
        recovery=[]if exit_recovery is None else exit_recovery.installed()
        self.begin_scene(target,prepare=False,instance_id=instance_id)
        self.emit(scope+'_started',actor=self.actor,location=self.location,instance=instance_id)
        return [*acknowledgements,*recovery,*scene,*profile_packets,*([self.mall.money()] if costs else [])]

    def loaded(self,map_id,scene,*,on_instance_loaded=None,prepare_arrival=None,on_team_loaded=None):
        if not self.accepts_load(map_id):return False
        from native_yulingong_team_run import saved_team_entry
        team_entry=saved_team_entry(self.mall.store)
        if team_entry is not None:
            if on_team_loaded is None:raise ValueError('多人羽林宫加载必须由共同宿主提交')
            on_team_loaded(team_entry[0],map_id)
            self.deadline=None;self.scene=scene;self.ground_pending=True
            self.height_request=None;self.ground=None;self.correction_at=None;self.ground_retry_at=0
            if self.terrain:self.terrain.activate(scene,self.actor,map_id)
            return True
        if self.mall.store.state.travel['pending']:
            proposed=copy.deepcopy(self.mall.store.state);pending=proposed.travel['pending']
            if pending.get('scope','world')!='instance_enter':proposed.travel['location']=copy.deepcopy(self.location)
            if pending.get('scope')=='instance_enter':
                context=proposed.travel['instance']
                context['phase']='active'
                if 'drunk_visit' in context:
                    context['created']=max(context['created'],int(self.mall.store.wall_clock()))
                    party=context['drunk_visit'].get('party')
                    if party and party['leader']==self.actor:
                        visit=proposed.social['drunk_challenge']['visits'][pending['token']]
                        visit['party_members']=party['members']
                if 'yulingong' in context and 'wood' in context['yulingong']:
                    context['created']=max(context['created'],int(self.mall.store.wall_clock()))
                if 'yulingong' in context:
                    from native_yulingong import prepare_admission, prepare_fixed_reward
                    challenge = context['yulingong']
                    prepare_admission(proposed)
                    if 'fire' in challenge:
                        from yulingong_fire import initial as initial_fire
                        context['created'] = max(context['created'], int(self.mall.store.wall_clock()))
                        challenge['fire'] = initial_fire(context['plane_id'], context['created'])
                    prepare_fixed_reward(proposed)
                if on_instance_loaded is not None:on_instance_loaded(proposed)
            if pending.get('manor_early_exit'):
                from family_manor_battle import CombatSide

                side = CombatSide.from_context(pending['previous_instance'])
                row = proposed.social['manor_combat'][str(side.instance)]
                if not side.raid:
                    row['early_exits'] = row.get('early_exits', 0) + 1
                row.pop('contacts', None)
            if pending.get('entry_key'):
                counts=proposed.travel.setdefault('entries',{});key=pending['entry_key'];counts[key]=counts.get(key,0)+1
                while len(counts)>256:del counts[next(iter(counts))]
            if 'map_teleport_cooldown' in pending:
                proposed.travel['map_teleport_cooldown']=pending['map_teleport_cooldown']
            if 'legacy_land_cd' in pending:
                proposed.travel['legacy_land_cd']=pending['legacy_land_cd']['cooldowns']
            receipt(proposed.travel,pending['token'],'complete');proposed.travel['pending']=None
            if prepare_arrival is not None:prepare_arrival(proposed)
            profile_packets=self._commit(proposed,pending['token'])
            self.fybattle_packets.extend(profile_packets)
            self.emit('travel_completed',actor=self.actor,location=self.location)
        self.deadline=None;self.scene=scene;self.ground_pending=True
        self.height_request=None;self.ground=None;self.correction_at=None;self.ground_retry_at=0
        if self.terrain:self.terrain.activate(scene,self.actor,map_id)
        return True

    def cancel_pending(self, *, leave_instance=False):
        proposed=copy.deepcopy(self.mall.store.state);pending=self._refund(proposed)
        target=pending['origin']
        scene_options={}
        if pending.get('scope','world')!='world':
            context=proposed.travel.get('instance')
            if leave_instance:
                from story_places import return_location

                target=return_location(context)
                if context and 'hunyuan' in context:
                    from native_yulingong_hunyuan import prepare_departure
                    prepare_departure(proposed,context)
                proposed.travel.update(instance=None, location=copy.deepcopy(target))
                context=None
            scene_options['instance_id']=context['id'] if context else 0
        packets=self.begin_scene(target,prepare=True,**scene_options)
        profile_packets=self._commit(proposed,pending['token'])
        self.location=copy.deepcopy(target);self.deadline=None
        self.begin_scene(target,prepare=False,**scene_options)
        return [*packets,*profile_packets]

    def poll_replies(self, *, action=None):
        if self.deadline is not None and self.clock()>=self.deadline and pending_party(self.mall.store.state.travel) is None:
            from native_yulingong_team_run import saved_team_entry
            if saved_team_entry(self.mall.store) is None:
                packets=self.cancel_pending()
                self.emit('travel_timeout_return',actor=self.actor,location=self.location)
                return packets
        if self.ground_pending and self.terrain and self.scene:
            sample=(self.terrain.player_sample(self.scene,self.actor,self.location['map_id']) if action is None
                    else action.sample(self.scene,self.actor,self.location['map_id']))
            if sample and (sample['position'][0]-self.location['x'])**2+(sample['position'][1]-self.location['y'])**2<10000**2:
                if self.height_request:
                    result=self.terrain.take(self.height_request)
                    if result is not None:
                        self.height_request=None;self.ground_retry_at=self.clock()+1
                        self.ground=next((r for r in result.get('points',[]) if r.get('key')=='travel-ground' and r.get('ok')),None)
                x,y,z,layer=sample['position']
                if self.ground and (x-self.ground['x'])**2+(y-self.ground['y'])**2>100**2:
                    self.ground=None;self.correction_at=None
                if self.ground:
                    difference=abs(sample['physical_position'][2]-self.ground['physical_z'])
                    if difference<=30:
                        if action is not None:
                            from native_travel_action import save_ground
                            save_ground(self,sample,action)
                        else:
                            destination=dict(self.location)
                            destination.update(zip(('x','y','z','layer'),sample['position']))
                            proposed=copy.deepcopy(self.mall.store.state)
                            if proposed.travel.get('instance'):proposed.travel['instance']['location']=copy.deepcopy(destination)
                            else:proposed.travel['location']=copy.deepcopy(destination)
                            self._commit(proposed,uuid.uuid4().hex)
                            self.location=destination;self.ground_pending=False
                        self.emit('travel_ground_saved',actor=self.actor,location=self.location,physical_z=sample['physical_position'][2])
                    elif self.correction_at is None:
                        # A scene-finish may precede the local physics view's
                        # activation. Native3FD already lands world teleports;
                        # never inject an unverified position message here.
                        self.correction_at=self.clock()
                        self.emit('travel_ground_waiting',actor=self.actor,physical_z=self.ground['physical_z'],sample_z=sample['physical_position'][2])
                        from housing_villa_catalog import MAP as VILLA_MAP
                        if self.location['map_id']==VILLA_MAP and sample['physical_position'][2]==0 and self.ground['physical_z']>30:
                            queued=self.terrain.recheck_villa_height(self.scene,self.actor,self.ground,layer)
                            self.emit('travel_ground_recheck_requested',actor=self.actor,scene=self.scene,queued=queued)
                    elif self.clock()-self.correction_at>15:
                        self.ground_pending=False;self.emit('travel_ground_unresolved',actor=self.actor,error='Native physics view has not reached queried ground')
                elif not self.height_request and self.clock()>=self.ground_retry_at:
                    self.height_request=self.terrain.request(self.scene,self.actor,self.location['map_id'],
                        [dict(key='travel-ground',x=x,y=y,layer=layer)],z)
                    self.ground_retry_at=self.clock()+1
        return []
