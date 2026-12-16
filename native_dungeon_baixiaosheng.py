"""百晓生八波棋局；单人运棋与数字补位是有来源标记的离线规则。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_npc_stop
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

NAMES={'black':'黑','white':'白'}


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/baixiaosheng.json').read_bytes())
    if data['schema']!='offline-document-baixiaosheng-v1':raise ValueError('百晓生机制数据版本不符')
    return data


@dataclass(frozen=True)
class BaixiaoshengHit(HazardHit):
    kind:str='pulse'

    @property
    def receipt(self):return f'baixiaosheng:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('百晓生来袭来源已变化')
        if self.actors!=(m.boss['actor'],)or m._cast_locked():raise ValueError('百晓生已受控或来源不符')
        if not m.hit_inside(self.kind,self.position):raise ValueError('百晓生来袭时间或范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        plan=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['百晓生文档时间与原候选技能载体；伤害、圆形大小和单人棋局是明确离线补充。']
        return plan

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('百晓生来袭尚未提交')
        m.serial+=1;m.round+=1;m._finish_effect(self.kind)


class Baixiaosheng:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters']['16002']
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.phase=0
        self.wave=0;self.board_mode='wait';self.board_due=0;self.next_wave=0;self.pending=None;self.retry=0;self.spawn_serial=0
        self.nodes=[];self.slots=[];self.balls={};self.digits=[];self.placed=set();self.carry=None
        self.numbers={'black':0,'white':0};self.solved=set();self.commands=[];self.failures=0
        self.effects={};self.circle_done=False;self.next_pulse=0;self.pulse_count=0;self.seal_count=0
        self.weak_until=0;self.weak_ready=True;self.weak_count=0

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _controlled(self,actor):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(entry and entry.controlled(actor,include_npc_suppression=False))or actor==self.r.mall.actor and self.r.clock()<self.r.document_control.stagger_until

    def _cast_locked(self):
        return self._controlled(self.boss['actor'])or self.r.clock()<npc_shangshan_cast_until(self.boss)

    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _event(self,tag):
        r=self.r;receipt=f'baixiaosheng:{self.token}:event:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('百晓生机关事件已结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft);self.round+=1

    def _leave(self):return [build_npc_leave(n['actor'])for n in self.nodes if n['visible']]

    def _clear_board(self):
        self.nodes=[];self.slots=[];self.balls={};self.digits=[];self.placed=set();self.carry=None;self.pending=None

    def cleanup(self):
        packets=self._leave()+[self._effect_end(kind,0x200)for kind in self.effects]
        self._clear_board();self.effects={};self.weak_until=0;self.board_mode='wait'
        return packets

    def _effect_end(self,kind,routine):
        return build_cast_visual_probe(self.spec['skills'][kind],self.boss['actor'],self.effects[kind]['flow'],routine=routine)

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or'baixiaosheng-document'in combatant.adapter_notes:return combatant
        return replace(combatant,hp_floor=0 if self.r.clock()<self.weak_until else min(1,combatant.hp),
            adapter_notes=(*combatant.adapter_notes,'baixiaosheng-document'))

    def state(self):
        if not self.active()or self.started is None:return None
        r=self.r;now=r.clock();sample=r._sample();p=sample[0]if sample else None
        free=p is not None and not self._controlled(r.mall.actor);ops=[]
        text=f'已解{self.wave}/8波；黑数{self.numbers["black"]}，白数{self.numbers["white"]}。'
        if self.board_mode=='count':
            w=self.spec['waves'][self.wave];text+=f' 本波需{w["count"]}枚{NAMES[w["side"]]}子，已落{len(self.placed)}；封盘余{max(0,self.board_due-now):.1f}秒。携带{NAMES[self.carry] if self.carry else "无"}子。'
            for i,n in enumerate(self.slots):
                placed=i in self.placed;enabled=free and now<self.board_due and self._distance(p,n['physical'])<=200
                ops.append(dict(id=f'take:{i}'if placed else f'place:{i}',label=f'取回{i+1}号棋子'if placed else f'在{i+1}号棋位落子',
                    enabled=bool(enabled and(self.carry is None if placed else self.carry==w['side']))))
            ops.append(dict(id='discard',label='放下携带棋子',enabled=bool(free and self.carry is not None and now<self.board_due)))
            ops.append(dict(id='seal',label='按当前落子数量封盘',enabled=bool(free and now<self.board_due and any(self._distance(p,n['physical'])<=200 for n in self.slots))))
        elif self.board_mode=='numeric':
            color='white'if self.wave==6 else'black';targets=[n['number']for n in self.digits if(color,n['number'])not in self.solved]
            text+=f' {NAMES[color]}数字局：触同色球每次+1，数值依次到{targets}时碰对应棋童，4预填+4数字补位；余{max(0,self.board_due-now):.1f}秒。'
        elif self.wave==6 and self.boss['hp'][0]*100>self.boss['hp'][1]*49:text+=' 前六波已解，将血量压至49%后继续数字残局。'
        if now<self.weak_until:text+=f' 认输停手余{self.weak_until-now:.1f}秒，可以击杀。'
        elif self.wave==8:text+=' 残局全破；须低于49%开启8.5秒输出，过窗后等下一次周期全屏结算。'
        for kind,e in self.effects.items():text+=f' {"圆形"if kind=="circle"else"封盘全屏"if kind=="seal"else"周期全屏"}余{max(0,e["due"]-now):.1f}秒。'
        return dict(token=self.token,round=self.round,title='百晓生 · 八波黑白残局',text=text,operations=ops)

    def _spawn_packet(self,n,*,placed=False):
        spec=self.spec['npcs'][str(self.spec['waves'][self.wave]['npc_id'])]if placed else n['spec']
        a=spec['attributes'];w=n['wire'];name=f'{NAMES[self.spec["waves"][self.wave]["side"]]}子·{n["index"]+1}'if placed else n['name']
        return build_npc_spawn(NpcSpawn(n['actor'],int(a['dwNpcID']),*w[:3],layer=w[3],name=name,level=int(a['nLevel']),camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def interact(self,operation,token,round_id,command_id):
        view=self.state()
        if view is None or token!=self.token or round_id!=self.round or command_id in self.commands:raise ValueError('百晓生机关指令已过期')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('需在封盘前携正确棋子靠近棋位，且不处于控制中')
        if operation=='seal':packets=self._seal(len(self.placed)==self.spec['waves'][self.wave]['count'])
        elif operation=='discard':
            packets=self.r._notice('已放下携带棋子。');self._event('discard:'+command_id);self.carry=None
        else:
            action,index=operation.split(':');index=int(index);n=self.slots[index];placing=action=='place'
            packets=[build_npc_leave(n['actor']),self._spawn_packet(n,placed=placing)]
            self._event(operation+':'+command_id)
            if placing:self.placed.add(index);self.carry=None
            else:self.placed.remove(index);self.carry=self.spec['waves'][self.wave]['side']
        self.commands=(self.commands+[command_id])[-256:];return packets

    def _request_wave(self):
        if self.pending or self.r.clock()<self.retry:return
        w=self.spec['waves'][self.wave];specs=[]
        if self.wave<6:
            marker=self.spec['npcs'][str(20121903 if w['side']=='black'else 20121933)]
            specs=[dict(spec=marker,point=p,kind='slot',name=f'待落棋位·{i+1}')for i,p in enumerate(w['layout_points'])]
        else:
            color='white'if self.wave==6 else'black';targets=self.spec['numeric_targets'][color]
            specs=[dict(spec=self.spec['npcs'][str(n['npc_id'])],point=n['point'],kind='digit',color=color,number=n['document_number'],name=f'{NAMES[color]}缺·{n["document_number"]}')for n in targets]
            numbers={n['point']['point_id']for n in targets}
            points=[p for p in w['layout_points']if p['point_id']not in numbers][:4]
            fixed=self.spec['npcs'][str(20121934 if w['side']=='black'else 20121935)]
            specs.extend(dict(spec=fixed,point=p,kind='fixed',name=f'单人预填·{i+1}')for i,p in enumerate(points))
        origin=self.boss['spawn_physical']
        for color in ('black','white'):
            ball=self.spec['balls'][color];dx,dy=ball['point']['offset_cm']
            specs.append(dict(spec=ball,point=dict(x=origin[0]+dx,y=origin[1]+dy),kind='ball',color=color,name=NAMES[color]+'球·触碰取子'))
        points=[dict(key=f'baixiao:{self.token}:{self.spawn_serial}:{i}',x=round(n['point']['x']),y=round(n['point']['y']),layer=origin[3])for i,n in enumerate(specs)]
        r=self.r;ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(ticket=ticket,points=points,specs=specs,wave=self.wave,deadline=r.clock()+2,answer=None)
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending;now=r.clock()
        if q is None:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')}
        valid=answer is not None and now<=q['deadline']and answer.get('scene',r.scene)==r.scene and q['wave']==self.wave and self.board_mode=='wait'
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):valid=False;break
        if not valid:self.pending=None;self.retry=now+1;return []
        nodes=[];packets=[]
        for i,(p,s)in enumerate(zip(q['points'],q['specs'])):
            v=rows[p['key']];actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.spawn_serial}:{i}'.encode()).digest()[:6],'big')
            n=dict(s,actor=actor,wire=(p['x'],p['y'],round(v['wire_z']),p['layer']),physical=(p['x'],p['y'],v['physical_z'],p['layer']),visible=True,index=i)
            if s['kind']=='ball':n.update(ready=now,armed=True)
            nodes.append(n);packets.append(self._spawn_packet(n))
        packets.extend(r._notice(f'第{self.wave+1}波棋局已落地，'+('走到同色球取子，运至棋位落子；到期数量必须准确。'if self.wave<6 else'吃球累加当前颜色数字，数值准确时碰对应棋童。')))
        self._event('spawn-wave');self.nodes=nodes;self.slots=[n for n in nodes if n['kind']=='slot'];self.digits=[n for n in nodes if n['kind']=='digit']
        self.balls={n['color']:n for n in nodes if n['kind']=='ball'};self.board_mode='count'if self.wave<6 else'numeric'
        self.board_due=now+(300 if self.wave<6 else 180);self.spawn_serial+=1;self.pending=None;return packets

    def _board_contact(self,p):
        now=self.r.clock()
        if self._controlled(self.r.mall.actor):return []
        for color,n in self.balls.items():
            distance=self._distance(p,n['physical'])
            if distance>300:n['armed']=True
            if not n['visible']and now>=n['ready']:
                packets=[self._spawn_packet(n)];self._event('ball-return:'+color);n['visible']=True;return packets
            if n['visible']and n['armed']and distance<=150 and(self.board_mode=='numeric'or self.carry is None):
                packets=[build_npc_leave(n['actor'])];self._event('ball-take:'+color)
                n['visible']=False;n['ready']=now+3;n['armed']=False
                if self.board_mode=='count':self.carry=color
                else:self.numbers[color]+=1
                return packets
        if self.board_mode=='numeric':
            nearby=[n for n in self.digits if(n['color'],n['number'])not in self.solved and self._distance(p,n['physical'])<=100]
            if nearby:
                n=min(nearby,key=lambda n:self._distance(p,n['physical']));color=n['color']
                if self.numbers[color]!=n['number']:return self._seal(False)
                packets=[build_npc_leave(n['actor']),*self.r._notice(f'{NAMES[color]}数{n["number"]}补位成功。')];self._event('number:'+str(n['number']))
                n['visible']=False;self.solved.add((color,n['number']));return packets
        return []

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            fraction=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+fraction*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            start=s.get('wire_start',b['wire']);b['wire']=tuple(round(start[i]+fraction*(s['wire_end'][i]-start[i]))for i in range(3))+(start[3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _open_effect(self,kind,due):
        if self._cast_locked():return []
        flow=(self.r.flow+1)&65535
        packets=[build_cast_visual_probe(self.spec['skills'][kind],self.boss['actor'],flow,routine=0x21),
            *self.r._notice('圆形棋气：离开首领20米，随后准备落子。'if kind=='circle'else'百晓生全屏将至，判定时保持原生腾空。')]
        self._event('open:'+kind);self.r.flow=flow;packets.extend(self._hold());self.effects[kind]=dict(due=due,origin=self.boss['physical'],flow=flow)
        return packets

    def _seal(self,success):
        r=self.r;now=r.clock();packets=self._leave();locked=self._cast_locked()
        notice='封盘成功'if success else'残局作废，八波进度清零'
        self._event('seal:'+str(success));self._clear_board();self.wave=self.wave+1 if success else 0;self.board_mode='wait';self.next_wave=now+5
        if not success:self.numbers={'black':0,'white':0};self.solved=set();self.failures+=1
        if locked:return [*packets,*r._notice(notice+'。')]
        r.flow=(r.flow+1)&65535
        visual=build_cast_visual_probe(self.spec['skills']['seal'],self.boss['actor'],r.flow,routine=0x21)
        self.effects['seal']=dict(due=now+2,origin=self.boss['physical'],flow=r.flow)
        return [*packets,visual,*r._notice(notice+'，2秒后全屏。'),*self._hold()]

    def _air(self):
        r=self.r;sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),sample).get('original_native_is_air')

    def hit_inside(self,kind,p):
        e=self.effects.get(kind)
        if e is None or self.r.clock()<e['due']:return False
        if kind!='circle':return self._air()is not True
        return p[3]==e['origin'][3]and abs(p[2]-e['origin'][2])<=300 and math.dist(p[:2],e['origin'][:2])<=2000

    def _finish_effect(self,kind,*,resolved=True):
        self.effects.pop(kind)
        if kind=='circle':self.circle_done=True
        elif kind=='seal':self.seal_count+=int(resolved)
        else:
            self.pulse_count+=int(resolved);self.next_pulse+=(int(max(0,self.r.clock()-self.next_pulse)//30)+1)*30
            if resolved and self.wave==8:self.weak_ready=True

    def _impact(self,kind,p):
        if self._cast_locked():raise ValueError('百晓生已受控，当前招式不能结算')
        if kind not in self.effects or self.r.clock()<self.effects[kind]['due']:raise ValueError('百晓生招式未到结算时点')
        finish=self._effect_end(kind,0x400)
        if self.hit_inside(kind,p):
            percent=50 if kind=='circle'else 80
            before=self.serial
            packets=self.r._attack(p,environment=BaixiaoshengHit(self,self.serial,(self.boss['actor'],),tuple(p),
                min(2**31-1,self.r.store.state.powers[0][1]*percent//100),skill_id=self.spec['skills'][kind],kind=kind))
            return [*packets,finish]if self.serial!=before else packets
        packets=self.r._notice('已避开圆形棋气。'if kind=='circle'else'全屏判定时原生腾空，已避开。')
        self._event('avoid:'+kind);self.serial+=1;self._finish_effect(kind);return [*packets,finish]

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        p=sample[0]
        if self.started is None:self.started=now;self.next_pulse=now+30
        if self.boss['hp'][0]*100<=self.boss['hp'][1]*49:self.phase=1
        if now<self.weak_until:return []
        if self.weak_until:
            packets=r._notice('认输输出窗结束；残局保留，等待下一次周期全屏后再开窗。');self._event('weak-end');self.weak_until=0;self.weak_ready=False
            if self.next_pulse<=now:self.next_pulse+=(int((now-self.next_pulse)//30)+1)*30
            return packets
        locked=self._cast_locked()
        if locked and self.effects:
            kinds=list(self.effects);self._event('cancel-effects')
            cancels=[self._effect_end(kind,0x200)for kind in kinds]
            for kind in kinds:self._finish_effect(kind,resolved=False)
            return [*cancels,*self._hold(),*r._notice('百晓生受控，当前招式取消，棋局期限保持。')]
        due=[(e['due'],kind)for kind,e in self.effects.items()if now>=e['due']]
        if due:return self._impact(min(due)[1],p)
        if self.wave==8 and self.weak_ready and not self.effects and self.boss['hp'][0]*100<self.boss['hp'][1]*49:
            packets=r._notice('八波全破且血量低于49%，百晓生认输停手8.5秒。');self._event('weak')
            self.weak_until=now+8.5;self.weak_count+=1;return [*packets,*self._hold()]
        if not locked:
            if 'pulse'not in self.effects and now>=self.next_pulse-3:
                return self._open_effect('pulse',max(self.next_pulse,now+3))
            if not self.circle_done and'circle'not in self.effects and now>=self.started+10:
                return self._open_effect('circle',now+2)
        if self.board_mode in('count','numeric'):
            complete=self.board_mode=='numeric'and all((n['color'],n['number'])in self.solved for n in self.digits)
            if complete or now>=self.board_due:return self._seal(complete or self.board_mode=='count'and len(self.placed)==self.spec['waves'][self.wave]['count'])
            return self._board_contact(p)
        if self.pending:return self._ground_poll()
        if self.wave<8 and self.circle_done and now>=self.next_wave and(self.wave<6 or self.phase==1):self._request_wave()
        return []


def attack_options(mid,bid,options):
    if mid!=16002 or bid!=5:return options
    return [o for o in options if o['skill_id']in resources()['encounters']['16002']['rotation']]
