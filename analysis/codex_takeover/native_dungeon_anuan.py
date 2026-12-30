"""阿暖赶宠喂鹰、倒数投肉与末段解穴；单人补值独立于原资源。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import _npc_ground_path,build_npc_stop,build_npc_walk_speed
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

SPECIES=('mouse','rabbit','marten')
NAMES=dict(zip(SPECIES,('鼠','兔','貂')))
WAVES=('mouse','rabbit','marten','mouse','rabbit')
RELEASE=('marten','rabbit','mouse')


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/anuan.json').read_bytes())
    if data['schema']!='offline-document-anuan-v1':raise ValueError('阿暖机制数据版本不符')
    return data


@dataclass(frozen=True)
class AnuanHit(HazardHit):
    kind:str='spin'
    command_id:str=''
    command_round:int=-1
    choice:str=''

    @property
    def receipt(self):return f'anuan:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('阿暖来袭来源已变化')
        if self.actors!=(m.boss['actor'],):raise ValueError('阿暖来袭目标不符')
        if self.kind=='acupoint':
            if(m.stage!='final'or m.r.clock()>=m.final_due or m.acu_done==3 or self.choice not in SPECIES
                or self.choice==RELEASE[m.acu_done]or self.command_round!=m.round or self.command_id in m.commands):raise ValueError('阿暖错误解穴指令已过期')
        elif not m.hit_inside(self.kind,self.position):raise ValueError('阿暖来袭时点或范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['阿暖文档环境来袭：原技能仅动作候选；风车、啄击和误序控制按明示单人规则结算。'];return q

    def stage(self,proposed,control):
        m=self.controller
        if self.kind=='spin' or self.controller.boss['actor'] in proposed.travel['instance']['dead']:return
        if self.kind=='peck':
            progress=m.progress(wave_done=m.wave_done+1,peck_pending=False,anger=m.anger+1,until_ms=0)
        elif self.kind=='dive':
            progress=m.progress(dive_done=m.dive_done+1,dive_first=None,dive_success=False,anger=m.anger+1,until_ms=0)
        else:
            progress=m.progress(acu_done=0,locked=bool(control and control.stagger) or m.locked())
        proposed.travel['instance']['anuan']=progress

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('阿暖来袭尚未提交')
        m.serial+=1
        if self.kind=='spin':m._spin_tick();return
        m.round+=1
        if self.kind=='peck':m._finish_wave(False)
        elif self.kind=='dive':m._finish_dive(False)
        else:m.acu_done=0;m.commands=(m.commands+[self.command_id])[-256:]


class Anuan:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.rules=resources()['offline_rules']
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.failed=False;self.started=None
        self.stage='feeding';self.phase=0;self.animals=[];self.traps=[];self.meats=[];self.eagles=[];self.circles=[]
        self.pending=None;self.retry=0;self.query_serial=0;self.commands=[];self.inventory={s:0 for s in SPECIES}
        self.wave_done=0;self.wave_success=0;self.wave_species=WAVES[0];self.wave_active=False;self.wave_due=0;self.peck_pending=False;self.anger=0
        self.dive_done=0;self.dive_due=0;self.dive_active=False;self.dive_first=None;self.dive_success=False
        self.acu_done=0;self.final_due=math.inf;self.mode='idle';self.spin_tick=0;self.due=0;self.next_spin=math.inf;self.spin_open=0;self.origin=None
        self.spin_visual=None
        saved=runtime.context.get('anuan')
        if saved is not None:
            self.stage=saved['stage'];self.phase=('feeding','countdown','final').index(self.stage)
            self.wave_done=saved['wave_done'];self.wave_success=saved['wave_success'];self.anger=saved['anger']
            self.inventory=saved['inventory'].copy();self.peck_pending=saved['peck_pending']
            self.dive_done=saved['dive_done'];self.dive_first=saved['dive_first'];self.dive_success=saved['dive_success']
            self.acu_done=saved['acu_done'];self.boss['aggro']=True
            now=runtime.clock();wall=runtime.store.wall_clock()
            due=now+max(0,saved['until_ms']/1000-wall)
            self.next_spin=now+max(0,saved['spin_at_ms']/1000-wall)
            if self.stage=='feeding':
                if self.wave_done<len(WAVES):self.wave_species=WAVES[self.wave_done]
                self.wave_active=bool(saved['until_ms']);self.wave_due=due
            elif self.stage=='countdown':
                self.dive_active=bool(saved['until_ms']);self.dive_due=due
            else:
                self.started=now;self.final_due=due
                if saved['locked']:
                    control=runtime.document_control
                    control.actor=self.boss['actor'];control.label='阿暖解穴误序';control.stagger_until=due

    def locked(self):
        control=self.r.document_control
        return control.label=='阿暖解穴误序' and self.r.clock()<control.stagger_until

    def deadline_ms(self,seconds):
        return round((self.r.store.wall_clock()+max(0,seconds))*1000)

    def progress(self,**changes):
        # 只保存已经结算的肉、机关结果及截止时刻。未入夹的移动在重载时从原点重新驱赶。
        remaining=None
        if self.stage=='final':remaining=self.final_due-self.r.clock()
        elif self.dive_active:remaining=self.dive_due-self.r.clock()
        elif self.stage=='feeding' and self.wave_active:remaining=self.wave_due-self.r.clock()
        saved=dict(stage=self.stage,wave_done=self.wave_done,wave_success=self.wave_success,anger=self.anger,
                   peck_pending=self.peck_pending,inventory=self.inventory.copy(),
                   caught=[n['species'] for n in self.meats if n['visible']],dive_done=self.dive_done,
                   dive_first=self.dive_first if self.dive_active else None,dive_success=self.dive_active and self.dive_success,
                   acu_done=self.acu_done,locked=self.locked(),until_ms=0 if remaining is None else self.deadline_ms(remaining))
        if 'spin_at_ms' not in changes:saved['spin_at_ms']=self.r.context['anuan']['spin_at_ms']
        saved.update(changes)
        return saved

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0 and not self.failed
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []
    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _controlled(self,actor):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(actor))or actor==self.r.mall.actor and self.r.clock()<self.r.document_control.stagger_until

    def _spin_locked(self):
        return self._controlled(self.boss['actor'])or self.r.clock()<npc_shangshan_cast_until(self.boss)

    def _event(self,tag,*,advance=True,**changes):
        r=self.r;draft=copy.deepcopy(r.store.state);receipt=f'anuan:{self.token}:event:{self.round}:{self.serial}:{tag}'
        if receipt in r.context['casts']:raise ValueError('阿暖机关事件已结算')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        if changes:draft.travel['instance']['anuan']=self.progress(**changes)
        r._commit(draft)
        # 大风车和宠物自行到夹不消耗玩家的投喂或解穴机会。
        if advance:self.round+=1
        else:self.serial+=1

    def _fail(self,reason):
        from native_dungeon_failure import fail
        return fail(self,reason)

    def project(self,c):
        if not self.active()or c.actor_id!=self.boss['actor']or'anuan-document'in c.adapter_notes:return c
        floor=(c.max_hp*60//100 if self.stage=='feeding'else c.max_hp*30//100 if self.stage=='countdown'
            else c.hp if self.r.clock()>=self.final_due else 1 if self.acu_done<3 else 0)
        return replace(c,hp_floor=min(c.hp,floor),adapter_notes=(*c.adapter_notes,'anuan-document'))

    def _spawn_packet(self,n):
        a=n['attributes'];w=n['wire'];hp=int(a['nMAX_HP'])
        return build_npc_spawn(NpcSpawn(n['actor'],int(a['dwNpcID']),*w[:3],layer=w[3],name=n['name'],level=int(a['nLevel']),hp=(hp,hp),camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def cleanup(self):
        if self.pending and self.pending['answer'] is None:
            self.r.terrain.cancel_height(self.pending['ticket'])
        nodes=[*self.animals,*self.traps,*self.meats,*self.eagles,*self.circles]
        packets=self._cancel_spin_visual()+[build_npc_leave(n['actor'])for n in nodes if n['visible']]
        for n in nodes:n['visible']=False;n['step']=None
        self.pending=None;self.mode='idle';return packets

    def _cancel_spin_visual(self):
        if self.spin_visual is None:return []
        sid,flow=self.spin_visual
        packet=build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x200)
        self.spin_visual=None
        return [packet]

    def _position(self,n):
        s=n['step']
        if not s:return n['physical']
        distance=max(0,(self.r.clock()-s['begin'])*n['speed'])
        for start,end,length in zip(s['path'],s['path'][1:],s['lengths']):
            if distance<length:
                f=distance/length
                return tuple(start[i]+f*(end[i]-start[i])for i in range(3))+(start[3],)
            distance-=length
        return s['end']

    def _behind(self,p,i):
        animal=self.animals[i];a=animal['physical'];t=self.traps[i]['physical']
        dx=t[0]-a[0];dy=t[1]-a[1];length=math.hypot(dx,dy)
        return self._distance(p,a)<=300 and length>0 and((a[0]-p[0])*dx+(a[1]-p[1])*dy)/length>=30

    def geometry(self,p,now,ops):
        sites=[];goal=None;task='';throw=None;remaining=None
        for i,a in enumerate(self.animals):
            kind=SPECIES[i];trap=self.traps[i];meat=self.meats[i]
            if trap['visible']:
                if meat['visible']:
                    sites.append(dict(key='meat:'+kind,position=meat['physical'],label=NAMES[kind]+'肉',
                                      radius=self.rules['inventory']['meat_pickup_range_cm'],kind='yellow'))
                else:
                    sites.append(dict(key='trap:'+kind,position=trap['physical'],label=trap['name'],
                                      radius=self.rules['herding']['capture_distance_to_trap_cm'],kind='blue'))
            if a['visible']:
                sites.append(dict(key='animal:'+kind,position=self._position(a),kind='green',
                                  label=NAMES[kind] if not a['step'] else '',radius=90))
            if self.eagles[i]['visible']:
                sites.append(dict(key='eagle:'+kind,position=self.eagles[i]['physical'],label=self.eagles[i]['name'],
                                  radius=self.rules['phase_one']['feed_distance_to_eagle_cm'] if self.stage=='feeding' else 120,kind='phantom'))
            if self.circles[i]['visible']:
                sites.append(dict(key='circle:'+kind,position=self.circles[i]['physical'],label=NAMES[kind]+'肉白圈',
                                  radius=self.rules['phase_two']['throw_distance_to_circle_cm'],kind='column'))
        needed=None
        if self.stage=='feeding':
            if self.wave_active and now<self.wave_due:
                needed=self.wave_species
            elif self.wave_done==5:task='五轮已结束，攻击阿暖至60%。'
            elif self.peck_pending or self.wave_active:task='等待猎鹰啄击结算。'
            else:task='等待下一轮猎鹰。'
        elif self.stage=='countdown':
            if self.dive_done==2:task='两轮倒数已结束，攻击阿暖至30%。'
            elif self.dive_active:
                remaining=max(0,self.dive_due-now)
                goal=self.circles[self.dive_done]['physical']
                if self.dive_first is not None:
                    task='首份正确，等待俯冲结束。' if self.dive_success else '首份已消耗，无法补投。'
                elif remaining<=0:task='投肉截止，等待俯冲结算。'
                elif not any(o['enabled'] and o['id']=='throw:'+SPECIES[self.dive_done] for o in ops):
                    if p is None:task='等候角色位置。'
                    elif self._controlled(self.r.mall.actor):task='受控中，解控后在白圈内投肉。'
                    else:task='请回到白圈内。'
                elif remaining<=1:
                    throw=SPECIES[self.dive_done]
                    task='现在投'+NAMES[throw]+'肉！'
                else:task='留在白圈内，等最后一秒。'
            else:needed=SPECIES[self.dive_done]
        elif now>=self.final_due:task='解穴与击杀时限已到。'
        elif self.acu_done<3:
            kind=RELEASE[self.acu_done]
            task='下一步解'+NAMES[kind]+'穴（'+self.rules['phase_three']['point_names'][kind]+'）。'
        else:task='解穴完成，在时限内击杀阿暖。'
        if needed:
            i=SPECIES.index(needed)
            a=self.animals[i];trap=self.traps[i]['physical'];name=NAMES[needed]
            if self.inventory[needed]:
                if self.stage=='feeding':
                    goal=self.eagles[i]['physical'];task='靠近'+self.eagles[i]['name']+'投'+name+'肉。'
                else:
                    goal=self.circles[i]['physical'];task='带'+name+'肉到白圈开启倒数。'
            elif self.meats[i]['visible']:
                goal=self.meats[i]['physical'];task='到夹旁拾取'+name+'肉。'
            elif a['step']:
                goal=trap;task='到'+name+'夹旁等候入夹。'
            elif self.pending and self.pending['index']==i:
                task='正在确认路线，请保持站位。'
            else:
                x,y,z,layer=a['physical']
                distance=math.hypot(trap[0]-x,trap[1]-y)
                if distance:
                    goal=[x+170*(x-trap[0])/distance,y+170*(y-trap[1])/distance,z,layer]
                task='到'+a['name']+'背后，朝'+name+'夹方向赶。'
        spin=self.mode=='spin'
        return dict(kind='anuan',stage=self.stage,center=self.boss['physical'],player=p,sites=sites,goal=goal,
                    task=task,throw=throw,remaining=remaining,spin=self.origin if spin else None,
                    radius=self.rules['spin']['radius_cm'],next_spin=max(0,(self.due if spin else self.next_spin)-now))

    def state(self):
        if not self.active()or self.stage!='final' and not self.animals:return None
        r=self.r;s=r._sample();p=s[0]if s else None;free=p is not None and not self._controlled(r.mall.actor);now=r.clock();ops=[]
        text=f'鹰怒{self.anger}层。'
        if self.stage in('feeding','countdown'):
            text+=f' 持肉量为鼠{self.inventory["mouse"]}、兔{self.inventory["rabbit"]}、貂{self.inventory["marten"]}。'
            for i,species in enumerate(SPECIES):
                a=self.animals[i];meat=self.meats[i]
                ops.append(dict(id='herd:'+species,label='从背后赶'+NAMES[species]+'入夹',enabled=bool(free and self.pending is None and now>=self.retry and a['state']=='roaming'and self._behind(p,i))))
                ops.append(dict(id='pickup:'+species,label='拾取'+NAMES[species]+'肉',enabled=bool(free and meat['visible']and not self.inventory[species]and self._distance(p,meat['physical'])<=600)))
        if self.stage=='feeding':
            text+=f' 五轮已结算{self.wave_done}/5、正确{self.wave_success}轮。'
            if self.wave_active:
                eagle=self.eagles[SPECIES.index(self.wave_species)];text+=f' 本轮{eagle["name"]}需{NAMES[self.wave_species]}肉，余{max(0,self.wave_due-now):.1f}秒。'
                ops.extend(dict(id='feed:'+species,label='投'+NAMES[species]+'肉喂鹰',enabled=bool(free and now<self.wave_due and self.inventory[species]and self._distance(p,eagle['physical'])<=600))for species in SPECIES)
        elif self.stage=='countdown':
            text+=f' 倒数喂肉已结算{self.dive_done}/2。'
            if self.dive_done<2:
                species=SPECIES[self.dive_done];circle=self.circles[self.dive_done];near=free and self._distance(p,circle['physical'])<=600
                text+=f' 本轮白圈需{NAMES[species]}肉。'
                ops.append(dict(id='ready',label=f'开始{5 if self.dive_done==0 else 10}秒倒数',enabled=bool(near and not self.dive_active and self.inventory[species])))
                if self.dive_active:
                    if self.dive_first is None:text+=' 最后一秒投肉，只认首份。'
                    ops.extend(dict(id='throw:'+kind,label='向白圈投'+NAMES[kind]+'肉',enabled=bool(near and now<self.dive_due and self.dive_first is None and self.inventory[kind]))for kind in SPECIES)
        else:
            text+=f' 末段余{max(0,self.final_due-now):.1f}秒。解穴貂→兔→鼠，完成{self.acu_done}/3。'
            if self.locked():text+=' 错序受控中，可继续解穴或用职业解控。'
            ops.extend(dict(id='release:'+species,label=NAMES[species]+' · '+self.rules['phase_three']['point_names'][species],enabled=bool(p is not None and now<self.final_due and self.acu_done<3))for species in SPECIES)
        if self.mode=='spin':text+=f' 大风车第{self.spin_tick+1}/4击，退离6.5米近身圆。'
        return dict(token=self.token,round=self.round,title='阿暖 · 喂鹰与解穴',text=text,operations=ops,
                    geometry=self.geometry(p,now,ops))

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r
        if view is None or token!=self.token or round_id!=self.round or command_id in self.commands:raise ValueError('阿暖机关指令已过期')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('阿暖交互距离、肉份或时点不符')
        action,_,species=operation.partition(':');now=r.clock();p=r._sample()[0]
        if action=='herd':
            self._request('herd',index=SPECIES.index(species),command_id=command_id)
            if self.pending is None:raise ValueError('赶宠路径未能取高，请稍候再试')
            return []
        if action=='release'and species!=RELEASE[self.acu_done]:
            hit=AnuanHit(self,self.serial,(self.boss['actor'],),tuple(p),0,skill_id=self.spec['skills']['acupoint'],kind='acupoint',command_id=command_id,command_round=self.round,choice=species)
            return r._attack(p,environment=hit)
        if action=='pickup':
            i=SPECIES.index(species);a=self.animals[i];meat=self.meats[i];reset=dict(a,physical=a['spawn_physical'],wire=a['spawn_wire'])
            packets=[build_npc_leave(meat['actor']),self._spawn_packet(reset),build_npc_walk_speed(a['actor'],a['speed']),*r._notice('取得一份'+NAMES[species]+'肉；宠物已补回，可继续赶夹。')]
            caught=[n['species'] for n in self.meats if n['visible'] and n is not meat]
            self._event(operation,inventory={**self.inventory,species:1},caught=caught)
            self.inventory[species]=1;meat['visible']=False;a.update(physical=a['spawn_physical'],wire=a['spawn_wire'],visible=True,state='roaming',step=None)
        elif action=='feed':
            success=species==self.wave_species;eagle=self.eagles[SPECIES.index(self.wave_species)]
            packets=([build_npc_leave(eagle['actor'])]if success else[])+r._notice('正确喂鹰，本轮完成。'if success else'肉投错了，猎鹰即将啄人，后续鹰怒增加。')
            self._event(operation,inventory={**self.inventory,species:0},wave_done=self.wave_done+int(success),
                        wave_success=self.wave_success+int(success),peck_pending=not success,until_ms=0)
            self.inventory[species]-=1
            if success:self._finish_wave(True)
            else:self.wave_active=False;self.peck_pending=True
        elif action=='ready':
            duration=5 if self.dive_done==0 else 10;eagle=self.eagles[self.dive_done]
            packets=[self._spawn_packet(eagle),*r._notice(f'白圈倒数开始：{duration}秒，最后1秒投对应肉；只认首份。')]
            self._event(operation,until_ms=self.deadline_ms(duration),dive_first=None,dive_success=False)
            eagle['visible']=True;self.dive_active=True;self.dive_due=r.clock()+duration;self.dive_first=None;self.dive_success=False
        elif action=='throw':
            success=species==SPECIES[self.dive_done]and now>=self.dive_due-1
            packets=r._notice('正确肉已在最后1秒投入。'if success else'首份肉已消耗，但种类或时机不符；本轮不能用第二份覆盖。')
            self._event(operation,inventory={**self.inventory,species:0},dive_first=species,dive_success=success)
            self.inventory[species]-=1;self.dive_first=species;self.dive_success=success
        else:
            packets=r._notice('解开'+NAMES[species]+'穴。')
            self._event(operation,acu_done=self.acu_done+1,locked=self.acu_done<2 and self.locked())
            self.acu_done+=1
            if self.acu_done==3 and r.document_control.label=='阿暖解穴误序':r.document_control.stagger_until=0
        self.commands=(self.commands+[command_id])[-256:];return packets

    def _request(self,kind,*,index=0,command_id=''):
        if self.pending or self.r.clock()<self.retry:return
        r=self.r;origin=None;driver=None
        if kind=='arena':layout=[dict(p,kind=k,index=i)for k in('animals','traps','meats','eagles','circles')for i,p in enumerate(self.spec[k])]
        else:
            n=self.animals[index];origin=n['physical'];driver=r._sample()[0];dest=self.traps[index]['physical'];distance=self._distance(origin,dest);length=min(600,distance)
            layout=[dict(x=round(origin[0]+(dest[0]-origin[0])*length/distance*i/4),y=round(origin[1]+(dest[1]-origin[1])*length/distance*i/4))for i in range(1,5)]
        points=[dict(key=f'anuan:{self.token}:{self.query_serial}:{i}',x=p['x'],y=p['y'],layer=self.boss['spawn_physical'][3])for i,p in enumerate(layout)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,index=index,points=points,layout=layout,ticket=ticket,answer=None,deadline=r.clock()+2,stage=self.stage,origin=origin,driver=driver,command_id=command_id);self.query_serial+=1
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};height=q['origin'][2]if q['kind']=='herd'else None
        valid=answer is not None and now<=q['deadline']and answer.get('scene',r.scene)==r.scene and q['stage']==self.stage
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):valid=False;break
            if height is not None and abs(v['physical_z']-height)>80:valid=False;break
            if q['kind']=='herd':height=v['physical_z']
        if q['kind']=='herd':
            n=self.animals[q['index']];sample=r._sample()
            valid=valid and n['physical']==q['origin']and n['state']=='roaming'and sample is not None and self._distance(sample[0],q['driver'])<=60 and self._behind(sample[0],q['index'])and not self._controlled(r.mall.actor)
        if not valid:
            if answer is None:r.terrain.cancel_height(q['ticket'])
            self.pending=None;self.retry=now+1;return []
        if q['kind']=='herd':
            path=[n['physical']]+[(p['x'],p['y'],rows[p['key']]['physical_z'],p['layer'])for p in q['points']]
            wires=[n['wire']]+[(p['x'],p['y'],round(rows[p['key']]['wire_z']),p['layer'])for p in q['points']]
            lengths=[math.dist(a[:2],b[:2])for a,b in zip(path,path[1:])];end=path[-1];wire=wires[-1]
            angle=math.atan2(end[1]-n['physical'][1],end[0]-n['physical'][0]);packet=_npc_ground_path(n['actor'],wires,angle,speed=n['speed'])
            self._event('herd:'+n['species']);now=r.clock();n['state']='moving';n['step']=dict(start=n['physical'],end=end,wire_start=n['wire'],wire_end=wire,path=path,lengths=lengths,begin=now,end_at=now+sum(lengths)/n['speed'])
            self.commands=(self.commands+[q['command_id']])[-256:];self.pending=None;return [packet]
        saved=r.context.get('anuan')
        trapped=saved['caught'] if saved else []
        nodes={k:[]for k in('animals','traps','meats','eagles','circles')};packets=[]
        for p,layout in zip(q['points'],q['layout']):
            a=self.spec['npcs'][str(layout['npc_id'])]['attributes'];v=rows[p['key']];kind=layout['kind'];i=layout['index'];wire=(p['x'],p['y'],round(v['wire_z']),p['layer']);physical=(p['x'],p['y'],v['physical_z'],p['layer'])
            actor=(2<<48)|int.from_bytes(hashlib.sha256(p['key'].encode()).digest()[:6],'big')
            caught=SPECIES[i] in trapped
            if kind=='eagles':
                visible=(self.stage=='feeding' and (saved is None or self.wave_active or self.peck_pending) and SPECIES[i]==self.wave_species
                         or self.dive_active and i==self.dive_done)
            elif kind=='circles':visible=self.stage=='countdown' and i==self.dive_done<2
            elif kind=='meats':visible=caught
            elif kind=='animals':visible=not caught
            else:visible=True
            name=NAMES[SPECIES[i]]+'肉投喂白圈'if kind=='circles'else a['szName']
            n=dict(actor=actor,attributes=a,name=name,species=SPECIES[i],physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,visible=visible,step=None,state='roaming')
            if visible:packets.append(self._spawn_packet(n))
            if kind=='animals':
                n['speed']=self.rules['herding']['original_ai_speeds_cm_per_second'][n['species']]
                if caught:n['state']='caught'
                else:packets.append(build_npc_walk_speed(actor,n['speed']))
            nodes[kind].append(n)
        if saved is None:
            packets.extend(r._notice('五轮喂鹰开始。先从宠物背后赶入同类夹，拾肉后近鹰投喂。'))
            self._event('arena',until_ms=self.deadline_ms(45),spin_at_ms=self.deadline_ms(20))
            self.wave_active=True;self.wave_due=r.clock()+45;self.next_spin=r.clock()+20
        else:
            packets.extend(r._notice('已恢复阿暖喂鹰进度，倒数沿用原截止时间。'))
            self._event('resume')
        for k,v in nodes.items():setattr(self,k,v)
        self.pending=None;self.started=r.clock();return packets

    def _capture(self,i):
        n=self.animals[i];s=n['step'];end=s['end'];wire=s['wire_end'];caught=self._distance(end,self.traps[i]['physical'])<=150;meat=self.meats[i]
        packets=([build_npc_leave(n['actor']),self._spawn_packet(meat)]if caught else[build_npc_stop(n['actor'],wire,0.)])+self.r._notice('宠物已入夹，近夹拾取一份'+NAMES[n['species']]+'肉。'if caught else'宠物已前进，继续站背后赶向夹子。')
        dropped=[m['species'] for m in self.meats if m['visible'] or caught and m is meat]
        self._event('capture:'+n['species'],advance=False,caught=dropped)
        n.update(physical=end,wire=wire,step=None,state='caught'if caught else'roaming',visible=not caught)
        if caught:meat['visible']=True
        return packets

    def _finish_wave(self,success):
        self.eagles[SPECIES.index(self.wave_species)]['visible']=False;self.wave_done+=1;self.wave_success+=int(success);self.anger+=int(not success);self.wave_active=False;self.peck_pending=False

    def _dive_packets(self):
        i=self.dive_done
        packets=[build_npc_leave(self.eagles[i]['actor']),build_npc_leave(self.circles[i]['actor'])]
        if i==0:packets.append(self._spawn_packet(self.circles[1]))
        return packets

    def _finish_dive(self,success):
        self.eagles[self.dive_done]['visible']=False
        self.circles[self.dive_done]['visible']=False
        self.dive_done+=1;self.dive_active=False;self.anger+=int(not success)
        if self.dive_done==1:self.circles[1]['visible']=True

    def _transition(self,stage):
        retiring=self.eagles+self.circles
        if stage=='final':retiring+=self.animals+self.traps+self.meats
        packets=[build_npc_leave(n['actor'])for n in retiring if n['visible']]
        if stage=='countdown':packets.append(self._spawn_packet(self.circles[0]))
        packets.extend(self.r._notice('60%进入倒数喂肉：先备鼠肉，近对应白圈开启第一轮。'if stage=='countdown'else'30%进入120秒末段：按貂→兔→鼠解穴，并在时限内实际击杀阿暖。'))
        if stage=='final':
            self._event('stage:final',stage=stage,until_ms=self.deadline_ms(120),caught=[],peck_pending=False)
        else:self._event('stage:countdown',stage=stage,until_ms=0,peck_pending=False)
        for n in retiring:n['visible']=False;n['step']=None
        if stage=='countdown':self.circles[0]['visible']=True
        self.stage=stage;self.phase=1 if stage=='countdown'else 2;self.pending=None
        if stage=='final':self.final_due=self.r.clock()+120
        return packets

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def hit_inside(self,kind,p):
        now=self.r.clock()
        if kind=='peck':return self.stage=='feeding'and(self.peck_pending or self.wave_active and now>=self.wave_due)
        if kind=='dive':return self.stage=='countdown'and self.dive_active and not self.dive_success and now>=self.dive_due
        spin=self.rules['spin']
        return (self.mode=='spin'and not self._spin_locked()and now>=self.due and p[3]==self.origin[3]
                and math.dist(p[:2],self.origin[:2])<=spin['radius_cm'] and abs(p[2]-self.origin[2])<=spin['max_vertical_difference_cm'])

    def _hit(self,kind,p):
        percent=25 if kind=='spin'else(60 if kind=='peck'else 120)*(1+self.anger*.25)
        skill=self.spec['skills']['spin'if kind=='spin'else'peck'];r=self.r
        hit=AnuanHit(self,self.serial,(self.boss['actor'],),tuple(p),min(2**31-1,int(r.store.state.powers[0][1]*percent/100)),skill_id=skill,kind=kind)
        tail=[] if kind=='spin' else self._dive_packets() if kind=='dive' else [build_npc_leave(self.eagles[SPECIES.index(self.wave_species)]['actor'])]
        out=r._attack(p,environment=hit)
        return [*out,*tail]if self.serial!=hit.serial else out

    def _spin_tick(self):
        self.spin_tick+=1
        if self.spin_tick==4:self.mode='idle';self.spin_visual=None;self.next_spin=max(self.spin_open+20,self.r.clock()+1)
        else:self.due=self.r.clock()+1

    def _spin_poll(self,p):
        r=self.r;now=r.clock()
        if self._spin_locked():
            if self.mode=='spin':
                packets=r._notice('大风车被控制打断。');self._event('spin-cancel',advance=False)
                self.mode='idle';self.next_spin=max(self.spin_open+20,now+1)
                return [*self._cancel_spin_visual(),*packets]
            return []
        if self.mode=='idle':
            if now<self.next_spin:return []
            visual=(self.spec['skills']['spin'],(r.flow+1)&65535)
            packets=[build_cast_visual_probe(visual[0],self.boss['actor'],visual[1],routine=0x21),*r._notice('大风车：1秒后开始四次近身伤害，退离6.5米。')]
            self._event('spin-open',advance=False,spin_at_ms=self.deadline_ms(20));now=r.clock();self.mode='spin';self.spin_tick=0;self.spin_open=now;self.due=now+1
            self.spin_visual=visual
            r.flow=visual[1]
            hold=self._hold();self.origin=self.boss['physical'];return [*hold,*packets]
        if now<self.due:return []
        if self.hit_inside('spin',p):return self._hit('spin',p)
        packets=r._notice('已避开本次风车伤害。');self._event('spin-miss',advance=False);self._spin_tick();return packets

    def poll(self,*,position_ready=True):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;sample=r._sample() if position_ready else None
        p=sample[0] if sample else None
        now=r.clock()
        if self.stage=='final'and now>=self.final_due:return self._fail('120秒内未击杀阿暖，老鹰失控')
        if not self.animals and self.stage!='final':
            if self.pending:
                if p is None and now<=self.pending['deadline']:return []
                return self._ground_poll()
            if p is not None:self._request('arena')
            return []
        if p is not None and self.stage=='feeding'and(self.peck_pending or self.wave_active and now>=self.wave_due):return self._hit('peck',p)
        if self.stage=='countdown'and self.dive_active and now>=self.dive_due:
            if self.dive_success:
                packets=[*self._dive_packets(),*r._notice('倒数喂肉成功，避开俯冲。')]
                self._event('dive-complete',dive_done=self.dive_done+1,dive_first=None,dive_success=False,until_ms=0)
                self._finish_dive(True);return packets
            if p is not None:return self._hit('dive',p)
        if self.pending and (p is not None or now>self.pending['deadline']):
            packets=self._ground_poll()
            if packets:return packets
        for i,n in enumerate(self.animals):
            if n['step']and now>=n['step']['end_at']:return self._capture(i)
        if p is None:return []
        if self.pending:return self._spin_poll(p)
        if self.stage=='feeding'and not self.wave_active:
            if self.wave_done<5:
                species=WAVES[self.wave_done];eagle=self.eagles[SPECIES.index(species)];packets=[self._spawn_packet(eagle),*r._notice('下一轮猎鹰需'+NAMES[species]+'肉，45秒内投喂。')]
                self._event('wave-open',until_ms=self.deadline_ms(45))
                self.wave_species=species;self.wave_active=True;self.wave_due=r.clock()+45;eagle['visible']=True;return packets
            if self.boss['hp'][0]*100<=self.boss['hp'][1]*60:return self._transition('countdown')
        if self.stage=='countdown'and self.dive_done==2 and self.boss['hp'][0]*100<=self.boss['hp'][1]*30:return self._transition('final')
        return self._spin_poll(p)


def attack_options(mid,bid,options):
    if mid not in(11561,11562)or bid!=3:return options
    return [o for o in options if o['skill_id']in resources()['encounters'][str(mid)]['skills']['basic']]
