"""Bounded public-map monsters from original fixed automatic spawn points.

Original properties, positions and wire codecs; selected and audited area damage
use existing declared offline arithmetic. Feique's900ms landing scheduler is an
explicit local reconstruction, not a recovered official server dispatch rule.
No fabricated drops or quest credit.
"""
import copy,hashlib,json,random,time
from contextlib import contextmanager
from pathlib import Path
from npc_protocol import NpcSpawn,build_npc_leave
from native_dungeon_damage import POLICY,DamageRejected,player_from_profile,skill_metadata
from native_dungeon_packets import build_unit_powers,build_unit_dead,append_damage_feedback
from native_skill_cooldowns import binding as cd_binding,build_skill_cooldown
from skill_protocol import decode_cast_request,build_cast_visual_probe
from skill_support import build_cast_failure
from world_mob_combat import (quote_selected_cast,apply_quote,request_target,WorldCombatRejected,
                              quote_target_batch,apply_batch_quote)
from world_mob_targeting import resolve_targets,LINGSE,FEIQUE,FEIQUE_VISUAL,FEIQUE_DAMAGE
from static.world_mobs.world_mob_packets import accepted_identity,spawn_feedback,hit_feedback

VIEW_RADIUS=12000
MAX_VISIBLE=32
CORPSE_SECONDS=3 # Local display lifetime, not an inferred original AI value.
FEIQUE_LANDING_SECONDS=.9
FEIQUE_MAX_LATENESS=2.
FEIQUE_LANDING_POLICY='offline-owned-surrounding-feique-900ms-landing-v1'

def enabled(root):
    path=Path(root)/'offline_world_mob_rules.json'
    if not path.exists():return False
    value=json.loads(path.read_text(encoding='utf8'))
    return value.get('version')==1 and value.get('enabled') is True and value.get('policy')==POLICY and value.get('spawns')=='original-fixed-auto'

def actor_id(scene,map_id,point_id,generation):
    key=f'offline-world-mob:{scene}:{map_id}:{point_id}:{generation}'.encode()
    return (2<<48)|int.from_bytes(hashlib.sha256(key).digest()[:6],'big')

