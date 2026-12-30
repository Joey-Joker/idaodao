"""双姝离线控制器；机关和伤害由同一Combat事务提交。"""
from dataclasses import dataclass,field,replace
from functools import lru_cache
from itertools import combinations
from pathlib import Path
import copy
import hashlib
import json
import math
import time
import uuid

from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_powers,build_unit_dead
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals

GROUPS={'six':'six_masks','grid':'nine_grid','seals':'red_white_flowers'}


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/sisters.json').read_bytes())
    if data['schema']!='offline-document-sisters-v1':raise ValueError('双姝机制数据版本不符')
    return data


@dataclass(frozen=True)
class SistersHit(HazardHit):
    job_id:int=0
    source_epoch:int=field(init=False)
    source_round:int=field(init=False)

    def __post_init__(self):
        object.__setattr__(self,'source_epoch',self.controller.epoch)
        object.__setattr__(self,'source_round',self.controller.round)

    @property
    def receipt(self):
        return f'sisters:{self.controller.token}:{self.source_epoch}:{self.source_round}:hit:{self.serial}:{self.job_id}'

    def validate(self):
        m=self.controller;job=m.jobs.get(self.job_id)
        if(not m.active()or self.serial!=m.hazard_serial or(self.source_epoch,self.source_round)!=(m.epoch,m.round)
            or job is None or(job['epoch'],job['round'])!=(self.source_epoch,self.source_round)):
            raise ValueError('双姝来袭任务或代际已变化')
        source=self.source
        if source is None or source is not m.attack_source()or source['hp'][0]<=0:
            raise ValueError('双姝来袭不是当前开放的原本体或薛杏')
        if(job['source'],job['skill'])!=(self.source_actor,self.skill_id)or self.ordinary_skill!=self.skill_id:
            raise ValueError('双姝来袭原技能身份变化')
        if not self.actors or self.actors!=m.contacts(self.job_id,self.position):raise ValueError('双姝来袭实际接触变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate()
        from native_dungeon_damage import quote_npc_attack,POLICY
        m=self.controller;job=m.jobs[self.job_id];data=m.r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)])
        node['selection'].update(distanceMin=0,distanceMax=m.rules['range_cm'],range=m.rules['range_cm'])
        source=replace(m.r._npc(self.source),position=job['origin'],visible=True,enemy=True)
        plan=quote_npc_attack(self.skill_id,source,defender,policy=POLICY,rng=m.r.rng,
            catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,
            incoming=incoming,incoming_modifiers=incoming_modifiers)
        plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors,
            notes=['双姝自身原NPC属性与116443/116464原直接伤害；2.5秒频率、0.5秒预备、单人暂停为LOCAL。'])
        return plan

    def prepare_shared(self,draft):return []

    def committed(self,plan):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('双姝来袭缺少成功Store凭据')
        if self.receipt in m.hit_receipts:return
        m.hit_receipts.add(self.receipt);m.hazard_serial+=1;m.jobs.pop(self.job_id,None)
        m.history.append(dict(kind='basic-hit',at=m.r.clock(),source=self.source_actor,skill=self.skill_id,damage=plan['damage']))


