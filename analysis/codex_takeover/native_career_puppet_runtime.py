"""Original Coordinator/socket-thread wiring for the sealed Tangmen bridge.

No new socket/thread/writer. Bootstrap/outbox/transport use the current Mall
Store and original response send; a sent-but-unsaved ACK retries without send.
Scene release is supplied only by the Coordinator's accepted D47 scene change.
"""
import copy,threading
from native_career_puppet_bridge import PuppetBridge
from native_career_puppet_owner import NAMESPACE
from native_zhenwu_shadow import CareerPuppet

class PuppetRuntime:
    def __init__(self,coordinator,connection,emit):
        if not callable(getattr(connection,'sendall',None)):raise ValueError('Actual puppet session socket required')
        self.c=coordinator;self.connection=connection;self.emit=emit
        self.thread=threading.get_ident();self.bridge=None;self.closed=False
        self.receipts={};self.serial=0;self.scene=None;self.scene_release=False
        self.role_token=None;self.last_completion=None
    def _thread(self):
        if self.closed or threading.get_ident()!=self.thread:raise ValueError('Puppet original live socket thread required')
    def _log(self,name,**fields):
        try:self.emit(name,**fields)
        except OSError:pass # Log disk failure must not masquerade as send failure.
    def enabled(self):
        c=self.c
        return bool(not self.closed and c.role and c.role.get('career')==4 and len(c.active)>2
            and c.profile.get('_description_semantics_enabled')is True
            and c.active[0].entry_skills.profile is c.profile)
    def _event(self,event):
        self.serial+=1
        return 'session-puppet:'+self.c.session_nonce+':'+str(self.serial)+':'+event
    def _motion_pending(self):
        active=self.c.active
        if not active:return False
        bridge=getattr(active[0].entry_skills,'_career_motion_bridge',None)
        return bool(getattr(bridge,'rows',None))
    def _clear(self):
        c=self.c;old=self.bridge
        if old is not None:
            if getattr(c,'puppet_bridge',None)is old:c.puppet_bridge=None
            if getattr(c,'puppet_owner',None)is old.lifecycle:c.puppet_owner=None
            if getattr(c,'_career_puppet_owner',None)is old.lifecycle:c._career_puppet_owner=None
        self.bridge=None;self.receipts.clear()
    def invalidate(self,reason):
        self._thread();self._clear();self.scene_release=False
        self._log('career_puppet_binding_invalidated',reason=reason)
    def close(self):
        if self.closed:return
        self._thread();self._clear();self.closed=True;self.connection=None
    def scene_loaded(self,map_id):
        """Only after accepted D47 and WorldNpcs established its actual UUID."""
        self._thread()
        c=self.c
        if not c.scene_ready or not c.npcs or c.npcs.map_id!=map_id:
            raise ValueError('Actual loaded puppet scene/map required')
        token=(c.role['actor_id'],id(c.active[0].entry_skills),map_id,c.npcs.scene)
        if not self.enabled():
            self._clear();self.scene=token;self.scene_release=False;return
        if token==self.scene:return
        self._clear();self.scene=token;self.scene_release=True;self.role_token=(c.role['actor_id'],id(c.active[0].entry_skills))
        # Accepted native world load released old scene units. Reusing the old
        # created=True wrapper would skip the actual new-world initialization.
        c.shadow=CareerPuppet(c.role,self.emit)
        self._log('career_puppet_native_scene_released',actor=c.role['actor_id'],map_id=map_id,scene=c.npcs.scene,
            source='accepted original D47 and new WorldNpcs scene UUID',fresh_original_shadow=True)
    def _snapshot(self):
        c=self.c;e=c.active[0].entry_skills
        w=getattr(c,'world_mobs',None)
        if w is not None and w.active():
            from native_entry_world import snapshot
            return w,e,snapshot(w,dict(spell=0,flow=0,target=0,observe_only=True))
        r=getattr(c,'dungeon',None)
        if r is None:raise ValueError('Original Dungeon/public bootstrap snapshot owner unavailable')
        # This snapshot supports a public scene without an active World mob
        # catalog. PuppetBridge._live needs fresh ground,not a hostile Registry.
        from native_entry_runtime import _snapshot
        try:return r,e,_snapshot(r,dict(spell=0,flow=0,target=0,observe_only=True))
        except ValueError as exc:
            # A fresh login may have no saved travel.location until its first
            # actual transition. Never invent/save an initial map just to spawn
            # a puppet:use the already accepted D47 + real Travel/NPC agreement.
            location=getattr(getattr(c,'travel',None),'location',None)
            if(str(exc)!='entry_map_unavailable'or r.context is not None
               or r.store.state.travel.get('location')is not None or not self.scene
               or type(location)is not dict or location.get('map_id')!=self.scene[2]
               or c.npcs.map_id!=self.scene[2]or c.npcs.scene!=self.scene[3]):raise
            from native_entry_motion import sample
            scope=(e.actor,self.scene[2],self.scene[3],0);native=sample(r,scope)
            powers=copy.deepcopy(c.active[1].bag.effect_handler.powers);powers.update(r.store.state.powers)
            return r,e,dict(scope=scope,powers=powers,position=(*native['physical_position'],native['position'][3]),
                target=None,target_powers={},distance=0,battle=False,private=False,
                bootstrap_source='actual accepted D47/Travel.map/WorldNpcs.map and original scoped terrain sample;no saved location fabricated')
    def _ensure(self,*,reset_scene=True):
        self._thread()
        if not self.enabled()or not self.c.scene_ready:return None
        c=self.c
        if not self.scene or self.scene[0]!=c.role['actor_id']or self.scene[1]!=id(c.active[0].entry_skills)or self.scene[3]!=c.npcs.scene:
            return None # Only actual accepted scene_loaded can rebase a scene.
        owner,e,context=self._snapshot()
        if self.bridge is not None:
            if self.bridge.owner is not owner or self.bridge.scope!=tuple(context['scope']):
                raise ValueError('Puppet actual owner/scope changed without scene release')
            if e.state is None or NAMESPACE not in e.state:
                # An original Entry reset cleared transient namespaces while
                # native world remained. Resync the existing actual object;
                # do not assert a new scene release or learn/create another RID.
                self._clear()
            else:self.bridge._live()
        bridge=self.bridge
        if bridge is None:
            bridge=PuppetBridge(owner,e,self.connection,context,legacy_ground_disabled=True)
            self.bridge=bridge;c.puppet_bridge=bridge;c.puppet_owner=bridge.lifecycle;c._career_puppet_owner=bridge.lifecycle
        if not reset_scene:return bridge
        self._reset_scene(bridge)
        return bridge
    def _reset_scene(self,bridge):
        e=bridge.controller
        branch=(e.state or{}).get(NAMESPACE,{}).get('4',{})
        if branch and tuple(branch.get('scope',()))!=bridge.scope:
            if not self.scene_release:raise ValueError('Puppet old namespace requires actual new-scene release')
            p=bridge.prepare_reset_scene(self._event('scene-release'),old_scene_released_owner_verified=True)
            self._commit(bridge,p)
        self.scene_release=False
    def _commit(self,bridge,proposal):
        if proposal is None:return None
        from native_career_action_read import active
        from native_tangmen_boundary import begin,complete
        action=active(bridge.owner);before=begin(bridge.owner,action)
        self.last_completion=None
        bridge.validate_store_draft(proposal,proposal.after_store_state)
        owner=bridge.owner
        owner.store._commit(proposal.after_store_state)
        commit_id=self._event('store')+':'+proposal.token
        result=bridge.install_after_store(proposal,committed_store=owner.store.state,
            store_commit_id=commit_id)
        if proposal.receipt is not None:self.receipts.pop(proposal.receipt.write_id,None)
        if proposal.event=='tick':
            previous=(proposal.before_state or{}).get(NAMESPACE,{}).get('4',{}).get('pending')
            current=proposal.state.get(NAMESPACE,{}).get('4',{}).get('pending')
            if previous and current is None:
                for key,receipt in tuple(self.receipts.items()):
                    if receipt.pending_event==previous['token']:
                        self.receipts.pop(key);bridge._sent.pop(key,None)
        # Same original Mall/effect restore contract; no independent inventory
        # or resource store is created for a lifecycle-only change.
        restore=getattr(owner.mall,'_restore',None)
        if callable(restore):restore()
        for event in result['events']:
            row=copy.deepcopy(event);name=row.pop('event','career_puppet_lifecycle')
            self._log(name,**row)
        self.last_completion=complete('puppet',owner,self,before,proposal,(commit_id,),action=action)
        return result
    def poll_step(self,kind,*,action=None,write_id=None):
        """一次原动作只执行一项生命周期提交，返回回包和完成凭据。"""
        from native_career_action_read import active,now
        from native_tangmen_boundary import begin,complete
        self._thread();self.last_completion=None
        if not self.enabled()or not self.c.scene_ready or self._motion_pending():return [],None
        owner=self.c.dungeon
        if action is not active(owner):raise ValueError('伙伴步骤必须属于原动作')
        if kind=='bind':
            before=begin(owner,action);bridge=self._ensure(reset_scene=False)
            if bridge is None:return [],None
            self.last_completion=complete('puppet-bind',owner,self,before,bridge,action=action)
        else:
            bridge=self.bridge
            if bridge is None:raise ValueError('伙伴步骤须先完成原场景绑定')
            if kind=='reset':self._reset_scene(bridge)
            elif kind=='ack':
                receipt=self.receipts[write_id]
                # 过期回执留给独立expiry步骤消费，不能认证为已送达。
                self._commit(bridge,bridge.prepare_transport(receipt))
            elif kind=='expiry':
                branch=(bridge.controller.state or{}).get(NAMESPACE,{}).get('4',{})
                pending=branch.get('pending');at=now(owner)
                if(pending and at>=pending['expires']or any(r.get('state')=='awaiting_original_owner'
                        and at>=r['expires']for r in branch.get('requests',()))):
                    self._commit(bridge,bridge.prepare_tick(self._event('expiry')))
            elif kind=='ground':self._commit(bridge,bridge.prepare_ground(self._event('ground')))
            else:raise ValueError('未知伙伴生命周期步骤')
        packets=[] if self.last_completion is None or kind=='bind' else list(self.last_completion.proof.plan.packets)
        return packets,self.last_completion
    def _retry_ack(self,bridge):
        for write_id,receipt in tuple(self.receipts.items()):
            try:self._commit(bridge,bridge.prepare_transport(receipt))
            except OSError as exc:
                self._log('career_puppet_transport_ack_deferred',write_id=write_id,error=repr(exc),sent=True,resend=False)
                return False
            except ValueError as exc:
                self._log('career_puppet_transport_ack_unavailable',write_id=write_id,reason=str(exc),sent=True,resend=False)
                pending=(bridge.controller.state or{}).get(NAMESPACE,{}).get('4',{}).get('pending')
                if(pending and pending['token']==receipt.pending_event and bridge.owner.clock()>=pending['expires']):
                    # Original5s transport lease expired. Discard this local
                    # retry reference,then let the original lifecycle expire
                    # and explicitly resync;never call it delivered/ready.
                    self.receipts.pop(write_id,None);continue
                return False
            self.receipts.pop(write_id,None)
        return True
    def poll(self):
        if self.closed:return[]
        from native_career_action_read import active
        if active(self.c.dungeon)is not None:
            raise ValueError('原动作须逐项调用伙伴poll_step')
        self._thread()
        if not self.enabled()or not self.c.scene_ready or self._motion_pending():return[]
        try:
            bridge=self._ensure()
            if bridge is None:return[]
            if self.receipts and not self._retry_ack(bridge):return[]
            branch=(bridge.controller.state or{}).get(NAMESPACE,{}).get('4',{})
            pending=branch.get('pending');now=bridge.owner.clock()
            requests=branch.get('requests',())
            if(pending and now>=pending['expires']or any(r.get('state')=='awaiting_original_owner'and now>=r['expires']for r in requests)):
                self._commit(bridge,bridge.prepare_tick(self._event('expiry')))
            p=bridge.prepare_ground(self._event('ground'))
            if p is not None:self._commit(bridge,p)
            return list(bridge.pending_outbox())
        except (ValueError,OSError)as exc:
            self._log('career_puppet_runtime_pending',reason=str(exc),no_native_success_claim=True)
            return[]
    def on_ground_sample(self):return self.poll()
    def send_one(self,connection,packet,*,action=None):
        """原socket成功发送独立完成，ACK存档交给后续单步。"""
        from native_tangmen_boundary import begin,complete
        self._thread();self.last_completion=None
        if self.bridge is None:return False,None
        owner=self.bridge.owner;before=begin(owner,action)
        claimed=self.send_owned_response(connection,packet,defer_ack=True)
        if not claimed:return False,None
        pending=self.bridge.controller.state[NAMESPACE]['4']['pending']
        receipt=next(r for r in self.receipts.values()if r.packet==packet and r.pending_event==pending['token'])
        self.last_completion=complete('puppet-send',owner,self,before,receipt,
            (receipt.write_id,receipt.packet,receipt.pending_event,receipt.at),action=action)
        return True,self.last_completion
    def send_owned_response(self,connection,packet,*,defer_ack=False):
        """True only when replacing the one original send for sealed type9."""
        self._thread()
        if connection is not self.connection:raise ValueError('Foreign puppet transport connection')
        if not self.enabled()or self.bridge is None:return False
        if(type(packet)is not bytes or len(packet)<23 or int.from_bytes(packet[4:8],'big')!=0xda3
           or packet[22]!=9 or int.from_bytes(packet[12:20],'big')!=self.c.role['actor_id']):return False
        bridge=self.bridge
        from native_career_action_read import active
        if active(bridge.owner)is not None and not defer_ack:
            raise ValueError('伙伴发送动作必须分开结算ACK存档')
        if not bridge.owns_packet(packet):return False
        # sendall OSError is deliberately outside ACK recovery: the original
        # LocalServer connection handler must see the actual send failure.
        receipt=bridge.send_packet(connection,packet)
        self.receipts[receipt.write_id]=receipt
        if not defer_ack and not self._motion_pending():self._retry_ack(bridge)
        return True
    def augment(self,context,**kwargs):
        self._thread()
        if not self.enabled()or self.bridge is None:return copy.deepcopy(context)
        return self.bridge.augment(context,**kwargs)