class WorldMobRuntime:
    def __init__(self,coordinator,terrain,emit,*,catalog=None,clock=time.monotonic,rng=None):
        self.c=coordinator;self.terrain=terrain;self.emit=emit;self.clock=clock;self.rng=rng or random.Random()
        if catalog is None:
            from static.world_mobs.native_world_mob_catalog import catalog as original
            catalog=original()
        factory=getattr(terrain,'enable_world_names',None)
        self.world_names=factory() if callable(factory) else None
        self.catalog=catalog;self.serial=0;self.reset()
    @property
    def mall(self):return self.c.active[2]
    @property
    def store(self):return self.mall.store
    def reset(self):
        from native_career_wudu_tracking import cleanup as cleanup_tracking
        cleanup_tracking(self,scene_released=True)
        if self.world_names is not None:self.world_names.revoke()
        self.scene=None;self.map_id=None;self.points={};self.definitions={};self.entries={}
        self.state={};self.heights={};self.pending=None;self.retry_at=0
        self.casts={};self.cooldowns={};self.visible=set();self.resource=None;self.landings={}
    def active(self):
        return bool(self.resource and self.c.scene_ready and self.scene==self.c.npcs.scene
                    and not self.store.state.travel.get('instance')
                    and self.c.travel.location['map_id']==self.map_id)
    def scene_loaded(self,map_id):
        if self.scene==self.c.npcs.scene and self.map_id==map_id:return []
        leaves=[build_npc_leave(a) for a in sorted(self.visible)]
        self.reset();self.scene=self.c.npcs.scene;self.map_id=map_id
        if self.store.state.travel.get('instance'):return leaves
        resource=self.catalog.map(map_id)
        if resource is None:
            if self.c.profile.get('_description_semantics_enabled')is not True:return leaves
            # A real public scene without spawn material still owns player
            # resources, cooldowns and self effects. Its empty registry grants
            # no NPC, target, spawn, hostility, damage or fabricated catalog.
            self.resource=dict(definitions={},points=[],empty_description_scope=True)
            self.state=dict(map_id=map_id,scene=self.scene,owner=self.mall.actor,mobs={},receipts=[],deaths=[])
            if self.terrain and not self.c.npcs.ready:self.terrain.activate(self.scene,self.mall.actor,map_id)
            self.emit('career_empty_public_scope_ready',map_id=map_id,policy='existing-player-owner-empty-target-registry')
            return leaves
        self.resource=resource;self.definitions=resource['definitions']
        self.points={str(p['point_id']):p for p in resource['points']
            if self.definitions[p['definition_key']].get('native_verified') is True
            and self.definitions[p['definition_key']].get('spawn_allowed',True)}
        self.state=dict(map_id=map_id,scene=self.scene,owner=self.mall.actor,mobs={},receipts=[],deaths=[])
        if self.terrain and not self.c.npcs.ready:self.terrain.activate(self.scene,self.mall.actor,map_id)
        from camp_protocol import build_camp_info
        values=[0]*256;flags=bytearray(32)
        for p in self.points.values():
            camp=self.definitions[p['definition_key']]['camp']
            values[camp]=-1200;flags[camp//8]|=1<<(camp%8)
        self.emit('world_mobs_ready',map_id=map_id,points=len(self.points),excluded_unverified=len(resource['points'])-len(self.points),
                  policy=POLICY,selection='explicit-selected-hostile',loot='not-inferred')
        return [*leaves,build_camp_info(values,bytes(flags),required_camp_ids=range(256))]
    def _sample(self):
        return self.entry_sample(self.scene,self.mall.actor,self.map_id)
    def entry_sample(self,scene,actor,map_id):
        if self.terrain is None:return None
        pose=getattr(self,'_basic_attack_pose',None)
        if pose is not None:
            scope,sample=pose
            if scope==(scene,actor,map_id):
                return copy.deepcopy(sample)
            return None
        return self.terrain.player_sample(scene,actor,map_id)
    @contextmanager
    def basic_attack_pose(self):
        """一次同步施放或结算使用同一份原生位置采样。"""
        previous=getattr(self,'_basic_attack_pose',None)
        if previous is not None:
            yield
            return
        scope=(self.scene,self.mall.actor,self.map_id)
        self._basic_attack_pose=(scope,self._sample())
        try:yield
        finally:self._basic_attack_pose=None
    def _definition(self,p):return self.definitions[p['definition_key']]
    def _entry(self,key):
        if key not in self.entries:
            p=self.points[key];d=self._definition(p);attrs=d['attributes']
            self.entries[key]=dict(point_id=key,generation=1,actor=actor_id(self.scene,self.map_id,key,1),
                hp=(d['hp'],d['hp']),dingli=(int(attrs.get('nMAX_DINGLI',0)),)*2,alive=True,
                dead_at=None,respawn_at=None)
        return self.entries[key]
    def _leave(self,actor):
        from native_career_wudu_tracking import cleanup as cleanup_tracking
        # NPCLeave destroys its Buff view; discard old-object removal packets.
        cleanup_tracking(self,actor)
        self.visible.discard(actor);self.state['mobs'].pop(actor,None)
        return build_npc_leave(actor)
    def _request_world_name(self,entry,point):
        if self.world_names is None:return
        try:
            token=self.world_names.request(self.scene,self.mall.actor,self.map_id,
                entry['actor'],point['template_id'],entry['generation'])
        except Exception as error:
            self.emit('world_mob_name_request_failed',scene=self.scene,actor=self.mall.actor,map_id=self.map_id,
                target=entry['actor'],template_id=point['template_id'],generation=entry['generation'],reason=str(error))
            return
        self.emit('world_mob_name_requested' if token else 'world_mob_name_request_unavailable',
            token=token,scene=self.scene,actor=self.mall.actor,map_id=self.map_id,target=entry['actor'],
            template_id=point['template_id'],generation=entry['generation'])
    def _poll_world_names(self):
        if self.world_names is not None:
            for event in self.world_names.take_events():
                self.emit('world_mob_name_result',**{k:v for k,v in event.items() if k!='kind'})
    def poll_replies(self):
        from native_entry_motion import poll as poll_entry_motion
        movement=poll_entry_motion(self)
        self._poll_world_names()
        self._cancel_invalid_landings()
        if not self.active() or self.terrain is None:return movement
        now=self.clock();packets=list(movement);sample=self._sample()
        from native_career_target_runtime import tick as poll_target_motion
        packets.extend(poll_target_motion(self,getattr(self.c.active[0],'entry_skills',None)))
        if sample is None:return packets
        pos=sample['physical_position'];layer=sample['position'][3]
        for key,e in self.entries.items():
            if not e['alive'] and e['actor'] in self.visible and now>=e['dead_at']+CORPSE_SECONDS:
                packets.append(self._leave(e['actor']))
            if not e['alive'] and e['respawn_at'] is not None and now>=e['respawn_at']:
                if e['actor'] in self.visible:packets.append(self._leave(e['actor']))
                p=self.points[key];d=self._definition(p);e.update(generation=e['generation']+1,alive=True,
                    hp=(d['hp'],d['hp']),dingli=(int(d['attributes'].get('nMAX_DINGLI',0)),)*2,dead_at=None,respawn_at=None)
                e['actor']=actor_id(self.scene,self.map_id,key,e['generation'])
        nearby=[(key,p) for key,p in self.points.items() if p['layer']==layer and
                (p['x']-pos[0])**2+(p['y']-pos[1])**2<=VIEW_RADIUS**2 and self._entry(key)['alive']]
        nearby.sort(key=lambda kv:((kv[1]['x']-pos[0])**2+(kv[1]['y']-pos[1])**2,kv[0]))
        nearby=nearby[:MAX_VISIBLE];wanted={self._entry(k)['actor'] for k,_ in nearby}
        for actor in list(self.visible):
            mob=self.state['mobs'][actor]
            if actor not in wanted and (mob['alive'] or (mob['physical_position'][0]-pos[0])**2+(mob['physical_position'][1]-pos[1])**2>VIEW_RADIUS**2):
                packets.append(self._leave(actor))
        if self.pending:
            answer=self.terrain.take(self.pending)
            if answer is not None:
                self.pending=None
                if answer.get('scene')==self.scene:
                    for row in answer.get('points',[]):
                        if row.get('ok') and row['key'] in self.points:self.heights[row['key']]=dict(row)
                self.retry_at=now+2
        for key,p in nearby:
            e=self._entry(key);ground=self.heights.get(key)
            if e['actor'] in self.visible or ground is None:continue
            d=self._definition(p)
            mob=dict(e,map_id=self.map_id,scene=self.scene,template_id=p['template_id'],service=False,enemy=True,visible=True,
                physical_position=(p['x'],p['y'],ground['physical_z'],p['layer']),
                wire_position=(p['x'],p['y'],ground['wire_z'],p['layer']),original_definition=d['original_definition'])
            spawn=NpcSpawn(e['actor'],p['template_id'],p['x'],p['y'],ground['wire_z'],layer=p['layer'],
                name=d['name'],direction=p['heading_radians'],level=d['level'],instance_id=p['point_id'],hp=e['hp'],camp=d['camp'],nature=d['nature'])
            generated=spawn_feedback(spawn,dingli=e['dingli'])
            mob.update(owned_facing_radians=float(spawn.direction),owned_facing_verified=True,
                owned_facing_origin='server-authored original NpcSpawn direction;not client observation')
            self.state['mobs'][e['actor']]=mob;self.visible.add(e['actor']);packets.extend(generated)
            self._request_world_name(e,p)
            self.emit('world_mob_spawned',actor=e['actor'],template=p['template_id'],point=p['point_id'],map_id=self.map_id,
                name=d['name'],generation=e['generation'],hp=e['hp'],position=mob['wire_position'])
        missing=[dict(key=k,x=p['x'],y=p['y'],layer=p['layer']) for k,p in nearby if k not in self.heights]
        if missing and not self.pending and now>=self.retry_at:
            self.pending=self.terrain.request(self.scene,self.mall.actor,self.map_id,missing,sample['position'][2])
            if not self.pending:self.retry_at=now+1
        packets.extend(self._poll_landings())
        return packets
    def preflight(self,mid,inner):
        if mid!=0x172 or not self.active():return None
        if int.from_bytes(inner[16:24],'big')!=self.mall.actor:return []
        req=decode_cast_request(inner)
        from native_jump_request import normalize_self_jump_request
        req=normalize_self_jump_request(req,inner,self.mall.actor,self.c.profile)
        key=(req['spell_id'],req['request_flow'])
        entry=getattr(self.c.active[0],'entry_skills',None)
        from native_zhenwu_self_request import project as project_self_request
        try:req=project_self_request(req,inner,self.mall.actor,entry)
        except ValueError as error:
            self.emit('career_self_request_rejected',spell=key[0],reason=str(error));return [build_cast_failure(*key)]
        entry_owned=bool(entry and entry.handles(req['spell_id']))
        from native_career_image_entry import preflight as image_preflight
        try:image_alias,resolved_request=image_preflight(self,entry,inner,req)
        except ValueError as error:
            self.emit('career_image_request_rejected',spell=key[0],reason=str(error));return [build_cast_failure(*key)]
        from native_career_dedicated_bridge import enabled as dedicated_enabled,allows_recast as dedicated_recast
        dedicated=dedicated_enabled(entry,req['spell_id'])
        if key in self.casts:
            if not(entry_owned or dedicated)or self.casts[key].get('charged'):return []
            self.casts.pop(key,None)
        meta=skill_metadata(req['spell_id'],self.c.profile);binding=cd_binding(req['spell_id'])
        cd=binding['cd_id'] if binding else req['spell_id']
        if self.store.state.powers[0][0]<=0 or not entry_owned and (self.clock()<self.cooldowns.get(cd,0)and not dedicated_recast(entry,req['spell_id'])or meta['mp_cost']>self.store.state.powers[1][0]):
            return [build_cast_failure(*key)]
        try:target=request_target(resolved_request)
        except WorldCombatRejected:target=0
        player_relation=None
        if req['spell_id']==18102001:
            from native_career_driver_parent import _service as driver_service
            driver=driver_service(entry)
            if driver and driver.window and (driver.window.target>>48)&15==1:target=driver.window.target
        if (target>>48)&15==1 and target!=self.mall.actor and image_alias is None:
            if self.c.player_combat is None:return [build_cast_failure(*key)]
            try:player_relation=self.c.player_combat.preflight(req)
            except ValueError as error:
                self.emit('player_combat_preflight_rejected',spell=key[0],reason=str(error))
                return [build_cast_failure(*key)]
        mob=self.state['mobs'].get(target)
        self.serial+=1
        self.casts[key]=dict(request=req,created=self.clock(),serial=self.serial,generation=mob['generation'] if mob else None,
            generation_map={rid:m['generation'] for rid,m in self.state['mobs'].items()},
            charged=False,hit=False,entry_accepted=False,landing_scheduled=False,
            rollback=self._feique_checkpoint() if key[0]==FEIQUE else None)
        if player_relation is not None:
            self.casts[key].update(player_relation=player_relation,generation=player_relation.target_snapshot.entry_id)
        if image_alias is not None:self.casts[key].update(image_alias=image_alias,resolved_request=resolved_request)
        from native_career_image_remote import Request as RemoteImageRequest
        if type(image_alias)is RemoteImageRequest:
            self.casts[key]['generation_map'][image_alias.selection.actor]=image_alias.selection.offer['subject_generation']
        from native_career_image_remote import lock_candidates as lock_remote_images
        lock_remote_images(self,entry,self.casts[key])
        while len(self.casts)>512:del self.casts[next(iter(self.casts))]
        return None
    def accepted(self,packets):
        self._cancel_invalid_landings()
        if not self.active():return packets
        result=[]
        for packet in packets:
            from native_career_image_transfer import accepted_feedback as remote_image_feedback
            image_feedback=remote_image_feedback(self,packet)
            if image_feedback is not None:result.extend(image_feedback);continue
            from native_tianxiang_follow_motion import accepted as accept_tianxiang_follow
            follow=accept_tianxiang_follow(self,packet)
            if follow is not None:result.extend(follow);continue
            from native_yihua_return_owner import accepted as accept_yihua_return
            yihua_return=accept_yihua_return(self,packet)
            if yihua_return is not None:result.extend(yihua_return);continue
            from native_taibai_return_owner import accepted as accept_taibai_return
            owned_return=accept_taibai_return(self,packet)
            if owned_return is not None:result.extend(owned_return);continue
            from native_career_tangmen_owned_channel import owns as owns_baoyu,accept as accept_baoyu
            if owns_baoyu(self,packet):
                result.extend(accept_baoyu(self,packet)or[]);continue
            from native_shendao_fenghuo_owner import owns as owns_fenghuo,accept as accept_fenghuo
            if owns_fenghuo(self,packet):
                result.extend(accept_fenghuo(self,packet)or[]);continue
            from native_career_driver_parent import owns as owns_driver,accept as accept_driver
            if owns_driver(self,packet):
                result.extend(accept_driver(self,packet)or[]);continue
            from native_entry_world import owns_visual,accept
            if owns_visual(self,packet):
                result.extend(accept(self,packet)or[]);continue
            if int.from_bytes(packet[4:8],'big')!=0x15f:
                result.append(packet);continue
            try:info=accepted_identity(packet)
            except ValueError as error:
                self.emit('world_mob_feedback_unhandled',error=str(error));result.append(packet);continue
            matches=[(k,v) for k,v in self.casts.items() if k[1]==info['request_flow'] and not v['hit']]
            if info['caster']!=self.mall.actor or len(matches)!=1:result.append(packet);continue
            key,cast=matches[0];newstate=None;quotes=[];feedback=[packet]
            if key[0]==FEIQUE:
                # A child with matching flow is not authority for a new entry.
                # Require the actual entry and its owner's accepted-state receipt.
                if info['skill_id']==FEIQUE and info['is_default'] and self._feique_entry_owned(key):
                    extra=self._charge(key,cast,packet=packet)
                    if cast.get('charge_failed'):result.extend(extra);continue
                    cast['entry_accepted']=True
                    result.extend([packet,*extra]);continue
                if info['skill_id']in(FEIQUE_VISUAL,17104201) and info['is_default'] and cast['entry_accepted'] and cast['charged']:
                    self._schedule_landing(key,cast)
                result.append(packet);continue
            # Original AREA_ORIENT/RECTANGLE targets every valid point in the
            # authored shape even when a selected RID is present or behind us.
            area=key[0]==LINGSE
            if info['is_default'] and (cast['generation'] is not None or area):
                sample=self._sample()
                if sample:
                    try:
                        feedback,newstate,quotes=self._prepare_hit(packet,key,cast,info,sample,area=area)
                    except (DamageRejected,WorldCombatRejected,ValueError) as error:
                        feedback=[packet];newstate=None
                        self.emit('world_mob_hit_rejected',spell=key[0],flow=key[1],reason=str(error))
            extra=(self._charge(key,cast,packet=packet,world_draft=newstate) if type(self)is WorldMobRuntime
                   else self._charge(key,cast,packet=packet))
            if cast.get('charge_failed'):result.extend(extra);continue
            if newstate is not None:
                extra.extend(self._install_hit(newstate,quotes,key,cast,info)or[])
            elif info['is_default'] and (area or cast['generation'] is None):cast['hit']=True
            result.extend([*feedback,*extra])
        return result

    @staticmethod
    def _explicit_target(request):
        try:return request_target(request)
        except WorldCombatRejected:return 0

    def _caster(self,sample):
        physical=tuple(sample['physical_position'])+(sample['position'][3],)
        caster=player_from_profile(self.c.profile,self.mall.actor,hp=self.store.state.powers[0],position=physical)
        entry=getattr(self.c.active[0],'entry_skills',None)
        return entry.modify_combatant(caster)if entry else caster

    def _prepare_hit(self,packet,key,cast,info,sample,*,area=False,landing=False):
        caster=self._caster(sample)
        if area or landing:
            selection=resolve_targets(self.state,caster,cast['request'],self.state['mobs'],
                accepted_spell=info['skill_id'],phase='landing' if landing else 'accepted',
                self_buffs={171041} if landing else (),service_actor_ids=self.c.npcs.by_actor,
                generation_map=cast['generation_map'])
            batch=quote_target_batch(self.state,caster,cast['request'],self.state['mobs'],selection=selection,
                cast_serial=cast['serial'],receipts=self.state['receipts'],service_actor_ids=self.c.npcs.by_actor,
                policy=POLICY,rng=self.rng)
            # Build every target's feedback before installing any HP/death state.
            quotes=batch['quotes'];damages=[];tail=[]
            for quote in quotes:
                plan=quote['damage_plan'];target=quote['target']
                if plan['damage']:damages.append((target,plan['damage'],plan['new_hp'][0],int(any(h['critical'] for h in plan['hits']))))
                tail.append(build_unit_powers(target,hp=plan['new_hp'],dingli=plan['new_dingli']))
                if plan['killed']:tail.append(build_unit_dead(target,timestamp=int(time.time())))
            changed=append_damage_feedback(packet,damages,caster=self.mall.actor,skill_id=info['skill_id'],request_flow=key[1]) if damages else packet
            newstate,_=apply_batch_quote(self.state,batch)
            return [changed,*tail],newstate,quotes
        from native_shenbing_hit import enabled as drinking_root,quote_selected as quote_drinking_hit
        from native_normal_event_bridge import arguments as event_arguments
        event_args=event_arguments(self,key,cast,info['skill_id'],self._explicit_target(cast['request']))
        quote=quote_drinking_hit(self,caster,cast,info['skill_id'],**event_args)if drinking_root(self,key[0])else quote_selected_cast(self.state,caster,cast['request'],self.state['mobs'],accepted_spell=info['skill_id'],
            cast_serial=cast['serial'],target_generation=cast['generation'],receipts=self.state['receipts'],
            service_actor_ids=self.c.npcs.by_actor,policy=POLICY,rng=self.rng,**event_args)
        plan=quote['damage_plan'];feedback=[packet]
        if plan['non_damaging']:return feedback,None,[]
        if plan['damage']:
            feedback=hit_feedback(packet,target=quote['target'],damage=plan['damage'],hp=plan['new_hp'],
                caster=self.mall.actor,skill_id=info['skill_id'],request_flow=key[1],
                critical=int(any(h['critical'] for h in plan['hits'])),dingli=plan['new_dingli'],
                timestamp=int(time.time()) if plan['killed'] else None)
        newstate,_=apply_quote(self.state,quote)
        return feedback,newstate,[quote]

    def _install_hit(self,newstate,quotes,key,cast,info):
        from world_experience_state import require_captured
        require_captured(self,newstate)
        updates=[];now=self.clock()
        for quote in quotes:
            mob=newstate['mobs'][quote['target']];e=self.entries[mob['point_id']]
            if e['actor']!=mob['actor'] or e['generation']!=mob['generation']:raise WorldCombatRejected('stale_world_entry')
            updates.append((mob,e,quote))
        from native_wudu_chuanfeng import quote_owner,install_owner
        wind=None if cast.get('entry_controller')is not None else quote_owner(self,key[0],[q['damage_plan']for q in quotes],f'world:{self.scene}:{cast["serial"]}')
        self.state=newstate;self.state['receipts']=self.state['receipts'][-512:];self.state['deaths']=self.state['deaths'][-512:]
        tracking_packets=[]
        for mob,e,quote in updates:
            e.update(hp=mob['hp'],dingli=mob['dingli'],alive=mob['alive'])
            if not mob['alive']:
                from native_career_wudu_tracking import cleanup as cleanup_tracking
                tracking_packets.extend(cleanup_tracking(self,quote['target']))
                seconds=self.points[mob['point_id']]['respawn_seconds']
                e.update(dead_at=now,respawn_at=now+seconds if seconds is not None else None)
            self.emit('world_mob_hit',actor=mob['actor'],spell=key[0],resolved=info['skill_id'],damage=quote['damage_plan']['damage'],
                hp=mob['hp'],killed=not mob['alive'],point=mob['point_id'],generation=mob['generation'])
        cast['hit']=True

        return [*tracking_packets,*install_owner(self,wind)]

    def _capture_deaths(self,world):
        from world_experience_state import capture
        proposed=copy.deepcopy(self.store.state)
        if capture(self,proposed,world):
            self.store._commit(proposed)
            self.mall._restore()

    def _charge(self,key,cast,*,packet=None,world_draft=None):
        if cast['charged']:
            self._capture_deaths(world_draft)
            return []
        meta=skill_metadata(key[0],self.c.profile);cost=meta['mp_cost'];extra=[]
        entry=getattr(self.c.active[0],'entry_skills',None);transition=None
        if entry and entry.common and entry.state:
            from native_entry_world import snapshot
            try:
                context=snapshot(self,dict(spell=key[0],flow=key[1],target=0,observe_only=True))
                transition=entry.common.quote_skill_out(entry,key[0],context)
            except ValueError as error:
                cast['charge_failed']=True;cast['hit']=True
                self.emit('world_mob_cast_rejected',spell=key[0],reason=str(error))
                return[build_cast_failure(*key)]
        proposed=copy.deepcopy(self.store.state);current,maximum=proposed.powers[1]
        if current<cost:
            cast['charge_failed']=True;cast['hit']=True
            return [build_cast_failure(*key)]
        changes={}
        if cost:proposed.powers[1]=(current-cost,maximum);changes[1]=proposed.powers[1]
        from world_experience_state import capture
        captured=capture(self,proposed,world_draft)
        from native_shenbing_ordinary import prepare as prepare_god_root,validate as validate_god_root,installed as installed_god_root
        try:
            god_root=prepare_god_root(self,key,cast,packet,proposed,changes)
            if god_root is not None:proposed=god_root['plan'].after_state;changes=god_root['plan'].changes
            validate_god_root(self,god_root)
        except ValueError as error:
            cast['charge_failed']=True;cast['hit']=True
            self.emit('shenbing_ordinary_root_rejected',spell=key[0],reason=str(error))
            return [build_cast_failure(*key)]
        if cost or god_root is not None or captured:
            try:self.store._commit(proposed)
            except OSError:
                self._restore_failed_feique(cast);self.landings.pop(cast['serial'],None);self.casts.pop(key,None)
                raise
            self.mall._restore()
            extra.extend(installed_god_root(self,god_root))
            if cost:extra.append(build_unit_powers(self.mall.actor,powers={1:proposed.powers[1]}))
        binding=cd_binding(key[0]);cd=binding['cd_id'] if binding else key[0]
        self.cooldowns[cd]=self.clock()+meta['cooldown_ms']/1000
        if binding and meta['cooldown_ms']:extra.append(build_skill_cooldown(binding,total_ms=meta['cooldown_ms']))
        cast['charged']=True;cast.pop('rollback',None)
        if transition:
            if entry.fresh_state(transition['scope'])['version']!=transition['expected_version']:
                raise ValueError('World SkillOut owner version changed')
            transition['state']['version']+=1;entry.scope=transition['scope'];entry.state=transition['state']
            extra.extend(transition['packets'])
        return extra

    def _advanced(self):return getattr(self.c.active[0],'wudu_advanced',None)

    def _feique_checkpoint(self):
        w=self._advanced()
        if w is None or w.actor!=self.mall.actor:return None
        skills=self.c.active[0];effect=w.power_effect
        return dict(owner=w,buffs=copy.deepcopy(w._buffs),seen=copy.deepcopy(w._seen),instance=w._instance,
            last_result=copy.deepcopy(w.last_result),effect=effect,powers=copy.deepcopy(effect.powers) if effect else None,
            skill_seen=copy.deepcopy(getattr(skills,'seen',{})),skill_pending=copy.deepcopy(getattr(skills,'pending',[])))

    def _restore_failed_feique(self,cast):
        old=cast.get('rollback');w=self._advanced()
        if not old or w is not old['owner'] or w.actor!=self.mall.actor:return
        w._buffs=old['buffs'];w._seen=old['seen'];w._instance=old['instance'];w.last_result=old['last_result']
        if old['effect'] is w.power_effect and old['powers'] is not None:
            w.power_effect.powers.clear();w.power_effect.powers.update(old['powers'])
        skills=self.c.active[0]
        if hasattr(skills,'seen'):skills.seen=old['skill_seen']
        if hasattr(skills,'pending'):skills.pending=old['skill_pending']

    def _feique_entry_owned(self,key):
        w=self._advanced();last=getattr(w,'last_result',None)
        return bool(w is not None and w.actor==self.mall.actor and isinstance(last,dict)
            and last.get('accepted') is True and last.get('spell')==FEIQUE and last.get('flow')==key[1]
            and key in w._seen)

    def _schedule_landing(self,key,cast):
        if cast['landing_scheduled'] or cast.get('charge_failed'):return
        w=self._advanced();marker=w._buffs.get(171041) if w else None;now=self.clock();due=now+FEIQUE_LANDING_SECONDS
        if not self._feique_entry_owned(key) or not marker or due>marker[1]:
            self.emit('world_feique_landing_cancelled',flow=key[1],reason='owned_marker_does_not_cover_deadline');cast['hit']=True;return
        self.landings[cast['serial']]=dict(key=key,serial=cast['serial'],owner=w,actor=self.mall.actor,
            scene=self.scene,map_id=self.map_id,marker=tuple(marker),due=due,expires=due+FEIQUE_MAX_LATENESS)
        cast['landing_scheduled']=True
        self.emit('world_feique_landing_scheduled',flow=key[1],due=due,marker_instance=marker[0],
            marker_until=marker[1],policy=FEIQUE_LANDING_POLICY)

    def _landing_invalid(self,job):
        if not self.active() or job['scene']!=self.scene or job['map_id']!=self.map_id:return 'scene_changed'
        if job['actor']!=self.mall.actor or self.state.get('owner')!=job['actor']:return 'owner_changed'
        if self.store.state.powers[0][0]<=0:return 'player_dead'
        if self.clock()>job['expires']:return 'landing_deadline_expired'
        w=self._advanced()
        if w is not job['owner'] or w.actor!=job['actor']:return 'marker_owner_changed'
        # clear() removes the entry receipt, while natural expiry only removes
        # the Buff. This distinguishes an expired authorization from cancellation.
        if job['key'] not in w._seen:return 'entry_or_buffs_cleared'
        marker=w._buffs.get(171041)
        if marker is not None and tuple(marker)!=job['marker']:return 'marker_replaced'
        if marker is None and self.clock()<job['marker'][1]:return 'marker_removed_early'
        cast=self.casts.get(job['key'])
        if cast is None or cast['serial']!=job['serial'] or cast['hit'] or not cast['charged']:return 'cast_no_longer_pending'
        return None

    def _cancel_invalid_landings(self):
        for serial,job in list(self.landings.items()):
            reason=self._landing_invalid(job)
            if reason:
                self.landings.pop(serial,None);cast=self.casts.get(job['key'])
                if cast and cast['serial']==serial:cast['hit']=True
                self.emit('world_feique_landing_cancelled',flow=job['key'][1],reason=reason)

    def _poll_landings(self):
        packets=[];self._cancel_invalid_landings()
        for serial,job in list(self.landings.items()):
            if self.clock()<job['due']:continue
            sample=self._sample()
            if sample is None:continue # bounded by the independently checked2s grace
            key=job['key'];cast=self.casts[key]
            packet=build_cast_visual_probe(FEIQUE_DAMAGE,self.mall.actor,key[1],routine=0x101,
                caster_direction=cast['request']['caster_direction'])
            info=accepted_identity(packet)
            try:
                import native_career_feique_landing as career_feique
                career=career_feique.prepare_public(self,key,cast,packet,sample,job)
                if career is None:
                    feedback,newstate,quotes=self._prepare_hit(packet,key,cast,info,sample,landing=True)
                    self._capture_deaths(newstate)
                else:
                    career_feique.validate(career)
                    self.store._commit(career.store)
                    self.mall._restore()
                    feedback,newstate,quotes=career_feique.installed(career)
                feedback.extend(self._install_hit(newstate,quotes,key,cast,info)or[])
            except (DamageRejected,WorldCombatRejected,ValueError) as error:
                cast['hit']=True;self.emit('world_feique_landing_cancelled',flow=key[1],reason=str(error))
            else:
                packets.extend(feedback)
                self.emit('world_feique_landing_resolved',flow=key[1],targets=len(quotes),policy=FEIQUE_LANDING_POLICY)
            self.landings.pop(serial,None)
        return packets