class Sisters:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id'])
        data=resources();self.proposal=data['proposal'];self.source=data;self.spec=data['encounters'][self.mid]
        if(self.boss['row']['boss_id'],self.boss['row']['template_id'])!=(3,self.spec['owner_template']):
            raise ValueError('双姝控制器必须由当前图第三首领薛桃承载')
        self.mode='普通'if self.mid in('11611','11613')else'挑战';self.rules=self.proposal['combat_adapter']
        self.token=uuid.uuid4().hex;self.bound_scope=self.scope();self.serial=0;self.finished_serial=-1
        self.state=dict(epoch=0,round=0,ready=False,mode='body',step=0,successes=0,failures=0,completed=[],
            opened=[],red=[],patterns={},deadline=None,reveal_until=None,restart_at=None,closed=False,reason=None)
        self.nodes={};self.ground={};self.terminal_retired={};self.target_transition=None
        self.pending=None;self.query_serial=0;self.retry_at=0.;self.jobs={};self.job_serial=0
        self.hazard_serial=0;self.hit_receipts=set();self.next_basic=0.;self.history=[];self.cast_visuals=CastVisuals()

    @property
    def epoch(self):return self.state['epoch']
    @property
    def round(self):return self.state['round']
    @property
    def closed(self):return self.state['closed']
    @property
    def phase(self):return self.state['step']

    def scope(self):
        return self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.c.npcs.scene,self.r.instance

    def _bound(self):
        if self.scope()!=self.bound_scope or self.r.boss is not self.boss or self.r.document_mechanics is not self:
            raise ValueError('双姝场景或控制器代际已变化')

    def active(self):
        return(not self.closed and self.r.document_mechanics is self and self.r.boss is self.boss
            and self.scope()==self.bound_scope and self.r.active()and self.r.store.state.powers[0][0]>0
            and self.r.context['hp'][str(self.boss['actor'])][0]>0)

    def _active(self):
        self._bound()
        if not self.active():raise ValueError('双姝当前战斗已关闭')

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []
    def action_committed(self):return []


    def _receipt(self,command):
        return 'sisters:'+self.token+':'+hashlib.sha256(command.encode()).hexdigest()


    def _points(self):
        geo=self.proposal['geometry'][self.mid];points=[]
        for kind,pos in zip(('body','companion'),self.spec['original_positions']):
            points.append(dict(name=kind,x=pos['x'],y=pos['y'],layer=pos['layer']))
        for kind,group in GROUPS.items():
            for point in geo['groups'][group]:
                x,y=point['x'],point['y']
                if kind=='seals'and self.mid in('11613','11614'):
                    x=geo['center']['x']+(-600 if point['slot']==1 else 600)
                    y=geo['center']['y']
                points.append(dict(name=f'{kind}:{point["slot"]}',x=x,y=y,layer=0))
        for p in points:p['key']=f'{self.token}:{self.state["epoch"]}:{self.query_serial}:{p["name"]}'
        return points


    def _layout(self):
        self._active()
        if self.state['ready']:return []
        now=self.r.clock()
        if self.pending is None:
            if now<self.retry_at:return []
            points=self._points();self.query_serial+=1
            ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,int(self.mid),
                [{k:p[k]for k in('key','x','y','layer')}for p in points],self.boss['wire'][2])
            if ticket:self.pending=dict(ticket=ticket,points=points,deadline=now+2,answer=None,ready=None,scope=self.scope())
            else:self.retry_at=now+1
            return []
        q=self.pending
        if q['ready']is None:
            if q['answer']is None:q['answer']=self.r.terrain.take(q['ticket'])
            answer=q['answer']
            if answer is None and now<q['deadline']:return []
            rows=[]if answer is None else answer.get('points',[])
            keyed={v['key']:v for v in rows}
            valid=(answer is not None and answer.get('scene')==self.r.scene and now<=q['deadline']
                and q['scope']==self.scope()and len(rows)==len(keyed)==len(q['points']))
            ready={}
            for p in q['points']:
                row=keyed.get(p['key'])
                if(row is None or not row.get('ok')or any(row.get(k)!=p[k]for k in('x','y','layer'))
                    or not all(type(row.get(k))in(int,float)and math.isfinite(row[k])for k in('wire_z','physical_z'))):
                    valid=False;break
                ready[p['name']]=((p['x'],p['y'],row['physical_z'],p['layer']),
                    (p['x'],p['y'],round(row['wire_z']),p['layer']))
            if not valid:self.pending=None;self.retry_at=now+1;return []
            q['ready']=ready
        return self._control('layout',ground=q['ready'])


    def _kind(self,state=None):
        return self.proposal['phase_plan']['steps'][(self.state if state is None else state)['step']]['id']


    def _node(self,tx,kind,slot,template):
        attrs=self.source['npcs'][str(template)]['attributes'];hp=int(attrs['nMAX_HP']);dp=int(attrs['nMAX_DINGLI'])
        name='companion'if kind=='companion'else f'{kind}:{slot}'
        physical,wire=tx.ground[name]
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{tx.state["epoch"]}:{tx.state["round"]}:{kind}:{slot}'.encode()).digest()[:6],'big')
        name=attrs['szName']if kind=='companion'else(('白色阵眼'if slot==1 else'红色阵眼')if kind=='seals'else({'six':'面具','grid':'格子'}[kind]+str(slot)))
        row=dict(boss_id=4,template_id=template,name=name,level=int(attrs['nLevel']),max_hp=hp,
            skills=[],position=dict(zip(('x','y','z','layer'),wire)),original_definition=dict(attributes=copy.deepcopy(attrs)))
        return dict(actor=actor,row=row,kind=kind,slot=slot,round=tx.state['round'],epoch=tx.state['epoch'],
            hp=(hp,hp),dingli=(dp,dp),physical=physical,wire=wire,visible=True,enemy=False,
            spawn_physical=physical,spawn_wire=wire,step=None,aggro=False,phase=0,next_attack=0.,
            skill_ready={},skill_index=0,last_move=0,owned_facing_radians=0.,owned_facing_verified=True,
            owned_facing_origin='双姝候选本图逐点地面结果')


    def _clear_nodes(self,tx):
        context=tx.draft.travel['instance']
        for actor in tx.nodes:context['hp'].pop(str(actor),None)
        context['dead']=[a for a in context['dead']if a not in tx.nodes]
        tx.nodes={}


    def _start_round(self,tx):
        self._clear_nodes(tx);state=tx.state;kind=self._kind(state);rule=self.proposal['rounds'][kind]
        state.update(round=state['round']+1,mode='reveal',opened=[],deadline=None,reveal_until=None,restart_at=None,reason=None)
        if kind in('six','grid'):
            count=len(rule['template_ids']);previous=state['patterns'].get(kind)
            if self.mode=='普通'and previous is not None:red=previous
            else:
                choices=[list(c)for c in combinations(range(1,count+1),rule['red_count'])if list(c)!=previous]
                red=tx.rng.choice(choices)
            state['patterns'][kind]=list(red);state['red']=list(red)
        else:state['red']=[2]
        for slot,template in enumerate(rule['template_ids'],1):
            node=self._node(tx,kind,slot,template);tx.nodes[node['actor']]=node
        # 薛杏从本阶段开始同场存在，机关未解时不可选中受击。
        template=self.proposal['encounter']['companion_stage_templates'][self.mode][state['step']]
        companion=self._node(tx,'companion',1,template);tx.nodes[companion['actor']]=companion
        for actor,node in tx.nodes.items():tx.draft.travel['instance']['hp'][str(actor)]=list(node['hp'])
        tx.timers='reveal'


    def _fail(self,tx,reason):
        state=tx.state;state['failures']+=1;state['reason']=reason
        self._clear_nodes(tx)
        state.update(opened=[],red=[],deadline=None,reveal_until=None,restart_at=None)
        if state['failures']>=self.proposal['failure']['maximum_failures']:
            state.update(mode='closed',closed=True)
            tx.draft.powers[0]=(0,tx.draft.powers[0][1])
        else:
            hp=tx.draft.travel['instance']['hp'][str(self.boss['actor'])]
            hp[0]=min(hp[1],hp[0]+math.ceil(hp[1]*self.proposal['failure']['heal_percent_of_owner_max_hp']/100))
            state['mode']='restart';tx.timers='restart'


    def _success(self,tx):
        tx.state['successes']+=1;kind=self._kind(tx.state)
        if tx.state['successes']<self.proposal['rounds'][kind]['required_success_rounds']:
            self._start_round(tx)
        else:
            context=tx.draft.travel['instance']
            board=[a for a,n in tx.nodes.items()if n['kind']!='companion']
            for a in board:tx.nodes.pop(a);context['hp'].pop(str(a))
            tx.state.update(mode='companion',opened=[],red=[],deadline=None,reveal_until=None)
            next(iter(tx.nodes.values()))['enemy']=True


    def _geometry(self,actor):
        node=self.nodes[actor];sample=self.r._sample()
        if sample is None:raise ValueError('双姝F交互缺少当前角色位置采样')
        point=sample[0];target=node['physical'];rule=self.proposal['rounds']['interaction_geometry']
        if(point[3]!=target[3]or abs(point[2]-target[2])>rule['height_cm']
            or math.dist(point[:2],target[:2])>rule['range_cm']):
            raise ValueError('双姝F交互距离、高度或层不符')

    def project(self,npc,*,combat=None):
        if npc.kind!='npc':return npc
        actor=npc.actor_id
        if actor!=self.boss['actor']and actor not in self.nodes and actor not in self.terminal_retired:return npc
        state=self.state if combat is None else combat.state
        retired=actor in self.terminal_retired or combat is not None and actor in combat.retired
        active=state['ready']and not state['closed']and not retired
        notes=tuple(n for n in npc.adapter_notes if n!='sisters-mechanic-protected')
        if actor==self.boss['actor']:
            opened=active and state['mode']in('body','finish')
            floor=math.ceil(npc.max_hp*self.proposal['phase_plan']['thresholds_percent'][state['step']]/100)if state['mode']=='body'else 0
            return replace(npc,position=self.boss['physical'],visible=True,enemy=opened,hp_floor=floor if opened else npc.hp,
                adapter_notes=(*notes,'sisters-mechanic-protected'))
        node=self.nodes.get(actor)
        opened=active and node is not None and node['kind']=='companion'and state['mode']=='companion'
        return replace(npc,enemy=opened,visible=node is not None,hp_floor=0 if opened else npc.hp,
            adapter_notes=(*notes,'sisters-mechanic-protected'))

    def spawn_packets(self,node):
        attrs=node['row']['original_definition']['attributes'];wire=node['wire']
        return [build_npc_spawn(NpcSpawn(node['actor'],node['row']['template_id'],*wire[:3],layer=wire[3],
            name=node['row']['name'],level=int(attrs['nLevel']),hp=node['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
            build_unit_powers(node['actor'],hp=node['hp'],dingli=node['dingli'])]

    def after_transition(self,t,now):
        payload=t.payload;before=t.before['state'];packets=[]
        if payload['timers']=='reveal':self.state['reveal_until']=now+self.proposal['rounds']['reveal_seconds']
        elif payload['timers']=='select':self.state['deadline']=now+self.proposal['rounds']['selection_timeout_seconds']
        elif payload['timers']=='restart':self.state['restart_at']=now+self.proposal['rounds']['restart_delay_seconds']
        if payload['ground']is not None:
            self.pending=None
            if self.ground:
                self.boss['physical'],self.boss['wire']=self.ground['body']
                self.boss['spawn_physical'],self.boss['spawn_wire']=self.ground['body']
        if(before['mode']!=self.state['mode']or before['round']!=self.round or self.closed or'reset'in payload['controls']):
            for jid in self.jobs:
                receipt=f'sisters:{self.token}:{before["epoch"]}:{before["round"]}:hit:{self.hazard_serial}:{jid}'
                packets.extend(self.cast_visuals.end(jid,0x400 if receipt in self.r.context['casts'] else 0x200))
            self.jobs.clear();self.hazard_serial+=1;self.next_basic=now+self.rules['cadence_seconds']
        if self.closed or'reset'in payload['controls']:self.pending=None
        if payload['timers']=='reveal':
            kind=self._kind();label={'six':'六面具','grid':'九宫格','seals':'红白阵眼'}[kind]
            text=f'{label}第{self.state["successes"]+1}轮：显形4秒，请记住位置；翻转后移动到机关旁选择。'
            if kind=='seals':text=f'红白阵眼第{self.state["successes"]+1}轮：请选择'+('白色'if self.state['successes']==0 else'红色')+'阵眼。'
            packets.extend(self.r._notice(text))
        elif payload['timers']=='select':packets.extend(self.r._notice('机关已翻转，60秒内完成本轮；九宫格选四格后须确认。'))
        elif payload['timers']=='restart':packets.extend(self.r._notice(f'本轮失败，薛桃回复10%最大气血；累计{self.state["failures"]}/3次，2秒后重开本轮。'))
        if before['mode']!='companion'and self.state['mode']=='companion':packets.extend(self.r._notice('已破除双姝迷阵；击破同场薛杏后继续攻击薛桃。'))
        self.history.append(dict(kind='combat-store',at=now,mode=self.state['mode'],round=self.round,
            failures=self.state['failures'],batches=[v['receipt']for v in payload['impacts']],controls=list(payload['controls'])))
        return packets

    def validate_store(self,proposed):
        if self.closed:return
        self._bound();context=proposed.travel['instance']
        marker=f'sisters:{self.token}:{self.epoch}:store:{self.serial}'
        changed=any(context['hp'].get(str(a))!=self.r.context['hp'].get(str(a))for a in(self.boss['actor'],*self.nodes))
        if marker not in context['casts']:
            if changed:raise ValueError('双姝HP变化缺少封存事务')
            return
        modes=[s[len(marker)+1:]for s in context['casts']if s.startswith(marker+':')]
        allowed=('attack','attack-noop','layout','flip','timeout','restart-round','command','player-death','exit','revive','restart','reset')
        if len(modes)!=1 or modes[0]not in allowed:raise ValueError('双姝封存Store模式不符')
        if modes[0]=='attack-noop'and changed:raise ValueError('双姝无变化攻击不能改变HP')
        if modes[0]in('attack','command')and self.state['mode']=='select'and self.r.clock()>=self.state['deadline']:
            raise ValueError('双姝选择窗口已截止，旧报价不能提交')

    def _control(self,kind,*,ground=None,command=None):
        from native_dungeon_sisters_combat import Combat,validate,installed,finish_targets
        draft=copy.deepcopy(self.r.store.state);rng=copy.deepcopy(self.r.rng);combat=Combat(self,draft)
        if not combat.control(draft,kind,rng,ground=ground,command=command):return []
        transition=combat.seal(draft)
        sister=puppet=None;entry=getattr(self.r.c.active[0],'entry_skills',None)
        hard_dead=draft.powers[0][0]<=0 and self.r.store.state.powers[0][0]>0
        if hard_dead:
            from native_career_sister_incoming import prepare_owner_death
            sister=prepare_owner_death(self.r,entry,draft,state=entry.state if entry else None,
                event_id=f'sisters:{self.token}:{self.epoch}:store:{self.serial}')
            if sister is not None:draft=sister.after_store_state;sister.service.validate(sister)
            from native_changsheng_fusion_puppet import prepare_owner_death as prepare_puppet
            puppet=prepare_puppet(self.r,entry,draft,None)
            if puppet is not None:draft=puppet.after_store_state;puppet.service.validate(puppet,draft)
        validate(transition,draft);packets=[]
        def after_store():
            self.r._sisters_committed_store=(self.r.store.state,self.r.clock())
            if sister is not None:sister.service.install_after_store(sister,committed_store=self.r.store.state,action=None)
            if puppet is not None:puppet.service.install(puppet)
            self.r.rng.setstate(rng.getstate())
            packets.extend(installed(transition));packets.extend(finish_targets(transition))
        self.validate_store(draft)
        self.r._commit(draft,after_store=after_store)
        if hard_dead:
            self.r.effect.powers[0]=tuple(self.r.store.state.powers[0]);self.r.dead_at=self.r.clock()+5
            packets.extend(self.r._clear_casts())
            if sister is not None:packets.extend(sister.packets)
            if puppet is not None:packets.extend(puppet.packets)
            packets.extend((build_unit_powers(self.r.mall.actor,hp=self.r.store.state.powers[0]),
                build_unit_dead(self.r.mall.actor,timestamp=int(time.time()))))
            packets.extend(self.r._notice('双姝迷阵累计第三次失败；5秒后复起并重置本场。'))
            self.r.emit('dungeon_player_defeated',instance=self.r.instance,retry_seconds=5,reason='sisters_three_failures')
        return packets

    def snapshot(self):
        state=self.state;revealed=state['mode']=='reveal';kind=self._kind()if state['step']<3 else'finish'
        sample=self.r._sample();point=None if sample is None else sample[0]
        entities=[];operations=[];rule=self.proposal['rounds']['interaction_geometry']
        for actor,node in self.nodes.items():
            slot=node['slot'];board=node['kind']!='companion';opened=slot in state['opened']and board
            color=('red'if slot in state['red']else'white')if board and(revealed or opened or kind=='seals')else None
            target=node['physical'];near=point is not None and point[3]==target[3]and abs(point[2]-target[2])<=rule['height_cm']and math.dist(point[:2],target[:2])<=rule['range_cm']
            enabled=board and state['mode']=='select'and not opened and near and not self.closed
            entities.append(dict(actor=actor,slot=slot,kind=node['kind'],position=target,color=color,opened=opened,can_open=enabled))
            if board:
                label=node['row']['name']+(' · 红色'if color=='red'else' · 白色'if color=='white'else' · 背面')
                operations.append(dict(id=f'open:{actor}',label='F '+label,enabled=enabled))
        if kind=='grid'and state['mode']=='select':
            operations.append(dict(id=f'confirm:{self.epoch}',label='确认本轮四格',enabled=len(state['opened'])==4))
        remaining=max(0,math.ceil(state['deadline']-self.r.clock()))if state['deadline']is not None else None
        return dict(kind='sisters',token=self.token,round=self.round,generation=self.epoch,title='双姝 · 迷阵',
            text=f'累计失败{state["failures"]}/3次；当前轮成功{state["successes"]}次；'+('显形中，请记位。'if revealed else'移动到机关旁进行选择。'),
            phase=kind,mode=state['mode'],failures=state['failures'],successes=state['successes'],
            deadline=state['deadline'],reveal_until=state['reveal_until'],entities=entities,operations=operations,countdown=remaining,
            wanted_color=('white'if state['successes']==0 else'red')if kind=='seals'else None)

    def interact(self,operation,token,round_number,command_id):
        self._bound()
        if type(command_id)is not str or not 1<=len(command_id)<=160:raise ValueError('双姝命令标识无效')
        if self._receipt('command:'+command_id)in self.r.context['casts']:return []
        self._active()
        if token!=self.token or type(round_number)is not int or round_number!=self.round:raise ValueError('双姝命令轮次已过期')
        if self.state['mode']!='select':raise ValueError('双姝当前未翻转到可选择窗口')
        if type(operation)is not str:raise ValueError('双姝操作标识无效')
        if operation.startswith('open:')and operation[5:].isascii()and operation[5:].isdecimal():
            actor=int(operation[5:]);node=self.nodes.get(actor)
            if node is None or node['kind']!=self._kind():raise ValueError('双姝交互对象不是当前轮机关')
            command=dict(operation='open',actor=actor,command_id=command_id)
        elif operation==f'confirm:{self.epoch}'and self._kind()=='grid':
            command=dict(operation='confirm',actor=None,command_id=command_id)
        else:raise ValueError('双姝操作或代际已过期')
        if self.r.clock()>=self.state['deadline']:return self._control('timeout')
        if command['actor']is not None:self._geometry(command['actor'])
        return self._control('command',command=command)

    def _event(self,kind,after):
        self._active();draft=copy.deepcopy(self.r.store.state)
        receipt=f'sisters:{self.token}:{self.epoch}:event:{self.serial}:{kind}'
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        def installed():
            self.serial+=1;after(self.r.clock())
        self.r._commit(draft,after_store=installed)

    def attack_source(self):
        if self.state['mode']in('body','finish'):return self.boss
        if self.state['mode']=='companion':return next(n for n in self.nodes.values()if n['kind']=='companion')
        return None

    def _controlled(self,actor):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return entry is not None and entry.controlled(actor)

    def contacts(self,job_id,point):
        job=self.jobs.get(job_id)
        if job is None or(job['epoch'],job['round'])!=(self.epoch,self.round)or self.r.clock()<job['due']:return ()
        source=self.attack_source()
        if source is None or source['actor']!=job['source']or source['hp'][0]<=0 or self._controlled(source['actor'])or self.r.clock()<npc_shangshan_cast_until(source):return ()
        origin=job['origin']
        if point[3]!=origin[3]or abs(point[2]-origin[2])>180 or math.dist(point[:2],origin[:2])>self.rules['range_cm']:return ()
        return(source['actor'],)

    def _poll_attacks(self,point):
        now=self.r.clock()
        source=self.attack_source()
        for job in tuple(self.jobs.values()):
            if source is not None and source['actor']==job['source'] and now<npc_shangshan_cast_until(source):
                self._event('attack-cancel:'+str(job['id']),lambda at:self.jobs.pop(job['id']))
                return self.cast_visuals.end(job['id'],0x200)
            if now<job['due']:continue
            actors=self.contacts(job['id'],point)
            if actors:
                hit=SistersHit(self,self.hazard_serial,actors,tuple(point),0,skill_id=job['skill'],
                    source_actor=job['source'],ordinary_skill=job['skill'],job_id=job['id'])
                packets=self.r._attack(point,environment=hit)
                if job['id'] not in self.jobs:packets.extend(self.cast_visuals.end(job['id'],0x400))
                return packets
            self._event('miss:'+str(job['id']),lambda at:self.jobs.pop(job['id']))
            return self.cast_visuals.end(job['id'],0x400)
        if source is None or not self.boss['aggro']or self._controlled(source['actor'])or now<max(self.next_basic,npc_shangshan_cast_until(source)):return []
        origin=source['physical']
        if point[3]!=origin[3]or abs(point[2]-origin[2])>180 or math.dist(point[:2],origin[:2])>self.rules['range_cm']:return []
        skill=self.rules['owner_basic_skill'if source is self.boss else'companion_basic_skill']
        def installed(at):
            self.job_serial+=1
            self.jobs[self.job_serial]=dict(id=self.job_serial,source=source['actor'],skill=skill,origin=origin,
                epoch=self.epoch,round=self.round,due=at+self.rules['windup_seconds'])
            self.next_basic=at+self.rules['cadence_seconds']
            self.history.append(dict(kind='basic-cast',at=at,source=source['actor'],skill=skill))
        self._event('attack:'+str(source['actor']),installed)
        return[self.cast_visuals.begin(self.r,self.job_serial,skill,source['actor'],routine=0x100)]

    def poll(self):
        if self.closed or self.terminal_retired:return []
        if not self.active():return self.cleanup()
        if not self.state['ready']:return self._layout()
        now=self.r.clock();mode=self.state['mode']
        if mode=='reveal'and now>=self.state['reveal_until']:return self._control('flip')
        if mode=='select'and now>=self.state['deadline']:return self._control('timeout')
        if mode=='restart'and now>=self.state['restart_at']:return self._control('restart-round')
        sample=self.r._sample()
        return []if sample is None else self._poll_attacks(sample[0])

    def reset(self,reason):
        packets=self._control('reset');packets.extend(self.r._clear_casts())
        packets.append(build_npc_leave(self.boss['actor']));packets.extend(self.spawn_packets(self.boss))
        self.history.append(dict(kind='encounter-reset',at=self.r.clock(),reason=reason))
        return packets

    def _reset(self,reason):return self.reset(reason)

    def cleanup(self):
        if self.closed:return []
        if self.r.context is not None and self.scope()==self.bound_scope and self.r.boss is self.boss:
            return self._control('player-death'if self.r.store.state.powers[0][0]<=0 else'exit')
        packets=[]
        for actor,node in self.nodes.items():
            if self.r.dungeon_units.get(actor)is node:self.r.dungeon_units.pop(actor);packets.append(build_npc_leave(actor))
        self.nodes.clear();self.jobs.clear();self.pending=None;self.ground={};packets.extend(self.cast_visuals.clear())
        self.state.update(closed=True,mode='closed',deadline=None,reveal_until=None,restart_at=None,red=[],opened=[])
        return packets

