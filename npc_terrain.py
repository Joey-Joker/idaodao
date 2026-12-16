"""Thread-safe terrain sampling and scoped original instance-exit UI context."""
import copy,math,threading,time,uuid
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

HEIGHT_QUERY_SECONDS = 8

def route_bridge_message(terrain,message):
    """Forward only typed results from the owned script to the shared bridge."""
    if terrain is None or type(message)is not dict or message.get('type')!='send':return False
    payload=message.get('payload')
    if type(payload)is not dict or payload.get('kind') not in ('npc_height_result','npc_player_sample','boss_intro_camera_result','world_mob_name_result','identity_context_result','identity_supply_ui_result','fashion_placement_result'):return False
    return terrain.receive(payload)

def _display_hit(detail):
    from native_dungeon_damage import damage_parts
    hit=dict(amount=detail['damage'],critical=detail['critical'])
    parts=damage_parts((detail,))
    if parts:hit['extra'],hit['weather']=parts
    return hit

def show_committed_damage(terrain,scope,plans,*,when_native_record_missing=False,native_packets=()):
    if not isinstance(terrain,TerrainBridge):return False
    actor,map_id,scene,_=scope
    plans=[plan for plan in plans if plan['damage']>0]
    native=Counter()
    if plans and native_packets:
        from native_dungeon_packets import npc_damage_feedback
        sources={plan['caster'] for plan in plans}
        for packet in native_packets:
            if packet[4:8]!=b'\x00\x00\x01\x5f':continue
            caster=int.from_bytes(packet[16:24],'big')
            if caster not in sources or caster!=actor and (caster>>48)&15!=2:continue
            for hit in npc_damage_feedback(packet,caster):
                native[(caster,hit['target'],hit['amount'],hit['current_hp'],hit['critical'])]+=1
    hits=[];fallback=[]
    for plan in plans:
        caster=plan['caster'];target=str(plan['target'])
        details=[detail for detail in plan['hits'] if detail['damage']>0]
        # Some accepted native actions still carry one total HP row. Match that
        # row once, then expand its missing presentation into individual hits.
        total_key=(caster,target,plan['damage'],plan['new_hp'][0],any(detail['critical'] for detail in plan['hits']))
        if native[total_key]:
            native[total_key]-=1
            hit=dict(target=target,amount=plan['damage'],current_hp=plan['new_hp'][0],critical=total_key[-1])
            if len(details)>1 or details[0]['critical']!=total_key[-1]:
                hit['display_hits']=[_display_hit(detail) for detail in details]
            else:
                hit.update(_display_hit(details[0]))
            if caster!=actor:hit['source']=str(caster)
            fallback.append(hit)
            continue
        for detail in details:
            hit=dict(target=target,**_display_hit(detail))
            hp=detail['new_hp']
            if native:
                key=(caster,target,hit['amount'],hp,hit['critical'])
                if native[key]:
                    native[key]-=1
                    hit['current_hp']=hp
                    if caster!=actor:hit['source']=str(caster)
                    fallback.append(hit)
                    continue
            if when_native_record_missing:
                hit['current_hp']=hp
                if caster!=actor:hit['source']=str(caster)
            elif caster!=actor:
                # 直接跳字归属玩家，伤害加深样式仍按实际施法者判断。
                hit['other_caster']=True
            hits.append(hit)
    queued=bool(hits) and terrain.show_damage_numbers(scene,actor,map_id,hits,
        when_native_record_missing=when_native_record_missing)
    if fallback:queued=terrain.show_damage_numbers(scene,actor,map_id,fallback,when_native_record_missing=True) or queued
    return queued

def show_native_damage_if_missing(terrain,scope,packet,*,owned_source=None):
    if not isinstance(terrain,TerrainBridge):return
    from native_dungeon_packets import npc_damage_feedback
    actor,map_id,scene,_=scope
    caster=actor
    if owned_source is not None and (owned_source>>48)&15==2 and int.from_bytes(packet[16:24],'big')==owned_source:
        caster=owned_source
    hits=npc_damage_feedback(packet,caster)
    if caster!=actor:
        for hit in hits:hit['source']=str(caster)
    if hits:terrain.show_damage_numbers(scene,actor,map_id,hits,when_native_record_missing=True)

