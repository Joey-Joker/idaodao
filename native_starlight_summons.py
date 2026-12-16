"""原玩家DEFAULT与独立延迟流星雨载体，同一角色轮询与Store。"""
import copy,hashlib,math,time
from native_fashion_summons import FashionSummons,prepare_cast_state
from fashion_starlight_resources import ROOT,NPC,BUFF,LEASE_MS,POLICY,material
from skill_protocol import decode_cast_request,build_cast_visual_probe
from skill_support import build_cast_failure
from native_system_chat import build_system_chat
from native_skill_cooldowns import binding,build_skill_cooldown
from npc_protocol import NpcSpawn,build_npc_spawn
from native_buff_protocol import build_buff_add,build_buff_remove


class StarlightSummons(FashionSummons):
    default_spell=ROOT

    def _sample(self,scope):
        if self._scope()!=scope:raise ValueError('角色或场景已改变')
        if ROOT not in self.c.profile.get('_literal_book_skills',()):raise ValueError('尚未学习流星初许')
        store=self.c.active[2].store
        if store.state.powers[0][0]<=0:raise ValueError('角色已重伤')
        if store.state.travel.get('pending')is not None:raise ValueError('正在切换地图')
        sample=self.terrain.player_sample(scope[2],scope[0],scope[1])if self.terrain else None
        if sample is None:raise ValueError('暂时无法确认当前位置')
        return sample

    def _reject(self,flow,reason):
        self.emit('starlight_rejected',spell=ROOT,flow=flow,reason=str(reason),policy=POLICY)
        text={'original_owned_Buff_SkillOut_blocked':'当前姿态无法使用流星初许',
              'original_cosmetic_SkillOutFunc_blocked':'当前姿态无法使用流星初许'}.get(str(reason),str(reason))
        return [build_cast_failure(ROOT,flow),build_system_chat('【流星初许】'+text,server_time=int(time.time()))]

    def handle(self,mid,packet):
        if mid!=0x172 or len(packet)<39 or int.from_bytes(packet[32:36],'big')!=ROOT:return None
        scope=self._scope()
        if scope is None or int.from_bytes(packet[16:24],'big')!=scope[0]:return []
        flow=int.from_bytes(packet[36:38],'big');key=(scope,flow)
        if key in self.seen or self.pending and self.pending['key']==key:return []
        try:
            if self.pending:raise ValueError('流星初许正在施放')
            if self.clock()<self.cooldowns.get(scope[0],0):raise ValueError('流星初许尚在冷却')
            req=decode_cast_request(packet)
            if not math.isfinite(req['caster_direction']):raise ValueError('施放方向无效')
            sample=self._sample(scope);data=material();entry=self.c.active[0].entry_skills;store=self.c.active[2].store
            context=dict(scope=scope,powers=store.state.powers,literal_book_root=ROOT)
            entry.check(data['root'],entry.fresh_state(scope),context)
            state,serial,status=prepare_cast_state(entry,data['root'],scope,sample,store)
            child,delay=data['children'][self.c.profile['_role_gender']]
            visual=build_cast_visual_probe(ROOT,scope[0],flow,routine=0x101,caster_direction=req['caster_direction'])
            cd=build_skill_cooldown(binding(ROOT),total_ms=10000)
            store._commit(copy.deepcopy(store.state))
        except OSError:return self._reject(flow,'暂时无法施放，请重试')
        except ValueError as error:return self._reject(flow,error)
        entry.cancel('other_accepted_cast');entry.scope=scope;entry.state=state;entry.serial=serial
        now=self.clock();self.pending=dict(scope=scope,key=key,flow=flow,request=req,child=child,due=now+delay/1000,
            retry_at=now+delay/1000,deadline=now+delay/1000+3,attempts=0,profile=self.c.profile,store=store,entry=entry,
            cancel_serial=entry.cancellation_serial,sender=self.terrain.sender)
        self.cooldowns[scope[0]]=now+10;self.seen[key]=True
        if len(self.seen)>256:self.seen.pop(next(iter(self.seen)))
        self.emit('starlight_started',spell=ROOT,child=child,flow=flow,delay_ms=delay,policy=POLICY)
        return [*status,visual,cd]

    def poll(self):
        out=[];scope=self._scope()
        if self.group:
            if self.group['scope']!=scope:self.group=None
            elif self.clock()>=self.group['until']:out.extend(self.clear_group())
            elif(self.c.active[2].store.state.powers[0][0]<=0
                 or ROOT not in self.c.profile.get('_literal_book_skills',())):out.extend(self.clear())
        job=self.pending
        if job is None:return out
        c=self.c
        if(scope!=job['scope']or c.profile is not job['profile']or c.active[2].store is not job['store']
           or c.active[0].entry_skills is not job['entry']or self.terrain.sender is not job['sender']
           or job['entry'].cancellation_serial!=job['cancel_serial']):
            self.pending=None;return out
        if self.clock()<job['retry_at']:return out
        try:
            if self.clock()>=job['deadline']:raise ValueError('流星雨施放已过期')
            sample=self._sample(scope);data=material();row=data['template'];serial=self.serial+1
            raw=f'starlight:{self.c.session_nonce}:{scope}:{serial}'.encode()
            actor=(2<<48)|int.from_bytes(hashlib.sha256(raw).digest()[:6],'big')
            x,y,z,layer=sample['position']
            spawn=build_npc_spawn(NpcSpawn(actor,NPC,x,y,z,layer=layer,name=row['name'],level=row['level'],
                direction=job['request']['caster_direction'],hp=row['hp'],camp=row['camp'],nature=row['nature'],lord_rid=scope[0]))
            buff=build_buff_add(actor,BUFF,actor,1,0,run_forever=True)
            job['store']._commit(copy.deepcopy(job['store'].state))
        except OSError:
            job['attempts']+=1
            if job['attempts']<3 and self.clock()+.25<job['deadline']:
                job['retry_at']=self.clock()+.25
                self.emit('starlight_spawn_retry',flow=job['flow'],attempt=job['attempts'],policy=POLICY)
            else:self.pending=None;out.extend(self._reject(job['flow'],'暂时无法生成流星雨'))
            return out
        except ValueError as error:self.pending=None;return [*out,*self._reject(job['flow'],error)]
        out.extend(self.clear());self.serial=serial
        self.group=dict(scope=scope,actors=(actor,),until=self.clock()+LEASE_MS/1000,
                        birth_removals=(build_buff_remove(actor,BUFF,1),))
        self.emit('starlight_spawned',spell=ROOT,child=job['child'],flow=job['flow'],actor=actor,template=NPC,
            position=(x,y,z,layer),buff=BUFF,lifetime_ms=LEASE_MS,policy=POLICY)
        return [*out,spawn,buff]

    def sync_cooldown(self):
        if not self.c.role or ROOT not in self.c.profile.get('_literal_book_skills',()):return []
        remaining=math.ceil((self.cooldowns.get(self.c.role['actor_id'],0)-self.clock())*1000)
        return [build_skill_cooldown(binding(ROOT),remaining_ms=min(remaining,10000),total_ms=10000)]if remaining>0 else []
