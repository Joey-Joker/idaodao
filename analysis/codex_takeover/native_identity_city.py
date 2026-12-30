"""Original main city / role selection / finite connected work adapter.

Root installs typed city state, private-scene lifecycle and normal Travel3FD
callback. This module never changes core identity talents, wallets or game code.
"""
import copy,hashlib,math,time,uuid
import identity_city as rules
import identity_city_protocol as wire
from native_purchase_store import PurchaseError

EXITS=frozenset((0x4e2f,0xcab,0x5079))
REQUESTS=wire.REQUESTS|EXITS;ERROR=-120008
STATIONARY_POLICY='offline-city-verified-stationary-online-v1'
SAMPLE_ACTIVITY_QUIET_SECONDS=1.01 # Strictly greater than global1s freshness.
STALE_STORE_CONFLICT='角色存档已在其他会话更新，请重新登录。'

class City:
    def __init__(self,host,*,terrain=None,monotonic=time.monotonic,enter=None):
        self.h=host;self.c=host.c;self.terrain=terrain or getattr(getattr(self.c,'world_mobs',None),'terrain',None)
        self.mono=monotonic;self.enter=enter;self.session=uuid.uuid4().hex
        self.pending=None;self.ground=None;self.elapsed=0.;self.last_tick=self.mono()
        self.activity_revision=0;self.activity_at=None;self._anchor=None;self.work_paused=False
    @property
    def state(self):return rules.validate_state(self.h.state['activities'].get('city',rules.initial_state()))
    def _identity(self,state):
        rules.validate_state(state);new=copy.deepcopy(self.h.state);new['activities']['city']=copy.deepcopy(state);return new
    def _save(self,state):
        proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(state)
        self.h.mall.store._commit(proposed);self.h.mall._restore()
    def _commit(self,state,operation,command,inner,response):
        return self.h._commit('city_'+operation,command,inner,self.h._plan(self._identity(state),response=list(response)))
    def _packets(self):return rules.packets(self.state)
    def _ready(self):self.h._ready()
    def _scope(self):
        self._ready();context=self.h.mall.store.state.travel.get('instance')
        if(not context or context['plane_id']!=rules.MAP or context['map_id']!=rules.MAP
            or context['id']!=self.c.instance_id or self.c.travel.location['map_id']!=rules.MAP):
            raise ValueError('请进入自己的风起武林剧本主城后工作')
        if not self.c.npcs.scene or self.terrain is None:raise ValueError('市井真实场景尚未就绪')
        return dict(owner=self.h.mall.actor,scene=self.c.npcs.scene,map_id=rules.MAP)
    def _sample(self):
        scope=self._scope();sample=self.terrain.player_sample(scope['scene'],scope['owner'],scope['map_id'])
        if not sample:raise ValueError('市井需要当前原客户端真实位置')
        return sample
    def _same(self,job):
        try:scope=self._scope()
        except ValueError:return False
        return all(job.get(k)==v for k,v in scope.items())
    def _near(self,work_id,ground=None,*,sample=None):
        source=rules.catalog().job(work_id);p=source['point'];sample=self._sample()if sample is None else sample;position=sample['physical_position']
        if sample['position'][3]!=p['layer']:raise ValueError('不在原工作区域层')
        distance=(position[0]-p['x'])**2+(position[1]-p['y'])**2
        if ground is not None:distance+=(position[2]-ground['physical_z'])**2
        if distance>int(source['original']['check_range'])**2:raise ValueError('请靠近原市井工作地点')
        return sample
    def observe_activity(self,mid,inner):
        """Validate own accepted motion/cast input, then revoke fallback only.

        Root invokes4/C after MovementState.observe succeeds and172 before
        identity dispatch. No new position is trusted here. Malformed/foreign
        frames returnFalse without changing the stationary capability.
        """
        if mid not in(0x4,0xc,0x172)or not isinstance(inner,(bytes,bytearray)):return False
        try:
            if len(inner)<28 or int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:return False
            if mid==0x172:
                from skill_protocol import decode_cast_request
                r=decode_cast_request(inner)
                if not all(math.isfinite(r[k])for k in('caster_direction','caster_level_direction')):return False
            else:
                from native_movement_state import MovementState
                # Independent parsing into a throwaway state: the real movement
                # object was already updated by its owner, never by this hook.
                MovementState(self.h.mall.actor,(0,0,0,0)).observe(mid,inner)
        except (ValueError,TypeError,OverflowError):return False
        self.activity_revision+=1;self.activity_at=self.mono();self._anchor=None;self.work_paused=True;self.last_tick=self.mono()
        return True
    def _activity_quiet(self):
        return self.activity_at is None or self.mono()-self.activity_at>SAMPLE_ACTIVITY_QUIET_SECONDS
    def _movement(self):
        from native_movement_state import MovementState
        m=getattr(self.c,'movement',None)
        if not isinstance(m,MovementState)or m.actor!=self.h.mall.actor:return None
        return m
    def _grant_anchor(self,job,sample):
        m=self._movement()
        if m is None or not self._activity_quiet():self._anchor=None;return
        self._anchor=dict(owner=job['owner'],scene=job['scene'],map_id=job['map_id'],instance=self.c.instance_id,
            session=self.session,nonce=str(getattr(self.c,'session_nonce',self.session)),token=job['token'],work_id=job['work_id'],
            movement=m,fingerprint=(m.position,m.path_id,m.sampled),revision=self.activity_revision,
            native_position=tuple(sample['position']))
    def _anchor_matches(self,job):
        a=self._anchor;m=self._movement()
        return bool(a and m is not None and a['movement']is m and a['fingerprint']==(m.position,m.path_id,m.sampled)
            and a['revision']==self.activity_revision and a['instance']==self.c.instance_id
            and a['session']==self.session and a['nonce']==str(getattr(self.c,'session_nonce',self.session))
            and all(a[k]==job[k]for k in('owner','scene','map_id','token','work_id')))
    def initial(self):
        state=self.state
        # D47 may be retransmitted after work starts. Only a genuinely stale
        # session/scene revokes work; ordinary same-scene full initialization
        # must not cancel a verified round from this exact live session.
        if any(r['job'].get('status')=='running'and(r['job'].get('session')!=self.session or not self._same(r['job']))for r in state['roles'].values()):
            return self.close()+self._packets()
        advanced=rules.advance(state,int(self.h.clock()))
        if advanced!=state:self._save(advanced)
        return self._packets()
    def _replay(self,command,inner):
        operation={'city_select':'select','city_attributes':'attributes','city_work_start':'work_start',
            'city_work_stop':'work_stop','city_work_reward':'work_reward','city_exit_reset':'exit_reset'}.get(command['action'])
        if operation is None:return None
        previous=self.h.tx.previous('city_'+operation,command,inner)
        if previous is None:return None
        # Never visually restore old private currency, workstate or energy on
        # replay. Only original ACK plus the current authoritative full state.
        ack={0x8ad8,0x8af9,0x8b3c,0x8b3e,0x8b40,0x8af3}
        return [p for p in previous if int.from_bytes(p[4:8],'big')in ack]+self._packets()
    def _select(self,command,inner):
        self._ready()
        if command['juben_id']!=rules.SCRIPT:raise ValueError('原市井剧本不存在')
        if self.h.mall.store.state.travel.get('instance'):raise ValueError('请先退出当前私有场景后选角')
        if command['action']=='city_attributes':
            state=rules.attributes(self.state,command['npc_id'],command['attributes'],int(self.h.clock()));mid=0x8ad8;op='attributes'
        else:state=rules.select(self.state,command['npc_id'],int(self.h.clock()));mid=0x8af9;op='select'
        return self._commit(state,op,command,inner,[wire.result(mid,juben_id=rules.SCRIPT,npc_id=command['npc_id']),*rules.packets(state)])
    def _enter(self,command,inner):
        self._ready();state=self.state;r=rules.current(state)
        if sum(r['attributes'])!=15:raise ValueError('请先按原规则分配全部15点市井属性')
        if command['reserved']!=0:raise ValueError('原市井进入占位参数无效')
        nonce=getattr(self.c,'session_nonce',self.session);token=hashlib.sha256(str(nonce).encode()+b'\0city-enter\0'+inner).hexdigest()
        progress=self.h.mall.store.state.travel;context=progress.get('instance')
        if context:
            if context['plane_id']==rules.MAP and token in progress['history']:
                return [wire.result(0x8ada,juben_id=rules.SCRIPT,npc_id=state['selected']),*self._packets()]
            if progress.get('pending',{} )and progress['pending']['token']==token:return []
            raise ValueError('请先退出当前私有场景')
        if progress.get('pending'):raise ValueError('地图加载中，请稍候')
        transfer=rules.catalog().transfer
        # Exact original transfer has noZ: use existing Travel3FD loading0,
        # followed by trusted actual loaded-scene terrain grounding. Work is
        # blocked until actual actor + original work-point terrain are ready.
        target=dict(map_id=rules.MAP,x=int(transfer['PosX']),y=int(transfer['PosY']),z=0,layer=0,
            direction=math.radians(int(transfer['Direction'])))
        instance=int.from_bytes(hashlib.sha256(b'city-instance\0'+token.encode()).digest()[:8],'big')or 1
        context=dict(id=instance,plane_id=rules.MAP,map_id=rules.MAP,origin=copy.deepcopy(self.c.travel.location),
            location=copy.deepcopy(target),created=int(self.h.clock()),phase='loading',session=str(nonce),hp={},dead=[],casts=[])
        callback=self.enter or getattr(self.c.travel,'change_instance',None)
        if not callable(callback):raise ValueError('市井原3FD私有场景入口尚未接线')
        packets=callback(target,context,token,[wire.result(0x8ada,juben_id=rules.SCRIPT,npc_id=state['selected'])])
        self.h.emit('identity_city_entered',policy=rules.POLICY,plane=rules.MAP,juben=rules.SCRIPT,npc=state['selected'],
            original_quest_completion=False,loading_z='original-transfer-absent-requires-native-ground')
        return packets
    def _prepare(self,command,inner):
        scope=self._scope();sample=self._near(command['work_id']);source=rules.catalog().job(command['work_id'])
        if self.pending:
            if self.pending['inner']==inner:return []
            raise ValueError('原市井工作位置验证中')
        token=uuid.uuid4().hex
        # Build and validate complete pure start before requesting navigation.
        rules.start(self.state,command['work_id'],command['work_time'],int(self.h.clock()),owner=scope['owner'],scene=scope['scene'],session=self.session,token=token)
        terrain_token=self.terrain.request(scope['scene'],scope['owner'],scope['map_id'],[source['point']],sample['position'][2])
        if not terrain_token:raise ValueError('原市井工作导航验证不可用，未耗精力')
        self.pending=dict(scope,token=token,command=command,inner=inner,terrain_token=terrain_token,deadline=self.mono()+15)
        return []
    def _build(self,job,answer):
        if not self._same(job):raise ValueError('市井位置验证期间场景已改变')
        rows=answer.get('points',[])
        if(answer.get('scene')!=job['scene']or ('actor'in answer and answer['actor']!=str(job['owner']))
            or ('map_id'in answer and answer['map_id']!=job['map_id'])or len(rows)!=1 or rows[0].get('key')!='work'or rows[0].get('ok')is not True):
            raise ValueError('原市井工作地面验证失败')
        ground=rows[0]
        if type(ground.get('wire_z'))is not int or type(ground.get('physical_z'))not in(int,float)or not math.isfinite(ground['physical_z']):
            raise ValueError('原市井工作高度无效')
        sample=self._near(job['command']['work_id'],ground)
        if not self._activity_quiet():raise ValueError('刚收到移动或技能输入，请站定后等待新的原生位置采样再工作')
        state=rules.start(self.state,job['command']['work_id'],job['command']['work_time'],int(self.h.clock()),
            owner=job['owner'],scene=job['scene'],session=self.session,token=job['token'])
        out=self._commit(state,'work_start',job['command'],job['inner'],[wire.result(0x8b3c),*rules.packets(state)])
        self.ground=copy.deepcopy(ground);self.elapsed=0.;self.last_tick=self.mono();self.work_paused=False
        self._grant_anchor(rules.current(state)['job'],sample)
        self.h.emit('identity_city_work_started',policy=rules.POLICY,token=job['token'],work=job['command']['work_id'],unit_seconds=60,
            original_ui_unit='minutes',original_server_settlement_recovered=False,main_wallet_grant=False,stationary_policy=STATIONARY_POLICY)
        return out
    def _stop(self,command=None,inner=None):
        self._anchor=None;self.work_paused=False
        state=self.state
        if not state['selected']:return []
        r=rules.current(state);job=r['job']
        if not job:
            if command is not None:raise ValueError('尚无进行中的市井工作')
            return []
        if command and(command['work_id']!=job['work_id']or command['manual_check']not in(0,1)):raise ValueError('停止市井工作参数无效')
        out=rules.stop(state,int(self.h.clock()))
        if command is not None:
            packets=self._commit(out,'work_stop',command,inner,[wire.result(0x8b3e),*rules.packets(out)])
        else:
            if out!=state:self._save(out)
            packets=rules.packets(out)
        self.ground=None;self.elapsed=0.;self.last_tick=self.mono();return packets
    def close(self):
        self.pending=None
        try:return self._stop()
        except PurchaseError as error:
            if str(error)!=STALE_STORE_CONFLICT:raise
            self._anchor=None;self.work_paused=False;self.ground=None
            self.elapsed=0.;self.last_tick=self.mono()
            return []
    def _reward(self,command,inner):
        self._scope();q=rules.reward(self.state,command['work_id'],int(self.h.clock()))
        out=self._commit(q['state_after'],'work_reward',command,inner,[wire.result(0x8b40),*rules.packets(q['state_after'])])
        self.h.emit('identity_city_work_rewarded',**q['metadata'],private_currency=q['private_currency'],skill_points=q['skill_points'])
        return out
    def _exit(self,mid,inner):
        """Original generic private-plane return; independent of HB catalog."""
        from static.travel.travel_protocol import decode_return,return_response
        from static.dungeons.entry_protocol import decode_waypoint_instance
        from static.dungeons.designer_event_protocol import decode_loadpro_exit
        if mid==0x4e2f:decode_return(inner,self.h.mall.actor)
        elif mid==0xcab:command=decode_waypoint_instance(inner,self.h.mall.actor,leave=True)
        else:decode_loadpro_exit(inner,self.h.mall.actor)
        token=self._exit_token(inner)
        travel=self.h.mall.store.state.travel
        if token in travel['history']:
            self.h.mall.store.assert_current_save()
            return [return_response(0 if travel['history'][token]=='complete'else ERROR)]if mid==0x4e2f else[]
        context=travel.get('instance')
        if not context or context['plane_id']!=rules.MAP or context['map_id']!=rules.MAP:return None
        if mid==0xcab and command['target_map_id']not in(0,context['origin']['map_id']):raise ValueError('市井退出只能回到自己的原入口地图')
        if travel.get('pending'):raise ValueError('地图加载中，等待完成或原超时回退')
        callback=self.enter or getattr(self.c.travel,'change_instance',None)
        if not callable(callback):raise ValueError('原市井返回地图接口尚未接线')
        stopped=self.close() # No new fee; earned>=5 remains claimable.
        ack=[return_response(0)]if mid==0x4e2f else[]
        out=callback(copy.deepcopy(context['origin']),None,token,ack)
        self.h.emit('identity_city_exited',policy=rules.POLICY,original_reset=False,progress_retained=True)
        return stopped+out
    def _exit_token(self,inner):
        return hashlib.sha256(str(getattr(self.c,'session_nonce',self.session)).encode()+b'\0city-exit\0'+inner).hexdigest()
    def owns_exit_receipt(self,mid,inner):
        """Root may route a completed City exit before the generic HB handler.

        After returning, city_scene() is false. Only the exact same own-role
        request with a durable City-specific travel receipt is claimed here.
        Full original packet decoding still occurs in handle_request/_exit.
        """
        if mid not in EXITS or not isinstance(inner,(bytes,bytearray))or len(inner)<28:return False
        if(int.from_bytes(inner[:4],'big')!=len(inner)or int.from_bytes(inner[4:8],'big')!=mid
            or int.from_bytes(inner[24:28],'big')!=mid or int.from_bytes(inner[16:24],'big')!=self.h.mall.actor):return False
        return self._exit_token(inner)in self.h.mall.store.state.travel['history']
    def poll_replies(self):
        packets=[]
        if self.pending:
            job=self.pending
            if not self._same(job)or self.mono()>job['deadline']:
                self.pending=None;return [wire.failure(job['command'],ERROR)]
            answer=self.terrain.take(job['terrain_token'])
            if answer is not None:
                self.pending=None
                try:packets+=self._build(job,answer)
                except ValueError as error:
                    self.h.emit('identity_city_rejected',action='work_ground',reason=str(error));packets.append(wire.failure(job['command'],ERROR))
        state=self.state
        if not state['selected']:return packets
        r=rules.current(state);job=r['job'];now=int(self.h.clock())
        if job.get('status')=='running':
            try:
                if job['session']!=self.session or not self._same(job)or self.ground is None:raise ValueError('city disconnected work scope')
                if self._anchor is not None and not self._anchor_matches(job):
                    self._anchor=None;self.activity_at=self.mono();self.work_paused=True
                sample=self.terrain.player_sample(job['scene'],job['owner'],job['map_id'])
                if sample is not None:
                    self._near(job['work_id'],self.ground,sample=sample)
                    if not self._activity_quiet():
                        self._anchor=None;self.work_paused=True;self.last_tick=self.mono();return packets
                    self._grant_anchor(job,sample)
                    if self.work_paused:
                        # First renewed sample starts a new measured interval;
                        # never backfill time spent waiting for native evidence.
                        self.work_paused=False;self.last_tick=self.mono();return packets
                elif not self._anchor_matches(job):
                    self._anchor=None;self.work_paused=True;self.last_tick=self.mono();return packets
            except ValueError:return packets+self._stop()
            mono=self.mono();self.elapsed+=max(0.,min(2.,mono-self.last_tick));self.last_tick=mono
            units=min(int(self.elapsed//rules.UNIT_SECONDS),job['requested']-job['completed'])
            if units:
                after=rules.accrue(state,job['token'],units,now)
                self._save(after);self.elapsed-=units*rules.UNIT_SECONDS;packets+=rules.packets(after)
                if rules.current(after)['job'].get('status')!='running':self._anchor=None
            return packets
        # Recovery is lazy and independent from E11 vitality. Full energy's
        # timestamp need not generate per-second disk commits.
        if any(row['energy']<300 for row in state['roles'].values()):
            after=rules.advance(state,now)
            if after!=state:self._save(after);packets+=rules.packets(after)
        self.last_tick=self.mono();return packets
    def handle_request(self,mid,inner):
        if mid not in REQUESTS:return None
        command=None
        try:
            if mid in EXITS:return self._exit(mid,inner)
            command=wire.decode_request(mid,inner,self.h.mall.actor);previous=self._replay(command,inner)
            if previous is not None:return previous
            action=command['action']
            if action in('city_query','city_work_info'):
                self._ready();state=self.state;after=rules.advance(state,int(self.h.clock()))
                if after!=state:self._save(after)
                return self._packets()
            if action in('city_select','city_attributes'):return self._select(command,inner)
            if action=='city_enter':return self._enter(command,inner)
            if action=='city_work_start':return self._prepare(command,inner)
            if action=='city_work_stop':self._scope();return self._stop(command,inner)
            if action=='city_work_reward':return self._reward(command,inner)
            if action=='city_exit_reset':
                self._ready()
                if command['flag']!=0 or command['juben_id']!=rules.SCRIPT or command['npc_id']!=self.state['selected']:
                    raise ValueError('离线主城保留进度，不允许重置剧本重复领取精力或奖励')
                return self._commit(self.state,'exit_reset',command,inner,[wire.result(0x8af3,juben_id=rules.SCRIPT,npc_id=command['npc_id']),*self._packets()])
            raise ValueError('原完整剧情重置/AI/社交与通关奖励尚未恢复，不伪造完成')
        except ValueError as error:
            self.h.emit('identity_city_rejected',action=command.get('action')if command else'parse',reason=str(error))
            if mid in EXITS:
                from static.travel.travel_protocol import return_response
                return [return_response(ERROR)]if mid==0x4e2f else[]
            if command and command['mid']not in(0x8ad5,0x8b39):return [wire.failure(command,ERROR)]
            return self._packets()
