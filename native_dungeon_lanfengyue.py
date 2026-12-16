"""蓝奉月双影、传蛊、灯阵；原模板与单人离线补值分别保留。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_stop
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/lanfengyue.json').read_bytes())
    if data['schema']!='offline-document-lanfengyue-v1':raise ValueError('蓝奉月机制数据版本不符')
    return data


@dataclass(frozen=True)
class LanfengyueHit(HazardHit):
    kind:str='fan'

    @property
    def receipt(self):return f'lanfengyue:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('蓝奉月来袭来源已变化')
        if self.actors!=(self.source['actor'],)or m._controlled(self.source['actor'])or m.r.clock()<npc_shangshan_cast_until(self.source):raise ValueError('蓝奉月来袭单位失效或受控')
        if not m.hit_inside(self.kind,self.position,self.source['actor']):raise ValueError('蓝奉月来袭时点或范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        if self.kind=='shadow':
            self.validate();r=self.controller.r
            from native_dungeon_damage import quote_npc_attack,POLICY
            q=quote_npc_attack(self.skill_id,r._npc(self.source),defender,policy=POLICY,rng=r.rng,
                catalog_data=r._npc_data(),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            q.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors)
            q['notes'].append('双影使用同难度首领原普攻作为离线攻击载体，保留自身原攻防。');return q
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['蓝奉月文档吸人连招：候选原动作载体，90度25米扇形/55米全场及40%/80%伤害为离线补充。'];return q

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('蓝奉月来袭尚未提交')
        m.serial+=1;m.round+=1
        if self.kind=='shadow':self.source['next_attack']=m.r.clock()+3
        else:m._finished_attack(self.kind)


class Lanfengyue:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.fan=resources()['offline_rules']['fan']
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.failed=False;self.phase=0
        self.stage='shadows';self.lamps=[];self.shadows={};self.ghosts={};self.pending=None;self.retry=0;self.spawn_serial=0
        self.gu_holder='player';self.gu_stacks=1;self.gu_due=math.inf;self.receive_after=0
        self.correct_lamp=None;self.reveal_until=0;self.wrong_lamps=0;self.commands=[]
        self.order=[];self.order_done=0;self.reveal_origin=0;self.order_visible_until=0;self.next_reveal=0;self.escaped=0;self.fan_count=0
        self.mode='idle';self.due=0;self.next_fan=0;self.origin=None;self.direction=0;self.fan_started=0;self.soul_at=0;self.escaped_soul=False;self.seen={}
        self.cast=None

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0 and not self.failed
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _controlled(self,actor):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(actor))or actor==self.r.mall.actor and self.r.clock()<self.r.document_control.stagger_until

    def _event(self,tag,draft=None,*,advance=True):
        r=self.r;receipt=f'lanfengyue:{self.token}:event:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('蓝奉月机关事件已结算')
        if draft is None:draft=copy.deepcopy(r.store.state)
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft)
        if advance:self.round+=1

    def _fail(self,reason):
        from native_dungeon_failure import fail
        return fail(self,reason)

    def _spawn_packet(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['name'],level=n['row']['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def cleanup(self):
        if self.pending and self.pending['answer'] is None:
            self.r.terrain.cancel_height(self.pending['ticket'])
        nodes=[*self.lamps,*self.shadows.values(),*self.ghosts.values()]
        packets=[build_npc_leave(n['actor'])for n in nodes if n['visible']]
        packets.extend(self._end_cast(0x200))
        for n in nodes:n['visible']=False
        self.lamps=[];self.shadows={};self.ghosts={};self.pending=None;self.mode='idle';return packets

    def _end_cast(self,routine):
        if self.cast is None:return []
        sid,flow,direction=self.cast;self.cast=None
        return [build_cast_visual_probe(sid,self.boss['actor'],flow,routine=routine,caster_direction=direction)]

    def _order_visible(self):return self.stage=='ordered'and self.r.clock()<self.order_visible_until

    def project(self,c):
        if not self.active()or'lanfengyue-document'in c.adapter_notes:return c
        notes=(*c.adapter_notes,'lanfengyue-document')
        if c.actor_id==self.boss['actor']:
            floor=c.max_hp*40//100 if self.stage in('shadows','ordered')else 1 if self.stage=='possession'else 0
            return replace(c,hp_floor=min(c.hp,floor),adapter_notes=notes)
        n=next((n for n in self.shadows.values()if n['actor']==c.actor_id),None)
        if n is not None and n['kind']=='mirage':
            return replace(c,visible=n['visible']and self.r.clock()<self.reveal_until,adapter_notes=notes)
        n=self.ghosts.get(c.actor_id)
        if n is not None:
            visible=self._order_visible()if n['kind']=='ordered'else n['verified']and not n['escaped']and self.fan_count<3
            return replace(c,visible=n['visible']and visible,adapter_notes=notes)
        return c

    def accepted(self,key,cast):
        if not cast['charged']or not cast['accepted']:return []
        if self.seen.get(key)!=id(cast):
            self.seen[key]=id(cast)
            while len(self.seen)>256:del self.seen[next(iter(self.seen))]
            from native_dungeon_control import ESCAPES
            if key[0]in ESCAPES and self.mode=='soul'and cast['created']>=self.soul_at:self.escaped_soul=True
        return []

    def _gu_level(self):return self.gu_stacks+max(0,1+int((self.r.clock()-self.gu_due)//2))

    def state(self):
        if not self.active()or self.started is None:return None
        r=self.r;s=r._sample();p=s[0]if s else None;free=p is not None and not self._controlled(r.mall.actor);now=r.clock()
        near=[i for i,n in enumerate(self.lamps)if p is not None and self._distance(p,n['physical'])<=600]
        ops=[];cue=None
        text={'shadows':'双影：实际击杀祁劾与绝情后，40%才转入下一机制。','ordered':'鬼阵：按时辰顺序击杀，每6秒显形2秒。','possession':f'百鬼潜行：已完成扇形{self.fan_count}/2次，逃鬼{self.escaped}只；第三次前逐灯验杀四鬼。','complete':'四鬼全部解决，首领已可击杀。'}[self.stage]
        if self.stage=='shadows'and self.lamps:
            holder='本人'if self.gu_holder=='player'else f'{self.gu_holder+1}号承蛊灯（单人替代）'
            remaining=max(0,self.gu_due+(9-self.gu_stacks)*2-now)
            text+=f' 寄生蛊在{holder}，当前{self._gu_level()}层，距十层爆炸{remaining:.1f}秒。建议六至八层传蛊。'
            if self.gu_holder!='player' and now<self.receive_after:
                text+=f' {self.receive_after-now:.1f}秒后可接回。'
            for i in range(6):
                ops.append(dict(id=f'pass:{i}',label=f'向{i+1}号灯传蛊',enabled=bool(free and i in near and self.gu_holder=='player')))
                ops.append(dict(id=f'take:{i}',label=f'从{i+1}号灯接蛊',enabled=bool(free and i in near and self.gu_holder==i and now>=self.receive_after)))
            n=self.shadows['mirage']
            if n['hp'][0]>0:
                if n['visible']:
                    text+=f' 蜃影显形余{max(0,self.reveal_until-now):.1f}秒。'
                else:
                    cue=self.correct_lamp
                    text+=f' 蜃影线索在{cue+1}号灯，连续错灯{self.wrong_lamps}/3。'
                ops.extend(dict(id=f'light:{i}',label=f'点亮{i+1}号灯',enabled=bool(free and i in near and self.gu_holder=='player'and not n['visible']))for i in range(6))
        if self.stage=='ordered'and self.ghosts:
            names=[n['name']for n in self.ghosts.values()]
            text+=' 顺序为'+'→'.join(names[i]for i in self.order)+f'。已完成{self.order_done}/6。'
            if self.order_done<len(self.order):
                text+=f' 下一目标为「{names[self.order[self.order_done]]}」。'
                if self._order_visible():text+=f' 显形还剩{self.order_visible_until-now:.1f}秒。'
                elif now<self.next_reveal<math.inf:text+=f' {self.next_reveal-now:.1f}秒后再现。'
                else:text+=' 等待显形。'
        if self.stage=='possession':
            for i,n in enumerate(self.ghosts.values()):
                if n['hp'][0]<=0 or n['escaped']or n['verified']:continue
                text+=f' 第{i+1}鬼的验灯线索：{n["lamp"]+1}号灯。'
                ops.extend(dict(id=f'verify:{lamp}:{i}',label=f'在{lamp+1}号灯验证第{i+1}鬼',enabled=bool(free and lamp in near and self.fan_count<3))for lamp in range(6))
        if self.mode=='fan':text+=f' 扇形吸附余{max(0,self.due-now):.1f}秒，侧移到锁定方向外。'
        if self.mode=='soul_wait':text+=f' 爆魂决将在{max(0,self.due-now):.1f}秒后起手。'
        if self.mode=='soul':text+=f' 爆魂决余{max(0,self.due-now):.1f}秒，保持原生腾空或此时使用实际解控。'
        result=dict(token=self.token,round=self.round,title='蓝奉月 · 双影灯阵',text=text,operations=ops)
        if self.lamps:
            sites=[]
            for i,n in enumerate(self.lamps):
                carries=self.stage=='shadows' and self.gu_holder==i
                label=f'{i+1}灯'+('·承蛊' if carries else '')+('·线索' if i==cue else '')
                kind='yellow' if i==cue else 'partner' if carries else 'green' if i in near else 'blue'
                sites.append(dict(key=f'lamp:{i}',position=n['physical'],label=label,kind=kind,radius=600))
            for n in self.shadows.values():
                if n['visible'] and n['hp'][0]>0 and (n['kind']=='blade' or now<self.reveal_until):
                    sites.append(dict(key=n['kind'],position=n['physical'],label=n['name'],kind='phantom',radius=160))
            for n in self.ghosts.values():
                if not n['visible'] or n['hp'][0]<=0:continue
                if self.stage=='ordered':
                    if not self._order_visible():continue
                    current=self.order_done<len(self.order) and n['index']==self.order[self.order_done]
                else:
                    current=n['verified'] and not n['escaped'] and self.fan_count<3
                    if not current:continue
                sites.append(dict(key=f'ghost:{n["index"]}',position=n['physical'],label=n['name'],
                                  kind='next' if current else 'column',radius=170))
            fan=dict(origin=self.origin,direction=self.direction,radius=self.fan['range_cm'],
                     angle=self.fan['angle_degrees']) if self.mode=='fan' else None
            result['geometry']=dict(kind='lanfengyue',stage=self.stage,sites=sites,player=p,center=self.boss['physical'],
                                    near=near,cue=cue,fan=fan)
        return result

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r
        if view is None or token!=self.token or round_id!=self.round or command_id in self.commands:raise ValueError('蓝奉月机关指令已过期')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('蓝奉月交互距离、持蛊或控制条件不符')
        if self.stage=='shadows'and self._gu_level()>=10:return self._fail('寄生蛊达到十层')
        action,index,*tail=operation.split(':');index=int(index);now=r.clock()
        if action in('pass','take'):
            packets=r._notice('已传入单人承蛊灯。'if action=='pass'else'已接回寄生蛊，可以点灯。');self._event(operation)
            self.gu_holder=index if action=='pass'else'player';self.gu_stacks=1;self.gu_due=now+2;self.receive_after=now+3
        elif action=='light':
            if index!=self.correct_lamp:
                if self.wrong_lamps==2:return self._fail('连续三次点错灯')
                n=self.shadows['blade'];draft=copy.deepcopy(r.store.state);pair=(min(n['hp'][1],n['hp'][0]+n['hp'][1]*80//100),n['hp'][1])if n['hp'][0]>0 else n['hp']
                draft.travel['instance']['hp'][str(n['actor'])]=list(pair);packets=[build_unit_powers(n['actor'],hp=pair),*r._notice('点灯错误，存活刀影恢复80%最大气血。')]
                self._event(operation,draft);n['hp']=pair;self.wrong_lamps+=1
            else:
                n=self.shadows['mirage'];packets=[self._spawn_packet(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli']),*r._notice('正确灯照出绝情，10秒内攻击蜃影。')]
                self._event(operation);n['visible']=True;self.reveal_until=now+10;self.wrong_lamps=0
        else:
            n=list(self.ghosts.values())[int(tail[0])]
            if index!=n['lamp']:
                packets=r._notice('验灯错误，鬼已逃走；本轮无法清齐，第三次扇形时失败。');self._event(operation);n['escaped']=True;self.escaped+=1
            else:
                packets=[self._spawn_packet(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli']),*r._notice('灯下现鬼，须实际击杀。')]
                self._event(operation);n['verified']=True;n['visible']=True
        self.commands=(self.commands+[command_id])[-256:];return packets

    def _request(self,kind):
        if self.pending or self.r.clock()<self.retry:return
        if kind=='arena':layout=[dict(p,kind='lamp')for p in self.spec['lamps']]+[dict(p,kind=k)for k,p in self.spec['shadows'].items()]
        elif kind=='ordered':layout=[dict(p,kind='ordered',index=i)for i,p in enumerate(self.spec['ordered_ghosts'])]
        else:layout=[dict(self.spec['lamps'][lamp],npc_id=self.spec['possessed_ghost']['npc_id'],kind='possessed',index=i,lamp=lamp)for i,lamp in enumerate((0,1,3,4))]
        r=self.r;points=[dict(key=f'lanfengyue:{self.token}:{self.spawn_serial}:{i}',x=p['x'],y=p['y'],layer=self.boss['spawn_physical'][3])for i,p in enumerate(layout)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,points=points,layout=layout,ticket=ticket,answer=None,deadline=r.clock()+2,stage=self.stage)
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')}
        valid=answer is not None and now<=q['deadline']and answer.get('scene',r.scene)==r.scene and q['stage']==self.stage
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):valid=False;break
        if not valid:
            if answer is None:r.terrain.cancel_height(q['ticket'])
            self.pending=None;self.retry=now+1;return []
        nodes=[];packets=[];draft=copy.deepcopy(r.store.state)
        for p,original in zip(q['points'],q['layout']):
            a=self.spec['npcs'][str(original['npc_id'])]['attributes'];v=rows[p['key']];kind=original['kind']
            actor=(2<<48)|int.from_bytes(hashlib.sha256(p['key'].encode()).digest()[:6],'big');wire=(p['x'],p['y'],round(v['wire_z']),p['layer']);physical=(p['x'],p['y'],v['physical_z'],p['layer'])
            name=('子','寅','辰','午','申','戌')[original['index']]if kind=='ordered'else f'附身鬼{original["index"]+1}'if kind=='possessed'else a['szName']
            hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI']);row=dict(boss_id=2,template_id=int(a['dwNpcID']),name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            n=dict(row=row,name=name,kind=kind,actor=actor,hp=(hp,hp),dingli=(dp,dp),wire=wire,physical=physical,spawn_wire=wire,spawn_physical=physical,
                step=None,aggro=True,phase=0,next_attack=now+3,skill_ready={},skill_index=0,last_move=now,target_is_boss=False,enemy=True,visible=kind not in('mirage','possessed'),service=False,
                owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored offline document layout')
            if kind in('ordered','possessed'):n.update(index=original['index'],verified=False,escaped=False,solved=False)
            if kind=='possessed':n['lamp']=original['lamp']
            if n['visible']:packets.append(self._spawn_packet(n))
            if kind!='lamp':
                if n['visible']:packets.append(build_unit_powers(actor,hp=n['hp'],dingli=n['dingli']))
                draft.travel['instance']['hp'][str(actor)]=list(n['hp'])
            nodes.append(n)
        packets.extend(r._notice({'arena':'六灯与双影已落地；当前本人持蛊，点灯照出蜃影。','ordered':'鬼阵开启：按时辰顺序，错杀即失败；每6秒显形2秒。','possession':'百鬼潜行：逐灯验证后实杀，第三次扇形前清齐四鬼。'}[q['kind']]))
        self._event('spawn:'+q['kind'],draft)
        for n in nodes:
            if n['kind']!='lamp':r.dungeon_units[n['actor']]=n
        if q['kind']=='arena':
            self.lamps=[n for n in nodes if n['kind']=='lamp'];self.shadows={n['kind']:n for n in nodes if n['kind']!='lamp'}
            self.correct_lamp=r.rng.randrange(len(self.lamps));self.gu_due=now+2;self.next_fan=now+10
        else:
            self.ghosts={n['actor']:n for n in nodes};self.reveal_origin=now
            if q['kind']=='ordered':
                sequences=self.spec['ordered_sequences']
                self.order=list(sequences[r.rng.randrange(len(sequences))])
                self.order_visible_until=now+2;self.next_reveal=math.inf
                packets.extend(r._notice('鬼阵顺序为'+'、'.join(nodes[i]['name'] for i in self.order)))
            else:self.next_fan=now+5;self.fan_count=0
        self.pending=None;self.spawn_serial+=1;return packets

    def _transition(self,stage):
        r=self.r;old=[*self.shadows.values(),*self.ghosts.values()];draft=copy.deepcopy(r.store.state)
        actors={n['actor']for n in old}
        for actor in actors:draft.travel['instance']['hp'].pop(str(actor))
        draft.travel['instance']['dead']=[actor for actor in draft.travel['instance']['dead']if actor not in actors]
        packets=[build_npc_leave(n['actor'])for n in old if n['visible']];packets.extend(r._notice('双影已破，进入鬼阵。'if stage=='ordered'else'进入百鬼潜行。'if stage=='possession'else'鬼阵已清，首领锁血解除。'))
        self._event('stage:'+stage,draft)
        packets.extend(self._end_cast(0x200))
        for n in old:n['visible']=False;r.dungeon_units.pop(n['actor'])
        self.shadows={};self.ghosts={};self.stage=stage;self.phase=1 if stage=='ordered'else 2;self.mode='idle';self.pending=None;self.next_fan=r.clock()+5;return packets

    def prepare_death(self,proposed,node):
        if self.stage!='ordered'or node['actor']not in self.ghosts:return
        context=proposed.travel['instance']
        batch=[actor for actor in context['dead']if actor in self.ghosts and actor not in self.r.context['dead']]
        if len(batch)>1:
            receipt=f'lanfengyue:{self.token}:unordered-batch'
            if receipt not in context['casts']:context['casts']=(context['casts']+[receipt])[-256:]

    def _ordered_deaths(self):
        if not self.ghosts:return []
        dead=[self.ghosts[actor]for actor in self.r.context['dead']if actor in self.ghosts]
        if f'lanfengyue:{self.token}:unordered-batch'in self.r.context['casts']or[n['index']for n in dead]!=self.order[:len(dead)]:return self._fail('鬼阵击杀顺序错误或同次击杀多鬼')
        new=[n for n in dead if not n['solved']]
        if not new:return []
        packets=self.r._notice('按序斩'+'、'.join(n['name']for n in new));self._event('ordered-death')
        for n in new:n['solved']=True
        self.order_done+=len(new);return packets

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _air(self):
        r=self.r;s=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if s is None:return False
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),s).get('original_native_is_air')is True

    def hit_inside(self,kind,p,actor=0):
        if kind=='shadow':
            n=next((n for n in self.shadows.values()if n['actor']==actor),None)
            return n is not None and n['hp'][0]>0 and n['visible']and(n['kind']!='mirage'or self.r.clock()<self.reveal_until)and self.r.clock()>=n['next_attack']and self._distance(p,n['physical'])<=700
        if self.mode!=kind or self.r.clock()<self.due or p[3]!=self.origin[3]:return False
        if kind=='soul':return self._distance(p,self.origin)<=5500 and not self.escaped_soul and not self._air()
        dx=p[0]-self.origin[0];dy=p[1]-self.origin[1]
        angle=math.atan2(dy,dx)-self.direction;angle=(angle+math.pi)%(2*math.pi)-math.pi
        return (math.hypot(dx,dy)<=self.fan['range_cm'] and abs(p[2]-self.origin[2])<=self.fan['max_vertical_difference_cm']
                and abs(angle)<=math.radians(self.fan['angle_degrees'])/2)

    def _finished_attack(self,kind):
        if kind=='fan':
            if self.stage=='possession':self.fan_count+=1
            self.mode='soul_wait';self.due=self.r.clock()+8
        else:self.mode='idle';self.next_fan=max(self.fan_started+20,self.r.clock()+1)

    def _attack_poll(self,p):
        r=self.r;now=r.clock()
        if self._controlled(self.boss['actor'])or now<npc_shangshan_cast_until(self.boss):
            if self.mode!='idle':
                kind=self.mode
                self._event('attack-cancel');self.mode='idle';self.next_fan=now+3
                packets=self._end_cast(0x200)
                return packets+r._notice('蓝奉月连招被控制打断。')
            return []
        if self.mode=='idle':
            if now<self.next_fan:return []
            origin=self.boss['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0]);sid=self.spec['skills']['fan']
            flow=(r.flow+1)&65535
            packets=[build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x21,caster_direction=direction),*r._notice('扇形吸附：2秒后判定，侧移到锁定方向外。')]
            self._event('fan-open');r.flow=flow;self.cast=(sid,flow,direction)
            self.mode='fan';self.due=now+2;self.fan_started=now;self.origin=origin;self.direction=direction;return [*self._hold(),*packets]
        if now<self.due:return []
        if self.mode=='soul_wait':
            sid=self.spec['skills']['soul'];flow=(r.flow+1)&65535
            packets=[build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x21),*r._notice('爆魂决起手：1秒后全场吸附，保持原生腾空或现在解控。')]
            self._event('soul-open');r.flow=flow;self.cast=(sid,flow,None)
            self.mode='soul';self.soul_at=now;self.due=now+1;self.escaped_soul=False;return packets
        kind=self.mode
        if self.hit_inside(kind,p):
            amount=min(2**31-1,r.store.state.powers[0][1]*(40 if kind=='fan'else 80)//100)
            before=self.serial
            packets=r._attack(p,environment=LanfengyueHit(self,self.serial,(self.boss['actor'],),tuple(p),amount,skill_id=self.spec['skills'][kind],kind=kind))
            return packets+self._end_cast(0x400)if self.serial!=before else packets
        packets=r._notice('已避开'+('扇形吸附。'if kind=='fan'else'爆魂决。'));self._event(kind+'-miss');self.serial+=1;self._finished_attack(kind);return packets+self._end_cast(0x400)

    def poll(self,*,position_ready=True):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;s=r._sample() if position_ready else None
        if s is None and (not self.lamps or self.stage in ('ordered','possession') and not self.ghosts):return []
        now=r.clock()
        if self.started is None:self.started=now
        if self.pending:return self._ground_poll()
        if not self.lamps:self._request('arena');return []
        if self.stage=='shadows':
            level=self._gu_level()
            if level>=10:return self._fail('寄生蛊达到十层')
            n=self.shadows['mirage']
            if n['visible']and now>=self.reveal_until and n['hp'][0]>0:
                packets=[build_npc_leave(n['actor']),*r._notice('蜃影再次隐去，重新根据方向点灯。')]
                self._event('mirage-hide')
                n['visible']=False
                self.correct_lamp=(self.correct_lamp+1+r.rng.randrange(5))%6
                return packets
            # 普通叠层提示让位给已经到点的扇形或爆魂决，十层判负仍优先。
            if level>self.gu_stacks and (s is None or self.mode=='idle' or now<self.due):
                packets=r._notice(f'寄生蛊增至{level}层。')
                # 自然叠层不改变持蛊者，已提交的传蛊仍按实际到达时间判定十层。
                self._event(f'gu-tick:{level}',advance=False)
                self.gu_due+=(level-self.gu_stacks)*2;self.gu_stacks=level
                return packets
            if all(n['hp'][0]<=0 for n in self.shadows.values())and self.boss['hp'][0]<=self.boss['hp'][1]*40//100:
                return self._transition('ordered'if r.context['map_id']==11562 else'possession')
        elif self.stage=='ordered':
            if not self.ghosts:self._request('ordered');return []
            packets=self._ordered_deaths()
            if packets:return packets
            if self.order_done==6:return self._transition('possession')
            visible=s is not None and now>=self.next_reveal
            nodes=[n for n in self.ghosts.values()if n['hp'][0]>0 and(n['visible']and now>=self.order_visible_until or not n['visible']and visible)]
            if nodes:
                packets=[]
                for n in nodes:packets.extend([self._spawn_packet(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli'])]if visible else[build_npc_leave(n['actor'])])
                self._event('ghost-visibility')
                for n in nodes:n['visible']=visible
                if visible:self.reveal_origin=now;self.order_visible_until=now+2;self.next_reveal=math.inf
                else:self.next_reveal=now+4
                return packets
        elif self.stage=='possession':
            if not self.ghosts:self._request('possession');return []
            if self.escaped==0 and all(n['hp'][0]<=0 for n in self.ghosts.values()):return self._transition('complete')
            if self.fan_count>=3:return self._fail('第三次扇形仍未验杀全部四鬼')
        if s is None:return []
        p=s[0]
        packets=self._attack_poll(p)
        if packets:return packets
        for n in self.shadows.values():
            if now>=npc_shangshan_cast_until(n)and self.hit_inside('shadow',p,n['actor'])and not self._controlled(n['actor']):
                sid=self.spec['skills']['basic'][0]
                return r._attack(p,environment=LanfengyueHit(self,self.serial,(n['actor'],),tuple(p),0,skill_id=sid,source_actor=n['actor'],ordinary_skill=sid,kind='shadow'))
        return []


def attack_options(mid,bid,options):
    if mid not in(11561,11562)or bid!=2:return options
    return [o for o in options if o['skill_id']in resources()['encounters'][str(mid)]['skills']['basic']]
