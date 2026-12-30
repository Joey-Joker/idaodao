"""鬼捕阴：刺髓接段、半场地刺、实地落石及少数决。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_hazard import HazardHit
from native_dungeon_cast_visuals import CastVisuals
from native_zhenwu_visual_resources import npc_shangshan_skill_out
from skill_protocol import build_cast_visual_probe

ORDINARY_CASTS=('basic','stab','chain')


@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/guibuyin.json').read_bytes())
    if d['schema']!='offline-document-guibuyin-v1':raise ValueError('鬼捕阴机制数据版本不符')
    return d


@dataclass(frozen=True)
class GuibuyinHit(HazardHit):
    kind:str='basic'
    job_id:int=0
    vote_receipt:str=''

    @property
    def receipt(self):return self.vote_receipt if self.kind=='vote'else f'guibuyin:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('鬼捕阴来袭来源已变化')
        if self.source is not m.boss or not self.actors or self.actors!=m.contacts(self.kind,self.position,self.job_id):raise ValueError('鬼捕阴来袭时点或几何已变化')
        if self.kind=='vote'and self.vote_receipt!=m._vote_receipt(self.position):raise ValueError('鬼捕阴判题结果已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();m=self.controller;r=m.r
        if self.ordinary_skill:
            from native_dungeon_damage import quote_npc_attack,POLICY
            data=r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)]);node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
            if self.kind=='chain':node['fields']['m_fLifeDamageFactor']*=m.rules['p1_stab_chain']['followup_factor_weights'][m.jobs[self.job_id]['index']]
            plan=quote_npc_attack(self.skill_id,r._npc(),defender,policy=POLICY,rng=r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors);return plan
        plan=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['鬼捕阴附件回调缺失的明确离线伤害；实际职业保护、判题与层数同一次Store。'];return plan

    def prepare_shared(self,draft):
        m=self.controller;job=m.jobs[self.job_id]
        if draft.travel['instance']['hp'][str(m.boss['actor'])][0]<=0:return []
        if self.kind=='rock':return m._retire(draft,[job['marker']])
        return []

    def committed(self,plan):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('鬼捕阴来袭尚未提交')
        m.serial+=1;m.round+=1
        if m.r.context['hp'][str(m.boss['actor'])][0]<=0:
            m.post_packets+=m.visuals.end(self.job_id,0x400)+m.visuals.clear();return
        m._resolved(self.job_id,hit=any(h['hit']for h in plan['hits']))


class Guibuyin:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id']);self.challenge=self.mid in('11605','11607')
        self.spec=resources()['encounters'][self.mid];self.rules=resources()['rules'];self.token=uuid.uuid4().hex
        self.closed=False;self.failed=False;self.started=None;self.phase=0;self.phase_target=0;self.minority_unlocked=False
        self.round=0;self.serial=1;self.generation=0;self.jobs={};self.job_serial=0;self.nodes={};self.ground={}
        self.pending=None;self.query_serial=0;self.retry=0;self.next_basic=math.inf;self.next_special=0
        self.p1_due=dict(stab=math.inf,pull=math.inf,spikes=math.inf);self.continuation=None;self.left_first=True
        self.rock_wave=None;self.next_rock=math.inf;self.question=None;self.question_count=0;self.next_question=math.inf;self.stacks=0;self.vote_ground=None;self.vote_retry=0
        self.post_packets=[];self.history=[];self.vote_results=[];self.motion_receipts=[];self.seen={};self.visuals=CastVisuals()

    def active(self):return not self.closed and not self.failed and self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def action_committed(self):return []

    def _event(self,tag,draft=None):
        if draft is None:draft=copy.deepcopy(self.r.store.state)
        receipt=f'guibuyin:{self.token}:event:{self.round}:{tag}'
        if receipt in self.r.context['casts']:raise ValueError('鬼捕阴事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        self.r._commit(draft);self.round+=1;return []

    def store_committed(self):
        if self.closed:return
        hp,maximum=self.r.context['hp'][str(self.boss['actor'])]
        if hp<=0:return
        thresholds=self.rules['phases']['challenge_percent'if self.challenge else'normal_percent']
        self.phase_target=max(self.phase_target,sum(hp*100<=maximum*v for v in thresholds))
        if self.challenge and hp*100<=maximum*self.rules['minority']['threshold']:self.minority_unlocked=True

    def prepare_death(self,draft,node):
        if node is self.boss:self._retire(draft,list(self.nodes))

    def _retire(self,draft,actors):
        ctx=draft.travel['instance'];actors=set(actors)
        for actor in actors:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[actor for actor in ctx['dead']if actor not in actors]
        return [build_npc_leave(actor)for actor in actors]

    def _install_retired(self,actors):
        for actor in actors:self.nodes.pop(actor);self.r.dungeon_units.pop(actor)

    def project(self,c):
        if not self.active()or c.actor_id not in self.nodes or'guibuyin-document'in c.adapter_notes:return c
        n=self.nodes[c.actor_id]
        return replace(c,position=n['physical'],visible=True,enemy=False,hp_floor=c.hp,adapter_notes=(*c.adapter_notes,'guibuyin-document'))

    def _node(self,template,name,physical,wire,slot):
        a=self.spec['npcs'][str(template)]['attributes'];actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.generation+1}:{slot}'.encode()).digest()[:6],'big')
        row=dict(boss_id=2,template_id=template,name=name,level=int(a['nLevel']),max_hp=1,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        return dict(actor=actor,row=row,hp=(1,1),dingli=(0,0),physical=physical,wire=wire,step=None,visible=True,enemy=False,service=True,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,generation=self.generation+1,kind=slot)

    def _spawn_packet(self,n):
        w=n['wire'];return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=0,nature=0))

    def _request(self,kind,paths,**extra):
        if self.pending is not None or self.r.clock()<self.retry:return
        points=[];layout=[]
        for owner,path in paths.items():
            for i,p in enumerate(path):points.append(dict(key=f'gbyin:{self.token}:{self.query_serial}:{owner}:{i}',x=round(p[0]),y=round(p[1]),layer=p[3]));layout.append((owner,i))
        ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,paths=paths,points=points,layout=layout,ticket=ticket,answer=None,deadline=self.r.clock()+self.rules['geometry']['ground_timeout'],extra=extra);self.query_serial+=1
        else:self.retry=self.r.clock()+1

    def _ground_poll(self):
        q=self.pending;r=self.r;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene;paths={};wires={};height={}
        for point,(owner,i)in zip(q['points'],q['layout']):
            v=rows.get(point['key'])
            if v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):valid=False;break
            if abs(v['physical_z']-height.get(owner,self.boss['physical'][2]))>self.rules['geometry']['ground_max_step']:valid=False;break
            height[owner]=v['physical_z'];paths.setdefault(owner,[]).append((point['x'],point['y'],v['physical_z'],point['layer']));wires.setdefault(owner,[]).append((point['x'],point['y'],round(v['wire_z']),point['layer']))
        if not valid:self.pending=None;self.retry=now+1;return []
        packets=[]
        if q['kind']=='layout':
            self._event('layout');self.ground={key:(p[0],wires[key][0])for key,p in paths.items()};self.started=r.clock();self.next_basic=self.started+self.rules['basic']['first']
            self.p1_due=dict(stab=self.started+self.rules['p1_stab_chain']['stab_first'],pull=self.started+self.rules['p1_pull_spikes']['first'],spikes=self.started+self.rules['p1_alternating_spikes']['first'])
            packets+=r._notice('鬼捕阴：刺髓后完整2秒接闪乱斩，解控后侧移；地刺按半场躲避。落石有三次锁点，第三圈扩大。挑战39%另开少数决。')
        elif q['kind']=='rock':
            index=q['extra']['index'];n=self._node(self.rules['rocks']['visual_marker_template'],f'落石{index+1}·半径{self.rules["rocks"]["radii"][index]}',paths['rock'][0],wires['rock'][0],'rock')
            draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(n['actor'])]=[1,1];self._event(f'rock-open:{index}',draft);self.nodes[n['actor']]=n;r.dungeon_units[n['actor']]=n;self.generation+=1;now=r.clock()
            if index==0:self.rock_wave=dict(opened=now,index=0);self.next_rock=now+self.rules['rocks']['interval']
            else:self.rock_wave['index']=index
            warning=self.rules['rocks']['first_warning'if index==0 else'next_warning'];self._job('rock',warning,skill_id=self.rules['rocks']['carrier'],origin=n['physical'],marker=n['actor'],radius=self.rules['rocks']['radii'][index],index=index)
            self.continuation=None;packets+=[self._spawn_packet(n)];packets+=r._notice(f'第{index+1}次落石：{warning}秒后命中斧子标记，半径{self.rules["rocks"]["radii"][index]/100:g}米'+('，第三圈扩大，三段跳接穿云或实际移出范围。'if index==2 else'，离开当前落点。'))
        elif q['kind']=='question':
            old=[a for a,n in self.nodes.items()if n['kind']!='rock'];made=[]
            for side,label in(('yes','然'),('no','否')):made.append(self._node(self.rules['minority']['visible_marker_template'],'少数决·'+label,paths[side][0],wires[side][0],side))
            for i,template in enumerate(self.rules['minority']['voter_templates']):made.append(self._node(template,'投票代理'+str(i+1),paths['voter'+str(i)][0],wires['voter'+str(i)][0],'voter'+str(i)))
            draft=copy.deepcopy(r.store.state);packets+=self._retire(draft,old)
            for n in made:draft.travel['instance']['hp'][str(n['actor'])]=[1,1]
            self._event('question-open',draft);self._install_retired(old)
            for n in made:self.nodes[n['actor']]=n;r.dungeon_units[n['actor']]=n;packets.append(self._spawn_packet(n))
            self.generation+=1;now=r.clock();self.question_count+=1
            self.ground.update({side:(paths[side][0],wires[side][0])for side in('yes','no')})
            self.question=dict(number=self.question_count,opened=now,due=now+self.rules['minority']['warning_seconds'],voters=[n['actor']for n in made[2:]],majority=q['extra']['majority']);self.next_question=now+self.rules['minority']['interval']
            self.vote_ground=None;self.vote_retry=0
            self._job('vote',self.rules['minority']['warning_seconds'],skill_id=112112,origin=self.boss['physical'])
            question=resources()['original_bindings']['minority']['question_chats'][str(self.rules['minority']['questions'][(self.question_count-1)%4])]
            text=question['attributes']['szContents']
            packets+=r._notice(f'少数决第{self.question_count}题：{text} 当前代理投票：'+('然2、否1'if q['extra']['majority']=='yes'else'然1、否2')+'。12秒内实际站到少人一侧，形成2:2安全；空中不算选择。')
        self.pending=None;return packets

    def _job(self,kind,warning,**extra):
        self.job_serial+=1;now=self.r.clock();j=dict(id=self.job_serial,kind=kind,opened=now,due=now+warning,source=self.boss['actor']);j.update(extra);self.jobs[j['id']]=j;return j

    def _superarmor(self):
        r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if e is None:return False
        scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance);now=r.clock()
        from native_career_sequence_immunity import active
        for tag,lease in(e.state or{}).get('status',{}).get('career_effect_leases',{}).items():
            if lease.get('kind')!='superarmor'or lease['target']!=r.mall.actor or tuple(lease['scope'])!=scope or not active(e,lease,now)or not lease.get('sequence_owner')and now>=lease['until']:continue
            flow=lease.get('sequence_owner',{}).get('flow',int(tag.rsplit(':',1)[1]));cast=r.casts.get((lease['source'],flow))
            if cast is None or not cast['charged']or not cast['accepted']or cast['instance']!=r.instance or cast['scene']!=r.scene or cast.get('entry_controller')!=id(e):continue
            if any(v.startswith('entry:'+cast['entry_prefix']+':')for v in r.context['casts']):return True
        return False

    def _side(self,p,*,ground_z=None):
        for side in('yes','no'):
            ground=self.ground[side][0]
            if p[3]==ground[3]and abs(p[2]-(ground[2]if ground_z is None else ground_z))<=self.rules['minority']['max_height']and math.dist(p[:2],ground[:2])<=self.rules['minority']['side_radius']:return side
        return None

    def _vote_ground_ready(self,p):
        q=self.vote_ground
        return q is not None and q['question']==self.question['number']and q['origin']==tuple(p)and q['ground']is not None

    def _vote_ground_poll(self,p):
        r=self.r;now=r.clock();q=self.vote_ground
        if q is not None and(q['question']!=self.question['number']or q['origin']!=tuple(p)):self.vote_ground=None;q=None
        if q is None:
            if now<self.vote_retry:return False
            point=dict(key=f'gbyin-vote:{self.token}:{self.question["number"]}:{self.query_serial}',x=round(p[0]),y=round(p[1]),layer=p[3]);self.query_serial+=1
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[point],r._sample()[1][2])
            if ticket:self.vote_ground=dict(question=self.question['number'],origin=tuple(p),point=point,ticket=ticket,answer=None,ground=None,deadline=now+self.rules['geometry']['ground_timeout'])
            else:self.vote_retry=now+1
            return False
        if q['ground']is not None:return True
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return False
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};point=q['point'];v=rows.get(point['key'])
        if answer is None or now>q['deadline']or answer.get('scene')!=r.scene or v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):
            self.vote_ground=None;self.vote_retry=now+1;return False
        q['ground']=(point['x'],point['y'],v['physical_z'],point['layer']);return True

    def _votes(self,p):
        counts=dict(yes=0,no=0)
        for actor in self.question['voters']:
            side=self._side(self.nodes[actor]['physical'])
            if side is not None:counts[side]+=1
        side=self._side(p,ground_z=self.vote_ground['ground'][2])if self._vote_ground_ready(p)else self._side(p)
        from native_air_fact import project
        r=self.r;sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is not None and project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),sample).get('original_native_is_air')is True:side=None
        if side is not None:counts[side]+=1
        penalty=side is None or counts[side]>counts['no'if side=='yes'else'yes']
        percent=self.rules['minority']['unselected_damage_percent'if side is None else'majority_damage_percent']if penalty else 0
        after=self.stacks+int(penalty)
        if after==self.rules['minority']['explosion_stack']:percent=self.rules['minority']['explosion_damage_percent'];after=0
        return dict(question=self.question['number'],side=side,counts=counts,penalty=penalty,percent=percent,before=self.stacks,after=after,position=list(p))

    def _vote_receipt(self,p):
        record=self._votes(p)
        return f'guibuyin-vote:{self.token}:{record["question"]}:{record["side"]or"outside"}:{record["counts"]["yes"]}:{record["counts"]["no"]}:{record["before"]}:{record["after"]}:{record["percent"]}'

    def _record_vote(self,draft,p):
        ctx=draft.travel['instance'];receipt=self._vote_receipt(p)
        if receipt in ctx['casts']:raise ValueError('少数决重复判题')
        ctx['casts']=(ctx['casts']+[receipt])[-256:]

    def contacts(self,kind,p,job_id):
        j=self.jobs.get(job_id)
        if j is None or j['kind']!=kind or self.r.clock()<j['due']:return ()
        if kind=='vote':inside=self._vote_ground_ready(p)and self._votes(p)['penalty']
        elif kind=='pull':inside=not self._superarmor()and p[3]==j['origin'][3]and abs(p[2]-j['origin'][2])<=self.rules['p1_pull_spikes']['height']and math.dist(p[:2],j['origin'][:2])<=self.rules['p1_pull_spikes']['radius']
        else:
            origin=j['origin'];dx,dy=p[0]-origin[0],p[1]-origin[1]
            if p[3]!=origin[3]or abs(p[2]-origin[2])>self.rules['geometry']['melee_height']:return ()
            if kind=='rock':inside=math.hypot(dx,dy)<=j['radius']
            else:
                e=getattr(self.r.c.active[0],'entry_skills',None)
                if e is not None and e.controlled(self.boss['actor']):return ()
                along=dx*math.cos(j['direction'])+dy*math.sin(j['direction']);across=-dx*math.sin(j['direction'])+dy*math.cos(j['direction'])
                if kind in('stab','chain'):inside=0<=along<=j['length']and abs(across)<=j['width']/2
                elif kind=='spikes':inside=math.hypot(dx,dy)<=j['radius']and across*j['side']>=0
                else:inside=math.hypot(dx,dy)<=j['radius']and(math.hypot(dx,dy)==0 or along/math.hypot(dx,dy)>=math.cos(math.radians(j['angle']/2)))
        return(self.boss['actor'],)if inside else()

    def _hit(self,j,p):
        kind=j['kind'];skill=j['skill_id'];ordinary=kind in ORDINARY_CASTS
        damage=self.rules['rocks']['damage_per_hit']if kind=='rock'else math.ceil(self.r.store.state.powers[0][1]*(self._votes(p)['percent']if kind=='vote'else j.get('percent',0))/100)
        packets=self.r._attack(p,environment=GuibuyinHit(self,self.serial,self.contacts(kind,p,j['id']),tuple(p),damage,skill_id=skill,source_actor=self.boss['actor'],ordinary_skill=skill if ordinary else 0,kind=kind,job_id=j['id'],vote_receipt=self._vote_receipt(p)if kind=='vote'else''))
        out=self.post_packets;self.post_packets=[];return packets+out

    def _resolved(self,job_id,*,hit=False,interrupted=False):
        j=self.jobs.pop(job_id);kind=j['kind'];now=self.r.clock();self.history.append(dict(kind=kind,at=now,hit=hit,index=j.get('index')))
        self.post_packets+=self.visuals.end(job_id,0x200 if interrupted else 0x400)
        if kind=='stab'and hit and not self.phase_target and self.r.store.state.powers[0][0]>0:
            c=self.rules['p1_stab_chain'];self._job('chain',c['followup_first_delay_after_stab_commit'],skill_id=c['followup_carrier'],origin=self.boss['physical'],direction=j['direction'],length=c['followup_length'],width=c['followup_width'],index=0)
            self.post_packets+=self.r._notice('闪乱斩：从现在起完整2秒后首段，随后两段间隔0.65秒；首段束缚后用解控，侧移离开400厘米宽的锁定矩形。')
        elif kind=='chain'and not interrupted and j['index']+1<self.rules['p1_stab_chain']['followup_hit_count']and not self.phase_target:
            c=self.rules['p1_stab_chain'];self._job('chain',c['followup_hit_interval'],skill_id=j['skill_id'],origin=j['origin'],direction=j['direction'],length=j['length'],width=j['width'],index=j['index']+1)
        elif kind=='spikes'and not j['second']:
            self.continuation=dict(kind='spikes',due=now+self.rules['p1_alternating_spikes']['paired_gap'],direction=j['direction'],side=-j['side'],origin=j['origin'])
        elif kind=='rock':
            self._install_retired([j['marker']])
            if j['index']<2:self.continuation=dict(kind='rock',due=now,index=j['index']+1)
            else:self.rock_wave=None;self.next_special=now+2
        elif kind=='vote':
            prefix=f'guibuyin-vote:{self.token}:{self.question["number"]}:';receipt=next(v for v in reversed(self.r.context['casts'])if v.startswith(prefix));side,yes,no,before,after,percent=receipt[len(prefix):].split(':')
            record=dict(question=self.question['number'],side=None if side=='outside'else side,counts=dict(yes=int(yes),no=int(no)),before=int(before),after=int(after),percent=int(percent),penalty=int(percent)>0,receipt=receipt)
            self.stacks=record['after'];self.vote_results.append(record);self.question=None;self.vote_ground=None;self.next_special=now+2
            self.post_packets+=self.r._notice('少数决判定：'+('安全平票'if not record['penalty']else f'处罚{record["percent"]}%最大气血入射')+f'；当前层数{self.stacks}/4。')
        if kind in('stab','chain','pull','spikes')and not any(job['kind']!='basic'for job in self.jobs.values())and self.continuation is None:self.next_special=now+2

    def control_proposal(self,environment,plan,incoming,position):
        from native_dungeon_control import HitControl,AwaitGround
        r=self.r;c=r.document_control;j=self.jobs[environment.job_id];kind=environment.kind
        if kind not in('stab','chain')or kind=='chain'and j['index']!=0 or not any(h['hit']for h in plan['hits'])or plan['killed']:return None
        e=getattr(r.c.active[0],'entry_skills',None);scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)
        state=e.state if e is not None else None
        from native_career_incoming import Controller
        for stage in incoming.stages:
            modifiers=getattr(stage.transition,'modifiers',{})
            if modifiers.get('immune_control')or modifiers.get('immune_all'):return None
            if type(stage.controller)is Controller:
                state=stage.transition.effects.state
                if any(a['kind']in('cancel_incoming_control','prevent_control')for a in stage.transition.batch.actions):return None
        if e is not None:
            from native_career_sequence_immunity import active
            if any(l['target']==r.mall.actor and tuple(l['scope'])==scope and active(e,l,r.clock())and(l.get('sequence_owner')or r.clock()<l['until'])and l.get('modifiers',{}).get('immune_control')for l in(state or{}).get('status',{}).get('career_effect_leases',{}).values()):return None
        key=(r.instance,id(self.boss),environment.skill_id,r.flow);conf=self.rules['p1_stab_chain']
        if kind=='chain':return HitControl(c,key,0,conf['followup_first_hit_stagger'],label='闪乱斩首段束缚')
        pending=c.ground;sample=r._sample();begin,wire=sample
        if pending is None or pending['key']!=key:
            angle=j['direction'];distance=conf['knockback_distance'];points=[dict(key=f'鬼捕阴击退:{self.token}:{r.flow}:{i}',x=round(begin[0]+math.cos(angle)*distance*i/3),y=round(begin[1]+math.sin(angle)*distance*i/3),layer=begin[3])for i in range(4)]
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,wire[2])
            if not ticket:return HitControl(c,key,0,conf['knockback_stagger'],label='刺髓短僵直')
            c.ground=dict(key=key,ticket=ticket,begin=begin,wire=wire,points=points,angle=angle,deadline=r.clock()+2,answer=None);raise AwaitGround()
        if pending['answer']is None:pending['answer']=r.terrain.take(pending['ticket'])
        answer=pending['answer']
        if answer is None and r.clock()<pending['deadline']:raise AwaitGround()
        path=[];valid=answer is not None and r.clock()<=pending['deadline']and answer.get('scene')==r.scene and begin[3]==pending['begin'][3]and math.dist(begin[:3],pending['begin'][:3])<=60
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')};height=begin[2]
        for point in pending['points']:
            v=rows.get(point['key'])
            if v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z'))or abs(v['physical_z']-height)>80:valid=False;break
            height=v['physical_z'];path.append((point['x'],point['y'],round(v['wire_z']),point['layer']))
        if valid:path[0]=tuple(round(v)for v in wire)
        return HitControl(c,key,0,conf['knockback_stagger'],tuple(path)if valid else(),pending['angle'],'刺髓短僵直')

    def accepted(self,key,cast):
        r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if not self.active()or e is None or key[0]not in(1101391,1103200)or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=e.generation:return []
        fact='native45_committed_at'if key[0]==1101391 else'motion_committed_at'
        for raw,p in e.issued.items():
            if p['root']==key[0]and p['flow']==key[1]and p['kind']=='default'and p.get('done')and e.authorize(raw)is p and fact in p:
                receipt=f'entry:{cast["entry_prefix"]}:{p["ordinal"]}:{p["skill"]}'
                if receipt not in r.context['casts']:raise ValueError('落石轻功缺真实提交凭据')
                self.motion_receipts=(self.motion_receipts+[dict(skill=key[0],at=p[fact],receipt=receipt,scope=[r.mall.actor,r.context['map_id'],r.scene,r.instance],generation=e.generation)])[-32:];self.seen[key]=id(cast);break
        return []

    def _open_p1(self,kind,p,*,second=None):
        r=self.r;origin=self.boss['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0]);now=r.clock()
        if second is not None:origin=second['origin'];direction=second['direction']
        self._event(kind+'-open');now=r.clock();self.boss.update(owned_facing_radians=direction,owned_facing_verified=True)
        if kind=='stab':
            c=self.rules['p1_stab_chain'];j=self._job(kind,c['stab_windup'],skill_id=c['stab_carrier'],origin=origin,direction=direction,length=c['stab_length'],width=c['stab_width']);self.p1_due[kind]=now+c['stab_interval'];text='刺髓：2秒锁定矩形预警，命中后击退，再接完整2秒闪乱斩预警。'
        elif kind=='pull':
            c=self.rules['p1_pull_spikes'];j=self._job(kind,c['windup'],skill_id=c['carrier'],origin=origin,percent=c['damage_percent']);self.p1_due[kind]=now+c['interval'];text='拔刺：2秒后全场，当前真实霸体可挡本次拔刺，普通免控不能免伤。'
        else:
            c=self.rules['p1_alternating_spikes'];side=second['side']if second is not None else(1 if self.left_first else-1);j=self._job(kind,c['windup'],skill_id=c['carrier'],origin=origin,direction=direction,radius=c['radius'],side=side,percent=c['damage_percent'],second=second is not None)
            if second is None:self.p1_due[kind]=now+c['interval'];self.left_first=not self.left_first
            else:self.continuation=None
            text=('左'if side>0 else'右')+'半场地刺：1.5秒后出刺；中轴方向固定，走到另一半场。'
        return [self.visuals.begin(r,j['id'],j['skill_id'],self.boss['actor'],routine=0x100,direction=direction),*r._notice(text)]

    def _ordinary_blocked(self,skill,now):
        node=self.r._npc_data()['nodes'][str(skill)]
        return npc_shangshan_skill_out(self.boss,node,now)[0]=='All'

    def _cancel_stab_ground(self):
        control = self.r.document_control
        pending = control.ground
        if pending is not None and pending['key'][1] == id(self.boss):
            self.r.terrain.cancel_height(pending['ticket'])
            control.ground = None

    def poll_without_position(self):
        packets = self.post_packets
        self.post_packets = []
        if packets or self.phase_target <= self.phase:
            return packets
        self._event('phase:'+str(self.phase_target))
        old = self.phase
        self.phase = self.phase_target
        if old == 0:
            for jid, job in tuple(self.jobs.items()):
                if job['kind'] in ('basic', 'stab', 'chain', 'pull', 'spikes'):
                    packets.extend(self.visuals.end(jid, 0x200))
                    self.jobs.pop(jid)
            self.continuation = None
            self._cancel_stab_ground()
            now = self.r.clock()
            self.next_rock = now + self.rules['rocks']['first_after_p2']
            self.next_special = now
            packets.extend(self.r._notice('进入落石阶段：旧刺髓、闪乱斩和地刺预警取消；5秒后开始首轮落石。'))
        return packets

    def poll(self):
        if not self.active():return self.cleanup()
        r=self.r;sample=r._sample()
        packets=self.poll_without_position()
        if packets or sample is None:return packets
        p=sample[0];now=r.clock()
        if self.minority_unlocked and self.next_question==math.inf:self.next_question=now
        if self.pending is not None:
            packets+=self._ground_poll()
            if packets:return packets
        if not self.ground:
            x,y=self.rules['geometry']['center_by_map'][self.mid];self._request('layout',dict(center=[(x,y,*self.boss['physical'][2:])]))
            return packets
        for jid,j in tuple(self.jobs.items()):
            if j['kind'] in ORDINARY_CASTS and self._ordinary_blocked(j['skill_id'],now):
                self._event('cancel:'+str(jid));self._resolved(jid,interrupted=True)
                packets+=self.post_packets;self.post_packets=[]
                return packets
            if r.clock()<j['due']:continue
            if j['kind']=='vote'and not self._vote_ground_poll(p):return packets
            if self.contacts(j['kind'],p,jid):return packets+self._hit(j,p)
            draft=copy.deepcopy(r.store.state)
            if j['kind']=='vote':self._record_vote(draft,p)
            if j['kind']=='rock':packets+=self._retire(draft,[j['marker']])
            self._event('miss:'+str(jid),draft);self._resolved(jid)
            packets+=self.post_packets;self.post_packets=[]
            if packets:return packets
        if self.continuation is not None and now>=self.continuation['due']:
            c=self.continuation
            if c['kind']=='spikes':packets+=self._open_p1('spikes',p,second=c)
            elif self.pending is None:self._request('rock',dict(rock=[p]),index=c['index'])
        if packets:return packets
        busy=any(j['kind']!='basic'for j in self.jobs.values())or self.continuation is not None or self.pending is not None
        if not busy and now>=self.next_special:
            if not self.phase:
                stab_blocked=self._ordinary_blocked(self.rules['p1_stab_chain']['stab_carrier'],now)
                kind=min((k for k in self.p1_due if k!='stab' or not stab_blocked),key=self.p1_due.get)
                if now>=self.p1_due[kind]:packets+=self._open_p1(kind,p)
            elif self.minority_unlocked and now>=self.next_question and(self.next_question<=self.next_rock or now<self.next_rock):
                majority='yes'if self.question_count%2==0 else'no';paths={};x,y=self.rules['geometry']['center_by_map'][self.mid];z,layer=self.boss['physical'][2:]
                for side,dx,dy in(('yes',786,823),('no',-795,-771)):paths[side]=[(x+dx,y+dy,z,layer)]
                for i in range(3):side=majority if i<2 else('no'if majority=='yes'else'yes');a=paths[side][0];paths['voter'+str(i)]=[(a[0]+(i-1)*100,a[1]+100,a[2],a[3])]
                self._request('question',paths,majority=majority)
            elif now>=self.next_rock:self._request('rock',dict(rock=[p]),index=0)
        if packets:return packets
        entry=getattr(r.c.active[0],'entry_skills',None)
        if (now>=self.next_basic and not(entry and entry.controlled(self.boss['actor']))
                and not self._ordinary_blocked(self.rules['basic']['skill_id'],now)):
            c=self.rules['basic'];origin=self.boss['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0]);self._event('basic-open');j=self._job('basic',c['windup'],skill_id=c['skill_id'],origin=origin,direction=direction,radius=c['range'],angle=c['angle']);self.next_basic=r.clock()+c['interval'];packets.append(self.visuals.begin(r,j['id'],c['skill_id'],self.boss['actor'],routine=0x100,direction=direction))
        return packets

    def state(self):
        from native_dungeon_yuye_view import guibuyin as geometry
        if not self.active():return None
        text=f'P{self.phase+1}；少数决层数{self.stacks}/4。'
        if self.question:text+=f' 第{self.question["number"]}题还有{max(0,self.question["due"]-self.r.clock()):.1f}秒，走到实际投票少的一侧。'
        if self.rock_wave:text+=f' 当前落石第{self.rock_wave["index"]+1}/3击，第三圈扩大。'
        return dict(token=self.token,round=self.round,title='鬼捕阴 · 地刺与少数决',text=text,operations=[],geometry=geometry(self))

    def interact(self,operation,token,round_id,command_id):raise ValueError('鬼捕阴通过实际站位、跳跃和职业技能处理机关')

    def cleanup(self, *, send_leave=True):
        if self.closed:return []
        self.closed=True;self.pending=None;self.jobs={};self.continuation=None;self.vote_ground=None
        self._cancel_stab_ground()
        c=self.r.document_control
        if c.actor==self.boss['actor']and c.label in('刺髓短僵直','闪乱斩首段束缚'):c.stagger_until=0;c.ground=None
        packets=self.post_packets+self.visuals.clear();self.post_packets=[]
        if send_leave:packets.extend(build_npc_leave(actor) for actor,node in self.nodes.items() if node['visible'])
        for actor,node in self.nodes.items():
            node['visible']=False;node['step']=None
            if self.r.dungeon_units.get(actor) is node:self.r.dungeon_units.pop(actor)
        self.question=None;self.rock_wave=None
        return packets
