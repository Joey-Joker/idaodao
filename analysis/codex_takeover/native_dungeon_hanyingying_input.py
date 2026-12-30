"""韩莹莹原动态拾取与技能栏；沿用列明的本地单人30/35秒规则。"""
import copy
import hashlib
import math
import time

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add,build_buff_remove
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
from npc_protocol import build_npc_leave
from skill_protocol import decode_cast_request,build_cast_visual_probe
from skill_support import build_cast_failure
from native_skill_cooldowns import build_skill_cooldown

PICKUP={67073:'shield',67074:'bow',67075:'horse'}
BORN={'shield':28501,'bow':28502,'horse':28503}
FORM={'shield':28507,'bow':28508,'horse':28509}
SUPPORTED={'shield':{68006,68021,68020},'bow':{67076,67077,67078,68020},'horse':{67054}}
UNSUPPORTED={68007,68009,68010,68011,68012,67055}
SKILLS=set(PICKUP)|set().union(*SUPPORTED.values())|UNSUPPORTED

def current(runtime):
    from native_dungeon_hanyingying import Hanyingying
    return runtime.document_mechanics if runtime is not None and type(runtime.document_mechanics)is Hanyingying else None

def propose_buff_in(entry,state,target,row):
    owner=getattr(entry,'_dungeon_control_owner',None)
    m=current(owner)
    if m is None or target!=entry.actor or target!=m.r.mall.actor or not m.active()or not m._form('horse'):return
    for cells in m.spec['native_input']['form_gates']['horse']['buffin_destruct_conditions']:
        cooked=[]
        for cell in cells:
            if cell['operation_name']!='IsEventBuffAttrib':cooked.append(cell);continue
            kind,value=[a['value']for a in cell['arguments']]
            if kind=='ID':matches=row['id']==int(value)
            elif kind=='Category':matches=int(value)in row['effective_categories']
            else:raise ValueError('韩莹莹骑乘原BuffIn属性不符')
            cooked.append(dict(operation_name='None',arguments=[]))
            if not matches:cooked.append(dict(operation_name='Not',arguments=[]))
        if entry.condition(cooked,state,dict(target=target)):
            state['status']['hanyingying_horse_buffin']=(m.token,m.form_until)
            break

def handle_request(coordinator,mid,inner):
    if mid!=0x172 or len(inner)<39:return None
    m=current(coordinator.dungeon)
    sid=int.from_bytes(inner[32:36],'big')
    if m is not None and m._form('shield')and str(sid)in m.spec['native_input']['shield_roll']['transforms']:
        return m.native_input.request(inner)
    if sid not in SKILLS:
        if m is None:return None
        if int.from_bytes(inner[16:24],'big')!=m.r.mall.actor:return []
        if m.native_input.casting is not None or m.native_input.roll_query is not None or m.native_input.matches_skill_out(sid,'conditions'):
            return [build_cast_failure(sid,int.from_bytes(inner[36:38],'big'))]
        return None
    if m is None:return [build_cast_failure(int.from_bytes(inner[32:36],'big'),int.from_bytes(inner[36:38],'big'))]
    return m.native_input.request(inner)