class TerrainBridge:
    def __init__(self,clock=time.monotonic):
        self.clock=clock;self.lock=threading.Lock();self.sender=None;self.waiting={};self.results={}
        self.context=None;self.latest_player=None;self.context_send_lock=threading.Lock()
        self.player_history=None;self.history_nonce=None
        self.instance_ui_context=None
        self.intros=None
        self.world_names=None
        self.identity_context=None
        self.supply_ui=None
        self.fashion_placement=None
    def enable_fashion_placement(self):
        from fashion_placement_bridge import FashionPlacementBridge
        if self.fashion_placement is None:self.fashion_placement=FashionPlacementBridge(self)
        return self.fashion_placement
    def enable_supply_ui(self,*,wall_clock=time.time):
        from identity_supply_ui_bridge import SupplyUIBridge
        if self.supply_ui is None:self.supply_ui=SupplyUIBridge(self,clock=wall_clock)
        return self.supply_ui
    def enable_identity_context(self):
        from identity_context_bridge import IdentityContextBridge
        if self.identity_context is None:self.identity_context=IdentityContextBridge(self,timeout=3,freshness=2)
        return self.identity_context
    def enable_world_names(self):
        from world_mob_name_bridge import WorldMobNameBridge
        if self.world_names is None:self.world_names=WorldMobNameBridge(self)
        return self.world_names
    def enable_intros(self):
        from native_dungeon_intro_bridge import IntroBridge
        if self.intros is None:self.intros=IntroBridge(self)
        return self.intros
    def bind(self,sender):
        if self.identity_context:self.identity_context.revoke()
        if self.supply_ui:self.supply_ui.revoke()
        with self.context_send_lock:
            history=self.player_history
            with history.lifecycle if history is not None else nullcontext():
                with self.lock:
                    self.sender=sender;self.latest_player=None
                    if history is not None:
                        history.begin_epoch(tuple(self.context[k]for k in ('scene','actor','map_id')))
                        self.history_nonce=uuid.uuid4().hex
                    context=self._sample_context()
                    instance_ui_context=self.instance_ui_context
            if sender is not None and context is not None:
                try:sender({'type':'npc_scene_context','payload':dict(context)})
                except Exception:return False
            if sender is not None and instance_ui_context is not None:
                try:sender({'type':'instance_ui_context','payload':dict(instance_ui_context)})
                except Exception:return False
        return True
    def _sample_context(self):
        if self.context is None:return None
        return dict(self.context,history_nonce=self.history_nonce)if self.player_history is not None else dict(self.context)
    def enable_player_history(self,scene,actor,map_id):
        """单场机关按需接收历史；普通latest读取保持原契约。"""
        from npc_position_history import PositionHistory
        context=self._context(scene,actor,map_id)
        with self.context_send_lock:
            with self.lock:
                if self.context!=context:raise ValueError('位置历史要求当前场景')
                if self.player_history is not None:return self.player_history
                history=PositionHistory(clock_ns=lambda:round(self.clock()*1_000_000_000))
                history.begin_epoch((scene,context['actor'],map_id))
                self.player_history=history;self.history_nonce=uuid.uuid4().hex;self.latest_player=None
                payload=self._sample_context();sender=self.sender
            if sender is not None:
                try:sender({'type':'npc_scene_context','payload':payload})
                except Exception:pass
        return history
    def restart_player_history(self,history,write_store):
        """原Store先提交暂停/换输入代际，再等待新来源样本重锚。"""
        with self.context_send_lock,history.lifecycle:
            with self.lock:
                if history is not self.player_history:raise ValueError('位置历史不属于当前场景')
            # Store校验可能读player_sample；此处不持桥锁，接收也继续运行。
            result=write_store()
            with self.lock:
                history.begin_epoch(tuple(self.context[k]for k in ('scene','actor','map_id')))
                self.history_nonce=uuid.uuid4().hex;self.latest_player=None
                payload=self._sample_context();sender=self.sender
            if sender is not None:
                try:sender({'type':'npc_scene_context','payload':payload})
                except Exception:pass
        return result
    def set_instance_ui(self,scene,actor,instance,map_id=10940,*,expanded=False):
        """Arm the original exit control only after an audited active-map D47."""
        from native_instance_events import logic_id
        if expanded:
            from native_all_instance_events import logic_id
        event=logic_id(map_id)
        base=self._context(scene,actor,map_id)
        if uuid.UUID(scene).hex!=scene:raise ValueError('Instance UI scene UUID')
        if type(instance) is not int or not 0<instance<2**64:raise ValueError('Instance UI identity')
        context=dict(active=True,**base,logic_id=event,instance=str(instance))
        with self.context_send_lock:
            with self.lock:
                if self.context!=base:raise ValueError('Instance UI requires current scene')
                self.instance_ui_context=context;sender=self.sender
            if sender is None:return False
            try:sender({'type':'instance_ui_context','payload':dict(context)})
            except Exception:return False
        return True
    def clear_instance_ui(self):
        with self.context_send_lock:
            with self.lock:
                previous=self.instance_ui_context;self.instance_ui_context=None;sender=self.sender
            if previous is not None and sender is not None:
                try:sender({'type':'instance_ui_context','payload':None})
                except Exception:pass
    @staticmethod
    def _context(scene,actor,map_id):
        if type(scene) is not str or not 1<=len(scene)<=128:raise ValueError('NPC scene context')
        if type(actor) not in (int,str):raise ValueError('NPC actor context')
        value=str(actor)
        if not value.isascii() or not value.isdecimal() or not 0<int(value)<2**64:raise ValueError('NPC actor context')
        if type(map_id) is not int or not 0<map_id<2**31:raise ValueError('NPC map context')
        return dict(scene=scene,actor=str(int(value)),map_id=map_id)
    def activate(self,scene,actor,map_id):
        """Bind physics samples to the current scene/role; send to game bridge."""
        context=self._context(scene,actor,map_id)
        if self.intros and self.context!=context:self.intros.revoke()
        if self.world_names and self.context!=context:self.world_names.revoke()
        if self.identity_context and self.context!=context:self.identity_context.revoke()
        if self.supply_ui and self.context!=context:self.supply_ui.revoke()
        with self.context_send_lock:
            history=self.player_history
            with history.lifecycle if history is not None else nullcontext():
                with self.lock:
                    revoke=self.context!=context and self.instance_ui_context is not None
                    if self.context!=context:
                        self.waiting.clear();self.results.clear();self.instance_ui_context=None
                        if history is not None:history.begin_epoch(None)
                        self.player_history=None;self.history_nonce=None
                    self.context=context;self.latest_player=None;sender=self.sender
                    payload=self._sample_context()
            if sender is None:return False
            try:
                if revoke:sender({'type':'instance_ui_context','payload':None})
                sender({'type':'npc_scene_context','payload':payload})
            except Exception:return False
        return True
    def deactivate(self):
        if self.intros:self.intros.revoke()
        if self.world_names:self.world_names.revoke()
        if self.identity_context:self.identity_context.revoke()
        if self.supply_ui:self.supply_ui.revoke()
        self.clear_instance_ui()
        with self.context_send_lock:
            history=self.player_history
            with history.lifecycle if history is not None else nullcontext():
                with self.lock:
                    if history is not None:history.begin_epoch(None)
                    self.player_history=None;self.history_nonce=None
                    self.context=None;self.latest_player=None;self.waiting.clear();self.results.clear();sender=self.sender
            if sender is not None:
                try:sender({'type':'npc_scene_context','payload':None})
                except Exception:pass
    def player_sample_record(self,scene,actor,map_id,*,fresh=True):
        """Return the accepted position with its bridge receive timestamp."""
        context=self._context(scene,actor,map_id)
        with self.lock:
            if self.context!=context or self.latest_player is None:return None
            received,payload=self.latest_player
            age=self.clock()-received
            if not 0<=age or fresh and age>1:return None
            return dict(received_at=received,sample=copy.deepcopy(payload))
    def player_sample(self,scene,actor,map_id,*,fresh=True):
        record=self.player_sample_record(scene,actor,map_id,fresh=fresh)
        return None if record is None else record['sample']
    def confirm_air_touchdown(self,scene,actor,map_id,point):
        """Request the original on-foot landing at a checked local terrain point."""
        context=self._context(scene,actor,map_id)
        if (point.get('ok') is not True or point.get('z_factor') not in (1,2)
            or any(type(point.get(k)) not in (int,float) or not math.isfinite(point[k])
                   for k in ('x','y','physical_z'))):return False
        payload=dict(context,**{k:point[k] for k in ('x','y','physical_z','z_factor')})
        with self.context_send_lock:
            with self.lock:
                if self.context!=context or self.sender is None:return False
                sender=self.sender
            try:sender({'type':'npc_air_touchdown','payload':payload})
            except Exception:return False
        return True
    def recheck_villa_height(self,scene,actor,point,layer):
        from housing_villa_catalog import MAP
        context=self._context(scene,actor,MAP)
        payload=dict(context,x=point['x'],y=point['y'],physical_z=point['physical_z'],layer=layer)
        with self.context_send_lock:
            with self.lock:
                if self.context!=context or self.sender is None:return False
                sender=self.sender
            try:sender({'type':'npc_villa_height_recheck','payload':payload})
            except Exception:return False
        return True
    def play_boss_voice(self,scene,actor,map_id,npc_actor,template,cue):
        context=self._context(scene,actor,map_id)
        payload=dict(context,npc_actor=str(npc_actor),template=template,
                     chat=cue.get('chat'),event=cue.get('event'),delay_ms=cue.get('delay_ms',0))
        with self.context_send_lock:
            with self.lock:
                if self.context!=context or self.sender is None:return False
                sender=self.sender
            try:sender({'type':'npc_boss_voice','payload':payload})
            except Exception:return False
        return True
    def show_damage_numbers(self,scene,actor,map_id,hits,*,when_native_record_missing=False):
        context=self._context(scene,actor,map_id)
        with self.context_send_lock:
            with self.lock:
                if self.context!=context or self.sender is None:return False
                sender=self.sender
            try:
                for offset in range(0,len(hits),64):
                    payload=dict(context,hits=hits[offset:offset+64])
                    if when_native_record_missing:payload['when_native_record_missing']=True
                    sender({'type':'npc_damage_numbers','payload':payload})
            except Exception:return False  # A detached presentation bridge cannot undo committed damage.
        return True
    def _receive_player(self,payload):
        with self.lock:
            if self.context is None or any(payload.get(k)!=v for k,v in self.context.items()):return False
            if type(payload.get('actor')) is not str or type(payload.get('map_id')) is not int:return False
            if 'placement_sequence'in payload:
                seq=payload['placement_sequence']
                if type(seq)is not int or not 0<seq<2**53:return False
                if self.latest_player is not None and seq<=self.latest_player[1].get('placement_sequence',0):return False
            position,physical,factor=(payload.get(k) for k in ('position','physical_position','z_factor'))
            if type(position) is not list or len(position)!=4 or any(type(v) is not int or not -2**31<=v<2**31 for v in position[:3]) or type(position[3]) is not int or not 0<=position[3]<=255:return False
            if type(physical) is not list or len(physical)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>2**31-1 for v in physical):return False
            if type(factor) is not int or factor not in (1,2):return False
            expected=[math.trunc(physical[0]),math.trunc(physical[1]),math.trunc(physical[2]/factor),position[3]]
            if position!=expected:return False
            status=payload.get('native_status')
            if status is not None:
                if type(status)is not dict or 'water'not in status or not set(status)<= {'water','battle','disguise','vip'}:return False
                water=status['water']
                if(type(water)is not dict or type(water.get('known'))is not bool or water.get('status_enum')!=24
                   or(type(water.get('value'))is not bool if water['known']else water.get('value')is not None)
                   or type(water.get('nodes'))is not int or not 0<=water['nodes']<=65
                   or type(water.get('bytes'))is not int or not 0<=water['bytes']<=16384
                   or type(water.get('age_ms',0))is not int or not 0<=water.get('age_ms',0)<=600
                   or type(water.get('reason'))is not str or len(water['reason'])>128):return False
                if 'battle'in status:
                    battle=status['battle']
                    if(type(battle)is not dict or type(battle.get('known'))is not bool
                       or type(battle.get('bytes'))is not int or not 0<=battle['bytes']<=2048
                       or type(battle.get('reason'))is not str or len(battle['reason'])>128):return False
                    if battle['known']:
                        if(type(battle.get('value'))is not bool or type(battle.get('actor_state'))is not int
                           or not -2**31<=battle['actor_state']<2**31
                           or battle['value']!=(battle['actor_state']==2)):return False
                    elif battle.get('value')is not None or battle.get('actor_state')is not None:return False
                if 'disguise'in status:
                    disguise=status['disguise']
                    if(type(disguise)is not dict or set(disguise)!={'known','value','encoded_byte','reason','bytes'}
                       or type(disguise['known'])is not bool
                       or type(disguise['bytes'])is not int or not 0<=disguise['bytes']<=4096
                       or type(disguise['reason'])is not str or len(disguise['reason'])>128):return False
                    if disguise['known']:
                        if(type(disguise['value'])is not bool or type(disguise['encoded_byte'])is not int
                           or not 0<=disguise['encoded_byte']<=255
                           or disguise['value']!=(disguise['encoded_byte']!=0xdb)):return False
                    elif disguise['value']is not None or disguise['encoded_byte']is not None:return False
                if 'vip'in status:
                    vip=status['vip']
                    if(type(vip)is not dict or type(vip.get('known'))is not bool
                       or type(vip.get('bytes'))is not int or not 0<=vip['bytes']<=16384
                       or type(vip.get('reason'))is not str or len(vip['reason'])>128):return False
                    if vip['known']:
                        if(type(vip.get('value'))is not bool or type(vip.get('actor'))is not str
                           or vip['actor']!=payload['actor'] or type(vip.get('endpoint'))is not dict
                           or (vip['value'] is True and (type(vip.get('valid_until_host')) is not int
                               or not 0<=vip['valid_until_host']<2**53))):return False
                    elif vip.get('value')is not None:return False
            # 保存已接收的落地序号，避免两次职业结算之间落地再跳被latest覆盖。
            # 此字段仅由桥生成；客户端不能提交或清除落地历史。
            payload=dict(payload)
            payload.pop('_owned_air_history',None)
            previous=self.latest_player[1].get('_owned_air_history',{}) if self.latest_player else {}
            air_history=dict(previous)
            received=self.clock()
            if payload.get('native_air') is not None:
                from native_air_fact import project as project_air
                try:
                    air=project_air(dict(scope=(int(payload['actor']),payload['map_id'],payload['scene'],0)),payload).get('original_native_is_air')
                except ValueError:
                    return False
                if air is not None:
                    if air and not previous.get('air'):
                        air_history['takeoff_at']=received
                    if air is False and previous.get('air') is True:
                        air_history['landing_sequence']=payload.get('placement_sequence',0)
                    air_history['air']=air
            if air_history:payload['_owned_air_history']=air_history
            if self.player_history is not None:
                if payload.get('history_nonce')!=self.history_nonce:return False
                sequence=payload.get('source_sequence')
                if type(sequence)is not int or not self.player_history.last_source_sequence<sequence<2**53:return False
                self.player_history.append_validated(payload,epoch=self.player_history.epoch,
                    received_ns=round(received*1_000_000_000),source_sequence=sequence)
            self.latest_player=(received,copy.deepcopy(payload))
        return True
    def request(self,scene,actor,map_id,points,seed_z,*,gather_group=None,reply_deadline=None):
        points=list(points)
        if not 1<=len(points)<=64:raise ValueError('terrain point count')
        if type(seed_z) is not int or not -2**31<=seed_z<2**31:raise ValueError('terrain seed')
        for p in points:
            if type(p['key']) is not str or not 1<=len(p['key'])<=64:raise ValueError('terrain key')
            if any(type(p[k]) is not int or not -2**31<=p[k]<2**31 for k in ('x','y')):raise ValueError('terrain XY')
            if type(p.get('layer',0)) is not int or not 0<=p.get('layer',0)<=255:raise ValueError('terrain layer')
        if reply_deadline is not None and (type(reply_deadline) not in (int,float) or not math.isfinite(reply_deadline)):
            raise ValueError('terrain reply deadline')
        request_id=uuid.uuid4().hex
        payload=dict(request_id=request_id,scene=str(scene),actor=str(actor),map_id=map_id,points=points,seed_z=seed_z)
        if gather_group is not None:payload['gather_group']=gather_group
        with self.lock:
            now=self.clock()
            for expired in [k for k,(deadline,_) in self.waiting.items() if now>=deadline]:
                self.waiting.pop(expired,None);self.results.pop(expired,None)
            if self.sender is None or reply_deadline is not None and now>=reply_deadline:return None
            if gather_group is not None:
                for existing,(_,query) in self.waiting.items():
                    if (query.get('gather_group')==gather_group and query.get('reply_deadline')==reply_deadline
                            and all(query.get(k)==v for k,v in payload.items() if k!='request_id')):
                        return existing
            if len(self.waiting)>=128:return None
            query=payload if reply_deadline is None else dict(payload,reply_deadline=reply_deadline)
            sender=self.sender;self.waiting[request_id]=(now+HEIGHT_QUERY_SECONDS,query)
        try:sender({'type':'npc_height_query','payload':payload})
        except Exception:
            with self.lock:self.waiting.pop(request_id,None)
            return None
        return request_id
    def receive(self,payload):
        if type(payload) is not dict:return False
        if payload.get('kind')=='fashion_placement_result':return bool(self.fashion_placement and self.fashion_placement.receive(payload))
        if payload.get('kind')=='world_mob_name_result':return bool(self.world_names and self.world_names.receive(payload))
        if payload.get('kind')=='identity_context_result':return bool(self.identity_context and self.identity_context.receive(payload))
        if payload.get('kind')=='identity_supply_ui_result':return bool(self.supply_ui and self.supply_ui.receive(payload))
        if payload.get('kind')=='boss_intro_camera_result':return bool(self.intros and self.intros.receive(payload))
        if payload.get('kind')=='npc_player_sample':return self._receive_player(payload)
        if payload.get('kind')!='npc_height_result':return False
        request_id=payload.get('request_id')
        with self.lock:
            pending=self.waiting.get(request_id)
            if pending is None:return False
            retain_until,original=pending
            if self.clock()>=min(retain_until,original.get('reply_deadline',retain_until)):return False
            if any(payload.get(k)!=original[k] for k in ('scene','actor','map_id')):return False
            rows=payload.get('points')
            if type(rows) is not list or len(rows)!=len(original['points']):return False
            expected={p['key']:p for p in original['points']};seen=set()
            for p in rows:
                if type(p) is not dict or p.get('key') not in expected or p['key'] in seen:return False
                seen.add(p['key']);source=expected[p['key']]
                if any(p.get(k)!=source[k] for k in ('x','y')) or type(p.get('ok')) is not bool:return False
                if 'layer' in p and (type(p['layer']) is not int or p['layer']!=source.get('layer',0)):return False
                if p['ok']:
                    if type(p.get('wire_z')) is not int or not -2**31<=p['wire_z']<2**31:return False
                    if type(p.get('physical_z')) not in (int,float) or not math.isfinite(p['physical_z']):return False
                    if p.get('z_factor') not in (1,2):return False
            # 原生取高按请求layer查询，回包只含XY/Z；在桥接边界恢复已绑定的楼层。
            self.results[request_id]=dict(payload,points=[dict(p,layer=expected[p['key']].get('layer',0)) for p in rows])
        return True
    def take(self,request_id):
        with self.lock:
            result=self.results.pop(request_id,None)
            if result is not None:self.waiting.pop(request_id,None);return result
            pending=self.waiting.get(request_id)
            if pending and self.clock()>=pending[0]:
                self.waiting.pop(request_id,None)
                return dict(timeout=True,points=[])
        return None

    def cancel_height(self,request_id):
        self.cancel_heights((request_id,))

    def cancel_heights(self,request_ids):
        by_scene={}
        with self.lock:
            sender=self.sender
            for request_id in request_ids:
                pending=self.waiting.pop(request_id,None)
                result=self.results.pop(request_id,None)
                if pending is not None and result is None:
                    payload=pending[1]
                    scope=payload['scene'],payload['actor'],payload['map_id']
                    by_scene.setdefault(scope,[]).append(request_id)
        if sender is None:return
        for (scene,actor,map_id),ids in by_scene.items():
            try:
                sender({'type':'npc_height_cancel','payload':dict(scene=scene,actor=actor,map_id=map_id,request_ids=ids)})
            except Exception:
                return  # The presentation bridge can detach during scene teardown.

def build_hook(*, villa_root_cache=True):
    root=Path(__file__).resolve().parent
    from identity_context_bridge import build_hook as identity_hook
    from fashion_placement_bridge import build_hook as fashion_hook
    return ((root/'static/learning/status_water_reader.js').read_text(encoding='utf8')+'\n'+
            (root/'static/learning/status_battle_reader.js').read_text(encoding='utf8')+'\n'+
            (root/'static/learning/status_disguise_reader.js').read_text(encoding='utf8')+'\n'+
            (root/'static/learning/status_vip_observer_20261127.js').read_text(encoding='utf8')+'\n'+
            (root/'static/learning/youyu_follow_mode_reader.js').read_text(encoding='utf8')+'\n'+
            (root/'static/world_mobs/world_mob_name_bridge.js').read_text(encoding='utf8')+'\n'+
            (root/'static/npc/terrain_bridge.js').read_text(encoding='utf-8')+'\n'+identity_hook()+'''
;(() => { const previous = globalThis.__offlineNpcTerrainTick;
globalThis.__offlineNpcTerrainTick = function () {
 if (typeof previous === 'function') previous.apply(this, arguments);
 if (typeof globalThis.__offlineIdentityContextTick === 'function') globalThis.__offlineIdentityContextTick();
}; })();
'''+fashion_hook()+chr(10)+(root/'static/npc/villa_dirty_repair.js').read_text(encoding='utf-8')
        +(chr(10)+(root/'static/npc/villa_root_cache_repair.js').read_text(encoding='utf-8')
                     if villa_root_cache else ''))