class NativeInput:
    def __init__(self,mechanic):
        self.m,self.r=mechanic,mechanic.r
        self.granted=set();self.buffs=set();self.drops={};self.pending=None;self.cooldowns={}
        self.attack_ready=0
        self.casting=None;self.bow_ready={};self.unit_buffs=set()
        self.form_casts={}
        self.roll_query=None;self.roll_cast=None;self.roll_ready={}

    def matches_skill_out(self,sid,operation):
        m,r=self.m,self.r
        if not m.active() or m.form is None or not m._form(m.form):return False
        entry=r.c.active[0].entry_skills
        row=entry.row(sid)if sid in entry.rows else next((v for v in entry.profile['resources']['rows']if v['id']==sid),None)
        if row is None:return False
        categories=m.spec['native_input']['form_gate_categories']['rows'].get(str(sid))
        if categories is not None:row=dict(row,additional_categories=(*row.get('additional_categories',()),*categories['additional']))
        from native_common_skills import _event_predicate
        state=entry.fresh_state((r.mall.actor,r.context['map_id'],r.scene,r.instance))
        context=dict(powers=r.store.state.powers)
        return any(_event_predicate(entry,cells,row,state,context)
            for cells in m.spec['native_input']['form_gates'][m.form][operation])

    def accepted(self,key,cast):
        m=self.m
        if m._form('shield'):
            if self.form_casts.get(key)==id(cast):return []
            self.form_casts[key]=id(cast)
            return self.close_roll(0x200)
        if not m._form('horse') or self.form_casts.get(key)==id(cast):return []
        self.form_casts[key]=id(cast)
        if not self.matches_skill_out(key[0],'destruct_conditions'):return []
        packets=m._close_charge(0x200)
        m.form=None;m.form_until=0;m.shield_until=0
        return packets+self.sync()

    def cooldown(self,sid,remaining):
        binding=self.m.spec['native_input']['cooldowns'][str(sid)]
        return build_skill_cooldown(binding,remaining_ms=remaining,total_ms=binding['local_cd_ms']if remaining else 0)

    def validate_store(self,draft):
        if self.pending is not None and (draft is not self.pending['draft'] or self.r.store.state is not self.pending['before']):
            raise ValueError('韩莹莹原输入尚有封存事务')

    def commit(self,tag,draft,install,validate=None):
        m=self.m
        receipt=f'hanyingying:{m.token}:event:{m.round}:native:{tag}'
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        self.pending=dict(draft=draft,before=self.r.store.state,round=m.round,install=install,tag=tag,validate=validate)
        return self.retry()

    def retry(self):
        q=self.pending
        if q is None:return []
        if self.r.store.state is not q['before'] or self.m.round!=q['round']:
            raise ValueError('韩莹莹原输入封存现场已变化')
        if q['validate']is not None:q['validate']()
        self.r._commit(q['draft']);self.m.round+=1
        packets=q['install']();self.pending=None
        return [*packets,*self.sync()]

    def clear(self):
        actor=self.r.mall.actor;packets=self.close_bow(0x200)+self.close_roll(0x200)
        packets.extend(self.cancel_roll_query())
        packets.extend(self.cooldown(s,0)for s in sorted(self.roll_ready));self.roll_ready.clear()
        packets.extend(build_skill_change(s,forget=True,source_type=1)for s in sorted(self.granted))
        packets.extend(build_buff_remove(actor,b,b)for b in sorted(self.buffs))
        packets.extend(build_buff_remove(a,b,b)for a,(b,_)in self.drops.items())
        packets.extend(build_buff_remove(a,b,b)for a,b in sorted(self.unit_buffs))
        packets.extend(self.cooldown(s,0)for s in sorted(self.cooldowns))
        self.granted.clear();self.buffs.clear();self.drops.clear();self.pending=None
        self.cooldowns.clear()
        self.attack_ready=0
        self.bow_ready.clear()
        self.unit_buffs.clear()
        self.form_casts.clear()
        return packets

    def poll_water(self):
        m,r=self.m,self.r
        if not m.active()or not m._form('horse'):return []
        sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is None:return []
        water=sample.get('native_status',{}).get('water',{})
        if water.get('known')is not True or water.get('value')is not True:return []
        # 原1012的Persist为StatusWater；原生水面状态不会自行进入服务端Entry账本。
        def install():
            packets=m._close_charge(0x200)
            m.form=None;m.form_until=0;m.shield_until=0
            return packets
        return self.commit('water',copy.deepcopy(r.store.state),install)

    def sync(self):
        m,r=self.m,self.r
        if not m.active():return self.clear()
        if self.pending is not None:return []
        now=r.clock();packets=[];actor=r.mall.actor;sample=r._sample()
        if not m._form('shield'):
            packets.extend(self.cancel_roll_query())
            packets.extend(self.close_roll(0x200))
            packets.extend(self.cooldown(s,0)for s in sorted(self.roll_ready));self.roll_ready.clear()
        entry=r.c.active[0].entry_skills
        scope=(actor,r.context['map_id'],r.scene,r.instance)
        if (m._form('horse')and entry is not None and entry.scope==scope and entry.state is not None
                and entry.state['status'].get('hanyingying_horse_buffin')==(m.token,m.form_until)):
            packets.extend(m._close_charge(0x200))
            m.form=None;m.form_until=0;m.shield_until=0
        form=m.form if m.form is not None and m._form(m.form)else None
        desired={FORM[form]}if form is not None else set()
        if form is not None and FORM[form]not in self.buffs:
            self.form_casts={k:id(v)for k,v in r.casts.items()}
        if form=='shield'and now<m.shield_until:desired.add(28512)
        for b in sorted(self.buffs-desired):packets.append(build_buff_remove(actor,b,b))
        for b in sorted(desired-self.buffs):
            until=m.shield_until if b==28512 else m.form_until
            packets.append(build_buff_add(actor,b,actor,b,max(1,math.ceil((until-now)*1000)),
                statuses=((23,1),)if b==28509 else ()))
        self.buffs=desired
        wanted_buffs={(a,b) for a,n in m.units.items() if n['visible'] and n['hp'][0]>0
            for b in m.spec['native_input']['army_buffs'].get(str(n['row']['template_id']),[])}
        packets.extend(build_buff_remove(a,b,b)for a,b in sorted(self.unit_buffs-wanted_buffs))
        packets.extend(build_buff_add(a,b,a,b,0,run_forever=True)for a,b in sorted(wanted_buffs-self.unit_buffs))
        self.unit_buffs=wanted_buffs
        visible={a:d for a,d in m.drops.items()if d['visible']}
        for a in self.drops.keys()-visible.keys():
            b,_=self.drops[a];packets.append(build_buff_remove(a,b,b))
        self.drops={a:v for a,v in self.drops.items()if a in visible}
        for a,d in visible.items():
            if a not in self.drops:
                b=BORN[d['kind']];packets.append(build_buff_add(a,b,a,b,180000));self.drops[a]=(b,now+180)
        wanted=set(SUPPORTED[form])if form is not None else set()
        if form is None and sample is not None and not m._controlled(actor):
            for sid,kind in PICKUP.items():
                if now>=m.form_ready[kind]and any(d['kind']==kind and self.drops[a][1]>now and m._distance(sample[0],d['physical'])<=200 for a,d in visible.items()):wanted.add(sid)
        packets.extend(build_skill_change(s,forget=True,source_type=1)for s in sorted(self.granted-wanted))
        packets.extend(build_skill_change(s,forget=False,source_type=1)for s in sorted(wanted-self.granted))
        for sid in sorted(self.cooldowns.keys()-wanted):
            packets.append(self.cooldown(sid,0));del self.cooldowns[sid]
        for sid in sorted(wanted&{68006,68021,67076,67077,67078}):
            due=self.bow_ready.get(sid,0) if sid in(67076,67078) else self.attack_ready if sid==68006 else m.ability_ready
            if due>now and self.cooldowns.get(sid)!=due:
                total=self.m.spec['native_input']['cooldowns'][str(sid)]['local_cd_ms']
                packets.append(self.cooldown(sid,min(total,math.ceil((due-now)*1000))));self.cooldowns[sid]=due
        self.granted=wanted
        return packets

    def request(self,inner):
        m,r=self.m,self.r
        if int.from_bytes(inner[16:24],'big')!=r.mall.actor:return []
        req=decode_cast_request(inner);sid,flow=req['spell_id'],req['request_flow']
        cid=hashlib.sha256(f'{m.token}:native:{sid}:{flow}'.encode()).hexdigest()[:32]
        if cid in m.commands:return []
        if self.pending is not None:return [build_cast_failure(sid,flow)]
        skills=r.c.active[0];entry=skills.entry_skills;pending=entry.pending
        busy=bool(skills.pending)or(pending is not None and pending['valid']and pending['index']<len(pending['plan']['stages']))
        sample=r._sample();now=r.clock();selected=req['selected_target_id']
        target=int(req['target_raw'],16)if req['target_type']==1 else selected
        if (not m.active()or m.started is None or r.intros is not None and r.intros.blocked(1)
                or sample is None or busy or m._controlled(r.mall.actor)
                or m.pending is not None and (sid!=67054 or m.pending['kind']!='charge')
                or self.casting is not None and sid!=68020
                or self.roll_query is not None and sid!=68020
                or req['sequence_id']not in(0,sid)or req['target_type']not in(1,3)
                or req['target_type']==1 and selected not in(0,target)or req['interact_positions']
                or not math.isfinite(req['caster_direction'])or not math.isfinite(req['caster_level_direction'])):
            return [build_cast_failure(sid,flow)]
        if sid in UNSUPPORTED:
            reason='原马力28514积累来源未闭合，骑乘冲锋尚未接入。'if sid==67055 else'此原栏技能的战斗逻辑尚未接入。'
            return [build_cast_failure(sid,flow),*r._notice(reason)]
        form=m.form if m.form is not None and m._form(m.form)else None
        if str(sid)in m.spec['native_input']['shield_roll']['transforms']:
            return self.begin_roll(req,cid,form)
        if sid==68006:
            return self.basic_attack(req,cid,form,sample[0],now)
        if sid in(67076,67078):
            return self.begin_bow(req,cid,form,now)
        point=sample[0];draft=copy.deepcopy(r.store.state);packets=[];node=None;hp=None
        if sid in PICKUP:
            kind=PICKUP[sid];node=m.drops.get(target)
            if (form is not None or node is None or not node['visible']or node['kind']!=kind
                    or target not in self.drops or self.drops[target][1]<=now
                    or m._distance(point,node['physical'])>200 or now<m.form_ready[kind]
                    or kind=='horse'and m._air()is not False):return [build_cast_failure(sid,flow)]
            packets.append(build_npc_leave(target))
        elif sid==68021:
            if form!='shield'or req['target_type']!=3 or now<m.ability_ready:return [build_cast_failure(sid,flow)]
        elif sid==67077:
            node=m.units.get(target)
            if (form!='bow'or node is None or node['kind']!='horse'or node['hp'][0]<=0
                    or now<m.ability_ready):return [build_cast_failure(sid,flow)]
            from native_dungeon_units import position
            shot_position=position(node,now)[0]
            if m._distance(point,shot_position)>2000:return [build_cast_failure(sid,flow)]
            hp=max(0,node['hp'][0]-(node['hp'][1]+1)//2)
            draft.travel['instance']['hp'][str(target)]=[hp,node['hp'][1]]
            if hp==0:
                from native_dungeon_units import prepare_death
                prepare_death(r,draft,node,r.rng)
        else:
            allowed=form=='horse'if sid==67054 else form in('shield','bow')
            if not allowed or req['target_type']!=3:return [build_cast_failure(sid,flow)]
        direction=(math.atan2(shot_position[1]-point[1],shot_position[0]-point[0])if sid==67077 else req['caster_direction'])
        visual=build_cast_visual_probe(sid,r.mall.actor,flow,routine=0x101,caster_direction=direction,
            target=target if sid in PICKUP or sid==67077 else None)
        if sid==67077:
            visual=append_damage_feedback(visual,[(target,node['hp'][0]-hp,hp,0)])
            packets.append(build_unit_powers(target,hp=(hp,node['hp'][1])))
            if hp==0:packets.append(build_unit_dead(target,timestamp=int(time.time())))
        packets.insert(0,visual)
        def install():
            committed=r.clock()
            if sid in PICKUP:
                packets.extend(m._close_charge(0x200))
                m.form=kind;m.form_until=committed+30;m.ability_ready=committed;m.shield_until=0;m.charge=None
                m.unlocked.add(kind);node['visible']=False;m.form_ready[kind]=committed+35
            elif sid==68021:
                packets[:0]=self.close_roll(0x200)
                m.shield_until=committed+3;m.ability_ready=committed+5
            elif sid==67077:
                from npc_terrain import show_native_damage_if_missing
                m.ability_ready=committed+2
                node['hp']=(hp,node['hp'][1])
                show_native_damage_if_missing(r.terrain,(r.mall.actor,r.context['map_id'],r.scene,r.instance),visual)
            else:
                packets.extend(self.close_bow(0x200))
                packets.extend(m._close_charge(0x200))
                m.form=None;m.form_until=0;m.shield_until=0;m.charge=None
            m.commands=(m.commands+[cid])[-256:]
            r.emit('hanyingying_native_input_committed',skill=sid,flow=flow,target=target,origin='native_172')
            return packets
        return self.commit(str(sid),draft,install)

    def cancel_roll_query(self):
        q=self.roll_query
        if q is None:return []
        self.r.terrain.cancel_height(q['ticket']);self.roll_query=None
        return [build_cast_failure(q['root'],q['flow'])]

    def close_roll(self,routine):
        cast=self.roll_cast
        if cast is None:return []
        self.roll_cast=None
        return [build_cast_visual_probe(cast['skill'],self.r.mall.actor,cast['flow'],routine=routine,caster_direction=cast['direction'])]

    def roll_cost(self,sid):
        from native_entry_runtime import _snapshot,check_shared_entry
        m,r=self.m,self.r;e=r.c.active[0].entry_skills
        now=r.clock();spec=m.spec['native_input']['shield_roll'];row=spec['rows'][str(sid)]['fields']
        if now<self.roll_ready.get(sid,0):raise ValueError('盾翻滚冷却中')
        check_shared_entry(r.c.fashion_summons,e,dict(m.spec['native_input']['cooldowns'][str(sid)],martial=True),now)
        context=_snapshot(r,dict(spell=sid,observe_only=True,target=0))
        state=e.fresh_state(context['scope']);before=copy.deepcopy(e.state)
        for f in row['NeedsCostExtraFunc']['frames']:
            if e.condition(f['conditions'],state,context):raise ValueError('盾翻滚内息不足')
        costs={};restore_delay=0
        for f in row['CostExtraFunc']['frames']:
            if not e.condition(f['conditions'],state,context):continue
            for op in f['operations']:
                a=[v['value']for v in op['arguments']]
                if op['operation_name']=='ResetPowerRestore':
                    restore_delay=max(restore_delay,float(a[2])/1000)
                elif op['operation_name']=='cost':
                    current,maximum=e.resource(state,context,'Mana');amount=int(a[3])
                    if current<amount:raise ValueError('盾翻滚内息不足')
                    costs[1]=(current-amount,maximum)
                else:raise ValueError('未实现的原盾翻滚耗费操作')
        state['version']+=1
        return context['scope'],before,state,costs,restore_delay

    def begin_roll(self,req,cid,form):
        from native_entry_motion import sample,QUERY_SECONDS
        m,r=self.m,self.r;root,flow=req['spell_id'],req['request_flow']
        if form!='shield'or req['target_type']!=3 or m._air()is not False:return [build_cast_failure(root,flow)]
        spec=m.spec['native_input']['shield_roll'];sid=spec['transforms'][str(root)]
        try:
            scope,_,_,_,_=self.roll_cost(sid);begin=sample(r,scope)
        except ValueError:return [build_cast_failure(root,flow)]
        row=spec['rows'][str(sid)]['fields'];direction=req['caster_direction']
        if row['LogicFunc']is not None:
            op=row['LogicFunc']['frames'][0]['operations'][0]
            direction+=math.radians(float(op['arguments'][1]['value']))
        points=[dict(key=f'hyy-roll:{m.token}:{flow}:{i}',x=round(begin['position'][0]+math.cos(direction)*spec['distance']*i/3),
            y=round(begin['position'][1]+math.sin(direction)*spec['distance']*i/3),layer=begin['position'][3])for i in range(4)]
        ticket=r.terrain.request(scope[2],scope[0],scope[1],points,begin['position'][2])
        if not ticket:return [build_cast_failure(root,flow)]
        self.roll_query=dict(root=root,flow=flow,skill=sid,cid=cid,scope=scope,generation=r.c.active[0].entry_skills.generation,
            interruption=r.c.active[0].entry_skills.interruption_serial,
            form_until=m.form_until,begin=begin,points=points,ticket=ticket,direction=direction,deadline=r.clock()+QUERY_SECONDS)
        return []

    def poll_roll(self):
        from native_entry_motion import sample,MAX_DRIFT
        from native_career_counter_motion import grounded_path
        from common_motion_protocol import append_events
        from skill_movement_protocol import build_move_event,MovePoint
        from cooldown_protocol import CooldownRow,build_cooldown_instance
        m,r=self.m,self.r;now=r.clock();q=self.roll_query
        if q is None:
            if self.roll_cast is not None:
                if(not m.active()or not m._form('shield')or m._controlled(r.mall.actor)
                   or r.c.active[0].entry_skills.interruption_serial!=self.roll_cast['interruption']):return self.close_roll(0x200)
                if now>=self.roll_cast['until']:return self.close_roll(0x400)
            return []
        e=r.c.active[0].entry_skills
        try:
            if(not m.active()or not m._form('shield')or m.form_until!=q['form_until']or m._controlled(r.mall.actor)
               or e.interruption_serial!=q['interruption']
               or e.generation!=q['generation']or q['scope']!=(r.mall.actor,r.context['map_id'],r.scene,r.instance)
               or now>=q['deadline']or m._air()is not False):raise ValueError('盾翻滚原输入失效')
            s=sample(r,q['scope'])
            if(s['position'][3]!=q['begin']['position'][3]or math.dist(s['physical_position'][:2],q['begin']['physical_position'][:2])>MAX_DRIFT):raise ValueError('盾翻滚起点变化')
            answer=r.terrain.take(q['ticket'])
            if answer is None:return []
            path=grounded_path(r,q['scope'],q['points'],s,answer)
            if len(path)<2:raise ValueError('盾翻滚路径受阻')
            scope,before,state,costs,restore_delay=self.roll_cost(q['skill'])
        except ValueError:
            return self.cancel_roll_query()
        visual=append_events(build_cast_visual_probe(q['skill'],r.mall.actor,q['flow'],routine=0x101,caster_direction=q['direction']),
            [build_move_event([MovePoint(*p)for p in path],q['direction'])])
        draft=copy.deepcopy(r.store.state);draft.powers.update(costs)
        binding=m.spec['native_input']['cooldowns'][str(q['skill'])];summons=r.c.fashion_summons
        def validate():
            if r.c.active[0].entry_skills is not e or e.generation!=q['generation']or e.state!=before:
                raise ValueError('盾翻滚封存的技能账本已变化')
        def install():
            committed=r.clock();packets=self.close_roll(0x200)+[visual,build_unit_powers(r.mall.actor,powers=costs)]
            state['status']['mana_restore_at']=max(state['status'].get('mana_restore_at',0),committed+restore_delay)
            e.scope=scope;e.state=state;r.effect.powers.update(costs)
            self.roll_ready[q['skill']]=committed+binding['native_cd_ms']/1000
            packets.append(self.cooldown(q['skill'],binding['native_cd_ms']))
            packets.extend(summons._install_shared_groups(r.mall.actor,binding,committed))
            g=next(g for g in binding['groups']if g['id']==0);duration=int(g['duration_ms']);until=committed+duration/1000
            summons.cooldowns[(r.mall.actor,0)]=until;summons.performance_gcd=(r.mall.actor,until,duration)
            summons.shared_group_sources[(r.mall.actor,0)]=(q['skill'],until,duration)
            packets.append(build_cooldown_instance([CooldownRow(0,0,duration,duration)]))
            m.shield_until=0;m.commands=(m.commands+[q['cid']])[-256:]
            self.form_casts={k:id(v)for k,v in r.casts.items()}
            self.roll_query=None;self.roll_cast=dict(skill=q['skill'],flow=q['flow'],direction=q['direction'],interruption=q['interruption'],
                until=committed+m.spec['native_input']['shield_roll']['visual_seconds'])
            r.emit('hanyingying_shield_roll_committed',root=q['root'],skill=q['skill'],flow=q['flow'],ground_checked=True,arrival_verified=False)
            return packets
        return self.commit('roll:'+str(q['skill']),draft,install,validate)

    def close_bow(self,routine):
        c=self.casting
        if c is None:return []
        self.casting=None
        return [build_cast_visual_probe(c['skill'],self.r.mall.actor,c['flow'],routine=routine,caster_direction=c['direction'])]

    def begin_bow(self,req,cid,form,now):
        from native_entry_runtime import check_shared_entry
        from cooldown_protocol import CooldownRow,build_cooldown_instance
        m,r=self.m,self.r;sid,flow=req['spell_id'],req['request_flow']
        if form!='bow' or now<self.bow_ready.get(sid,0):return [build_cast_failure(sid,flow)]
        binding=m.spec['native_input']['cooldowns'][str(sid)]
        summons=r.c.fashion_summons;entry=r.c.active[0].entry_skills
        try:check_shared_entry(summons,entry,dict(binding,martial=True),now)
        except ValueError:return [build_cast_failure(sid,flow)]
        spec=m.spec['native_input']['bow_casts'][str(sid)]
        direction=req['caster_direction']
        visual=build_cast_visual_probe(sid,r.mall.actor,flow,routine=0x21,caster_direction=direction)
        draft=copy.deepcopy(r.store.state)
        def install():
            committed=r.clock();packets=[visual]
            self.casting=dict(skill=sid,flow=flow,direction=direction,due=committed+spec['cast_ms']/1000,interruption=entry.interruption_serial)
            self.bow_ready[sid]=committed+binding['native_cd_ms']/1000
            group,=[g for g in binding['groups'] if g['id']==0]
            duration=int(group['duration_ms']);until=committed+duration/1000
            summons.cooldowns[(r.mall.actor,0)]=until
            summons.performance_gcd=(r.mall.actor,until,duration)
            summons.shared_group_sources[(r.mall.actor,0)]=(sid,until,duration)
            packets.append(build_cooldown_instance([CooldownRow(0,0,duration,duration)]))
            packets.extend(summons._install_shared_groups(r.mall.actor,binding,committed))
            m.commands=(m.commands+[cid])[-256:]
            r.emit('hanyingying_native_bow_started',skill=sid,flow=flow,due=self.casting['due'])
            return packets
        return self.commit(str(sid)+':start',draft,install)

    def poll_bow(self):
        from dataclasses import replace
        from native_career_area_owner import inside_shape
        from native_dungeon_damage import POLICY,quote_player_attack,damage_row
        from native_dungeon_units import rows,stage_hits,install_hits,position
        m,r=self.m,self.r;c=self.casting
        if c is None:return []
        if not m.active():return self.clear()
        if (not m._form('bow') or m._controlled(r.mall.actor)
                or r.c.active[0].entry_skills.interruption_serial!=c['interruption']):
            return self.commit(str(c['skill'])+':cancel',copy.deepcopy(r.store.state),lambda:self.close_bow(0x200))
        now=r.clock();sample=r._sample()
        if now<c['due'] or sample is None:return []
        sid=c['skill'];spec=m.spec['native_input']['bow_casts'][str(sid)]
        point=sample[0];caster=r._player(point)
        caster=replace(caster,learned_skills=(*caster.learned_skills,sid))
        rng=copy.deepcopy(r.rng);quotes=[]
        for actor,node in rows(r):
            npc=replace(r._npc(node),position=position(node,now)[0])
            costs=spec.get('life_costs',{})
            fraction=sum(costs[str(b)] for b in m.spec['native_input']['army_buffs'].get(str(node['row']['template_id']),[]) if str(b)in costs)
            if fraction and m.units.get(actor)is node and node['visible']:
                npc=replace(npc,visible=True)
            if (not npc.visible or not npc.enemy or npc.hp<=0 or point[3]!=npc.position[3]
                    or not inside_shape(spec['geometry'],point,c['direction'],npc.position)):continue
            plan=quote_player_attack(sid,caster,npc,policy=POLICY,rng=rng,now=now,catalog_data=spec['catalog'])
            if fraction:
                cost=round(npc.max_hp*fraction)
                damage=min(max(0,npc.hp-npc.hp_floor),plan['damage']+cost)
                hp=npc.hp-damage;hit=plan['hits'][-1]
                incoming=plan['incoming_damage']+cost
                hit.update(original_direct_hit=hit['hit'],direct_damage=hit['damage'],hit=True,damage=damage,new_hp=hp,incoming_damage=incoming,original_life_cost=cost)
                plan.update(damage=damage,new_hp=(hp,npc.max_hp),incoming_damage=incoming,killed=hp==0,original_life_cost=cost)
                plan['feedback']['event37']=[damage_row(actor,plan)]
                plan['feedback']['power_sync']['powers'][0]=plan['new_hp']
                plan['feedback']['unit_dead_actor']=actor if hp==0 else None
            quotes.append(dict(target=actor,damage_plan=plan))
        draft=copy.deepcopy(r.store.state);stage_hits(r,draft,quotes,rng,root=sid)
        visual=build_cast_visual_probe(sid,r.mall.actor,c['flow'],routine=0x100,caster_direction=c['direction'])
        feedback=[hit for q in quotes for hit in q['damage_plan']['feedback']['event37'] if hit[1]>0]
        if feedback:visual=append_damage_feedback(visual,feedback)
        deaths=[build_unit_dead(q['target'],timestamp=int(time.time())) for q in quotes if q['damage_plan']['killed']]
        def install():
            r.rng.setstate(rng.getstate());self.casting=None
            packets=[visual,*install_hits(r,quotes),*deaths]
            from npc_terrain import show_native_damage_if_missing
            show_native_damage_if_missing(r.terrain,(r.mall.actor,r.context['map_id'],r.scene,r.instance),visual)
            r.emit('hanyingying_native_bow_finished',skill=sid,flow=c['flow'],targets=[q['target'] for q in quotes])
            return packets
        return self.commit(str(sid)+':finish',draft,install)

    def basic_attack(self,req,cid,form,point,now):
        from dataclasses import replace
        from native_dungeon_damage import POLICY,quote_player_attack
        from native_dungeon_units import target,stage_hits,install_hits,position
        from native_entry_runtime import check_shared_entry
        from skill_behavior_protocol import with_behavior
        from cooldown_protocol import CooldownRow,build_cooldown_instance
        m,r=self.m,self.r;sid,flow=req['spell_id'],req['request_flow']
        actor=int(req['target_raw'],16) if req['target_type']==1 else 0
        node=target(r,actor)
        if form!='shield' or req['target_type']!=1 or not actor or node is None or now<self.attack_ready:
            return [build_cast_failure(sid,flow)]
        npc=replace(r._npc(node),position=position(node,now)[0])
        if not npc.visible or not npc.enemy or npc.hp<=0 or m._distance(point,npc.position)>300:
            return [build_cast_failure(sid,flow)]
        binding=m.spec['native_input']['cooldowns'][str(sid)]
        summons=r.c.fashion_summons;entry=r.c.active[0].entry_skills
        try:check_shared_entry(summons,entry,dict(binding,martial=True),now)
        except ValueError:return [build_cast_failure(sid,flow)]
        spec=m.spec['native_input']['shield_basic'];rng=copy.deepcopy(r.rng)
        override=rng.random()<spec['behavior_override']['chance']
        caster=r._player(point)
        caster=replace(caster,learned_skills=(*caster.learned_skills,sid))
        plan=quote_player_attack(sid,caster,npc,policy=POLICY,rng=rng,now=now,catalog_data=spec['catalog'])
        visual=build_cast_visual_probe(sid,r.mall.actor,flow,routine=0x101,
            caster_direction=req['caster_direction'],target=actor)
        if override:visual=with_behavior(visual,spec['behavior_override']['behavior'],strike_type=spec['behavior_override']['strike_type'])
        if plan['damage']:visual=append_damage_feedback(visual,plan['feedback']['event37'])
        draft=copy.deepcopy(r.store.state);quotes=[dict(target=actor,damage_plan=plan)]
        stage_hits(r,draft,quotes,rng,root=sid)
        death=build_unit_dead(actor,timestamp=int(time.time())) if plan['killed'] else None
        def install():
            committed=r.clock();r.rng.setstate(rng.getstate())
            packets=self.close_roll(0x200)+[visual,*install_hits(r,quotes)]
            if death is not None:packets.append(death)
            self.attack_ready=committed+binding['native_cd_ms']/1000
            group,=binding['groups'];duration=int(group['duration_ms']);until=committed+duration/1000
            summons.cooldowns[(r.mall.actor,0)]=until
            summons.performance_gcd=(r.mall.actor,until,duration)
            summons.shared_group_sources[(r.mall.actor,0)]=(sid,until,duration)
            packets.append(build_cooldown_instance([CooldownRow(0,0,duration,duration)]))
            m.commands=(m.commands+[cid])[-256:]
            from npc_terrain import show_native_damage_if_missing
            show_native_damage_if_missing(r.terrain,(r.mall.actor,r.context['map_id'],r.scene,r.instance),visual)
            r.emit('hanyingying_native_input_committed',skill=sid,flow=flow,target=actor,damage=plan['damage'],
                behavior=67087 if override else 68006,origin='native_172')
            return packets
        return self.commit(str(sid),draft,install)
