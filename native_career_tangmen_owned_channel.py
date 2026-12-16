"""已提交的暗器阶段在获准的傀儡施放后继续结算。

The original paid Cast/Store seals the finite phase budget. Remaining
original root phases belong to this scheduler on the SAME Skills.poll and
combat-owner Store. No e.issued injection,hidden child,input grant,thread or
writer is added. Pure current Baoyu lease owns transfer/mode/end semantics.
"""
from dataclasses import dataclass,replace
from collections import OrderedDict
import copy,math
from native_career_action_read import now as action_now,active as action_read
from native_career_cast_bridge import _hash
from native_career_mechanic_state import NAMESPACE,profile_fingerprint
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_facts import augment
from native_career_target_registry import bind,within,selected
from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL,resolved_hit,finish,installed as install_phase
from native_career_damage_modifiers import bind as bind_math
from native_dungeon_damage import player_from_profile,damage_row
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
from skill_protocol import build_cast_visual_probe
from skill_behavior_protocol import with_behavior
from native_career_tangmen_channels import _puppet
import native_tangmen_fusion as fusion

ROOT=14103001;ATTR='_career_tangmen_owned_channel';_SEAL=object()
DARK=frozenset((14101001,14114001,14119001))
PUPPET=frozenset((14110001,14112001,14113001,14122001))|fusion.ROOTS
POLICY='LOCAL actual committed Baoyu remaining-stage owner;original cast budget/lease retained'
def enabled(e):return bool(e and e.profile.get('_description_semantics_enabled')is True and e.profile['id']==4
    and(ROOT in e.profile.get('skills',())or fusion.selected(e.profile)))
def _lease(e,state=None):return((e.state if state is None else state)or{}).get(NAMESPACE,{}).get('4',{}).get('statuses',{}).get('baoyu')
def _service(e,create=False,root=ROOT):
    if root==ROOT:
        s=getattr(e,ATTR,None)
        if s is None and create:s=Service(e,root);setattr(e,ATTR,s)
        return s
    services=getattr(e,ATTR+'_dark',{})
    s=services.get(root)
    if s is None and create:
        s=Service(e,root);services[root]=s;setattr(e,ATTR+'_dark',services)
    return s
def _services(e):return [s for s in [_service(e),*getattr(e,ATTR+'_dark',{}).values()]if s is not None]

def manual_source(e,c,*,settled=False):
    """星雨三式仅认原已付费施放及本并行消费者的实际提交回执。"""
    if not enabled(e)or c is None or c.root!=14101001:return False
    s=_service(e,root=c.root)
    if not s or not s.valid()or s.source.commit.cast is not c.cast or s.source.plan['_career_sequence']is not c.sequence:return False
    if not settled:return True
    from native_tangmen_owned_image import RECEIVED as IMAGE_RECEIVED
    confirmed=e.state.get('status',{}).get(IMAGE_RECEIVED,{})
    if any(not confirmed.get(key,{}).get('accepted')for key in s.remote_keys):return False
    receipts=c.owner.store.state.travel['instance']['casts']if c.scope[3]else c.owner.state['receipts']
    return all(i in s.done and 'owned-baoyu:'+_hash((c.scope,c.flow,c.generation,i))in receipts for i in range(1,len(s.source.stages)+1))

def manual_pending_allows(e,c):
    # 调用方已验证本手动输入的真实Source、全部命中Store与原eligible_at。
    # 已完成的星雨自己留下的展示等待，也不能阻挡同次下一输入。
    if c.root!=14101001 or not e.pending:return False
    pending_root=e.pending['plan']['spell']
    if pending_root not in({c.root}|fusion.ROOTS):return False
    return any(s.root in fusion.ROOTS and s.owned and s.valid()for s in _services(e))
def _context(o,e):
    if getattr(o,'context',None)is not None:
        from native_entry_runtime import _snapshot
        return _snapshot(o,dict(spell=0,flow=0,target=0,observe_only=True))
    from native_entry_world import snapshot
    return snapshot(o,dict(spell=0,flow=0,target=0,observe_only=True))

@dataclass(frozen=True)
class Source:
    seal:object;owner:object;entry:object;commit:object;plan:object;scope:tuple
    profile:str;session:object;flow:int;generation:int;until:float;stages:tuple
    generation_map:object;private_target:object;row_stamps:tuple;remote_locks:dict;signature:str
def _signature(src):
    from native_career_sequence import _sha
    return _sha(dict(scope=src.scope,profile=src.profile,session=src.session,flow=src.flow,
        generation=src.generation,until=src.until,stages=src.stages,generation_map=src.generation_map,
        private_target=src.private_target,row_stamps=src.row_stamps,remote_locks=src.remote_locks,direction=src.plan['direction']))

class Service:
    def __init__(self,e,root):self.e=e;self.root=root;self.source=None;self.done=set();self.pending=None;self.issued=OrderedDict();self.next_at=0;self.owned=False;self.flow=0xB000;self.epoch=0;self.generation=0;self.mode=None;self.remote_keys=set()
    def lease(self):
        if self.root in fusion.ROOTS:return(self.e.state or{}).get(NAMESPACE,{}).get('4',{}).get('statuses',{}).get(fusion.tag(self.root))
        return _lease(self.e)if self.root==ROOT else dict(mode='owner',until=self.source.until)if self.source else None
    def valid(self,*,allow_before_install=False):
        e=self.e;s=self.source;l=self.lease()
        if s:
            if not enabled(e)or e.scope!=s.scope or profile_fingerprint(e.profile)!=s.profile:return False
            if self.root==14114001 and 14114200 in e.profile.get('_knack_deco_groups',()):
                if s.owner.c.active[0].movement.moving or tuple(_context(s.owner,e)['position'])!=tuple(s.commit.cast.mechanic_context['position']):return False
            from native_career_sequence import _row_stamp
            if(s.signature!=_signature(s)or s.commit.action.token not in getattr(e,'_career_action_installed',{})
               or any(_row_stamp(e,self.root,self.root,st)!=stamp for st,stamp in zip(s.stages,s.row_stamps))):return False
            cast=s.owner.casts.get((self.root,s.flow))
            if not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=s.generation:return False
        return bool(s and s.seal is _SEAL and enabled(e)and e.scope==s.scope and action_now(e)<s.until
            and l and action_now(e)<l['until']and l['until']==s.until and profile_fingerprint(e.profile)==s.profile
            and e.generation in((self.generation,self.generation-1)if allow_before_install else(self.generation,))
            and s.owner.c.active[0].entry_skills is e and s.owner.c.profile is e.profile and s.owner.c.scene_ready
            and s.owner.active()and s.owner.store.state.powers[0][0]>0
            and(l['mode']=='puppet_only'or not e.controlled(e.actor))
            and getattr(s.owner.c,'session_nonce',None)==s.session)
    def sync_mode(self):
        l=self.lease()
        mode=(l['mode'],l.get('replacement_bonus',1),l.get('actor'))if l else None
        if self.mode is not None and mode!=self.mode:self.epoch+=1;self.pending=None
        self.mode=mode
    def cancel(self):
        s=self.source;e=self.e
        if s and self.matches_pending():
            e.pending=None
            for p in e.issued.values():
                if(p['root'],p['flow'],p['generation'])==(self.root,s.flow,s.generation):p['valid']=False
        self.source=None;self.pending=None;self.owned=False;self.epoch+=1
    def matches_pending(self):
        p=self.e.pending;s=self.source
        return bool(s and p and(p['plan']['spell'],p['plan']['flow'],p['plan']['generation'])==(self.root,s.flow,s.generation))
    def specs(self):
        s=self.source;l=self.lease();remaining=[(i,st)for i,st in enumerate(s.stages,1)if i not in self.done]
        if l['mode']!='puppet_only':return remaining
        # Transfer replaces the body channel;it never doubles a same-tick
        # Qisha pair or starts a new six-shot budget.
        found=set();out=[]
        for i,st in remaining:
            n=st.get('semantic_ordinal',i)
            if n in found:continue
            found.add(n);out.append((i,st))
        return out
    def poll(self):
        if not self.source:return []
        if not self.valid():self.cancel();return []
        self.sync_mode()
        if not self.owned:return []
        if self.pending is not None:return [self.pending['raw']]if self.e.clock()>=self.pending['retry_at']else[]
        if action_now(self.e)<self.next_at:return []
        specs=self.specs()
        if not specs:
            if self.matches_pending():self.e.pending['index']=len(self.source.stages);self.e.pending['next_at']=action_now(self.e)+.6
            self.owned=False;return []
        i,st=specs[0];self.flow=(self.flow+1)&65535 or 1
        raw=build_cast_visual_probe(self.root,self.e.actor,self.flow,routine=0x101,caster_direction=self.source.plan['direction'])
        raw=with_behavior(raw,st.get('override')or st['behavior'])
        job=dict(raw=raw,ordinal=i,stage=st,epoch=self.epoch,wire_flow=self.flow,retry_at=self.e.clock(),attempts=0)
        self.pending=job;self.issued[raw]=job
        while len(self.issued)>128:self.issued.popitem(last=False)
        return [raw]
    def poll_one(self,*,action=None):
        """只发放本服务一段或完成本服务取消，伤害另行接受。"""
        if self.source is None:return [],None
        from native_tangmen_boundary import begin,complete,channel_state
        source=self.source;owner=source.owner;before=begin(owner,action)
        packets=self.poll()
        self.last_completion=complete('channel-issue',owner,self,before,source,
            channel_state(self),action=action)
        return packets,self.last_completion

def cast_facts(e,facts):
    from native_tangmen_followups import cast_facts as coattack_cast_facts
    facts=coattack_cast_facts(e,facts)
    services=[s for s in _services(e)if s.valid()and s.specs()]
    if not services:return facts
    s=next((s for s in services if s.root==ROOT),None)
    out=copy.deepcopy(facts);root=out['root']
    if root==14111001 and s is not None:
        try:_puppet(s.source.owner,e,out)
        except ValueError:return facts
        out['baoyu_native_channel_active']=True
    if root in PUPPET and 14124001 in e.profile.get('skills',()):
        out.update(parallel_owner_admitted=True,dark_skill_active=True)
    return out

def record_cast(prepared,proposal):
    """After real accepted Cast Store/action token,before Entry gen install."""
    from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL,_payload
    if type(prepared)is not Commit or prepared.seal is not CAST_SEAL:return
    e=prepared.cast.controller
    if not enabled(e):return
    if(prepared.action.token not in getattr(e,'_career_action_installed',{})or prepared.cast.payload_sha256!=_payload(prepared.cast)
       or prepared.cast.owner.store.state is not prepared.store):raise ValueError('Actual installed Tangmen channel Cast required')
    from native_tangmen_followups import record_cast as followup_cast
    followup_cast(prepared,proposal)
    root=proposal['spell']
    for old in list(getattr(e,ATTR+'_dark',{}).values()):
        if not old.source:continue
        if old.root in fusion.ROOTS and root not in fusion.ROOTS and old.valid(allow_before_install=True):
            old.generation=proposal['generation'];old.epoch+=1;old.pending=None;old.owned=True;continue
        if root in PUPPET and 14124001 in e.profile.get('skills',())and old.valid(allow_before_install=True):
            old.generation=proposal['generation'];old.epoch+=1;old.pending=None;old.owned=True
        else:old.cancel()
    if root in DARK|fusion.ROOTS:
        from native_career_sequence import _row_stamp
        dark=_service(e,True,root);stages=tuple(copy.deepcopy(proposal['stages']));sourcecast=prepared.cast.owner.casts[(root,proposal['flow'])]
        ctx=prepared.cast.mechanic_context;until=action_now(e)+sum(st['hold']+st['delay']for st in stages)+2
        if root in fusion.ROOTS:until=prepared.action.state[NAMESPACE]['4']['statuses'][fusion.tag(root)]['until']
        if root==14101001:until=proposal['state']['combos'][str(root)]['until']
        src=Source(_SEAL,prepared.cast.owner,e,prepared,proposal,tuple(proposal['scope']),profile_fingerprint(e.profile),
            getattr(prepared.cast.owner.c,'session_nonce',None),proposal['flow'],proposal['generation'],until,stages,
            copy.deepcopy(sourcecast.get('generation_map')),
            (ctx.get('target'),ctx.get('target_generation'))if proposal['scope'][3]else None,
            tuple(_row_stamp(e,root,root,st)for st in stages),copy.deepcopy(sourcecast.get('remote_image_locks',{})),'')
        dark.source=replace(src,signature=_signature(src));dark.done=set();dark.pending=None;dark.next_at=action_now(e);dark.owned=False;dark.remote_keys=set()
        if root in fusion.ROOTS:dark.next_at+=stages[0]['delay']/1000
        dark.epoch+=1;dark.generation=proposal['generation']
        lease=dark.lease();dark.mode=(lease['mode'],lease.get('replacement_bonus',1),lease.get('actor'))
        if root in fusion.ROOTS:return
    s=_service(e,True);l=_lease(e);root=proposal['spell']
    if root==ROOT:
        marker=proposal['stages'][0]['row'].get('_career_tangmen_channel',{})
        if marker.get('finisher')or not l:s.cancel();return
        sourcecast=prepared.cast.owner.casts.get((ROOT,proposal['flow']),{})
        target=prepared.cast.mechanic_context.get('target');gen=prepared.cast.mechanic_context.get('target_generation')
        from native_career_sequence import _row_stamp
        stages=tuple(copy.deepcopy(proposal['stages']))
        src=Source(_SEAL,prepared.cast.owner,e,prepared,proposal,tuple(proposal['scope']),profile_fingerprint(e.profile),
            getattr(prepared.cast.owner.c,'session_nonce',None),proposal['flow'],proposal['generation'],l['until'],
            stages,copy.deepcopy(sourcecast.get('generation_map')),
            (target,gen)if proposal['scope'][3]else None,tuple(_row_stamp(e,ROOT,ROOT,st)for st in stages),copy.deepcopy(sourcecast.get('remote_image_locks',{})),'')
        s.source=replace(src,signature=_signature(src))
        s.done=set();s.pending=None;s.next_at=action_now(e);s.owned=False;s.remote_keys=set();s.epoch+=1;s.generation=proposal['generation']
        s.mode=(l['mode'],l.get('replacement_bonus',1),l.get('actor'))
        return
    if not s.source:return
    if not l or l['until']!=s.source.until:s.cancel();return
    # The pure cast has already decided exactly which input may keep/transfer
    # this channel. Only success can advance the concurrent CAS generation.
    s.generation=proposal['generation'];s.epoch+=1;s.pending=None;s.owned=True

def record_phase(commit):
    """First original real DEFAULT Store hands off the remaining budget."""
    if commit is None:return
    p=commit.phase;e=p.controller;s=_service(e,root=p.issued['root'])
    if not s or not s.source or p.issued.get('kind')!='default':return
    src=s.source
    if(p.owner is not src.owner or p.issued['flow']!=src.flow or p.issued['generation']!=src.generation
       or commit.action.token not in getattr(e,'_career_action_installed',{})or p.owner.store.state is not commit.store):return
    s.done.add(p.issued['ordinal']);s.owned=True
    st=src.stages[p.issued['ordinal']-1];s.next_at=action_now(e)+st['hold']
    if s.matches_pending():e.pending['_tangmen_owned']=True;e.pending['next_at']=s.next_at

def replaces_pending(e):
    return any(s.owned and s.matches_pending()and e.pending.get('_tangmen_owned')is True for s in _services(e))
def install_event_transfer(service):
    """原历史来袭同Store已写入转交；只交出尚未结算的原付费阶段。"""
    service.sync_mode();service.owned=True
    if service.matches_pending():
        service.e.pending['_tangmen_owned']=True;service.e.pending['next_at']=service.next_at
    source=service.source
    for phase in service.e.issued.values():
        if (phase['root'],phase['flow'],phase['generation'])==(service.root,source.flow,source.generation):
            phase['valid']=False

def poll(e):
    if action_read(e)is not None:raise ValueError('原动作须逐服务发放暗器阶段并独立结算镜像ACK')
    from native_tangmen_owned_image import poll as image_ack
    return image_ack(e)+[packet for s in _services(e)for packet in s.poll()]
def owns(owner,raw):
    e=owner.c.active[0].entry_skills
    return any(raw in s.issued and(s.source is None or s.source.owner is owner)for s in _services(e))

def row_for_phase(p):
    s=_service(p.controller,root=p.issued['root'])
    if(not s or not s.valid()or s.pending is None or s.source.owner is not p.owner
       or(p.issued['flow'],p.issued['generation'],p.issued['ordinal'])!=(s.source.flow,s.source.generation,s.pending['ordinal'])):
        raise ValueError('Actual paid Tangmen independent impact source required')
    return copy.deepcopy(s.pending['stage']['row'])

def _phase(o,e,s,job,ctx,builder,rng,count,origin,puppet):
    src=s.source;st=job['stage'];row=st['row'];root=s.root
    facts=augment(o,e,ctx,root=root,flow=src.flow,generation=src.generation,
        ordinal=st.get('semantic_ordinal',job['ordinal']),phase=row['id'],row=row,
        event_id=f'owned-baoyu:{src.flow}:{src.generation}:{job["ordinal"]}:{ctx.get("target")or 0}')
    facts.update(actual_skill_id=row['id'],target_count=count,target_player_count=0,player_target_count=0,
        damage_source='puppet'if puppet else'owner',damage_source_actor=puppet['actor']if puppet else e.actor,
        owned_baoyu_source=root==ROOT,tangmen_damage_origin=origin if puppet else None)
    if root==14114001:facts['fenghua_phase_multiplier']=row['_career_tangmen_channel']['multiplier']
    from native_tangmen_followups import movement_facts
    facts=movement_facts(e,o,facts)
    if puppet:facts.update(puppet=copy.deepcopy(puppet),puppet_attack_proven=True)
    if root in fusion.ROOTS:
        facts=fusion.facts(o,e,dict(root=root,flow=src.flow,generation=src.generation,ordinal=job['ordinal']),row,facts)
    if builder is None:builder=Builder(e.profile,e.fresh_state(ctx['scope']),facts)
    before=builder.add('before_damage',**facts)if ctx.get('target')else None
    modifier=bind_math(dict(before.modifiers),actor=e.actor,target=facts['target'],root=root,skill=row['id'],
        scope=ctx['scope'],flow=src.flow,generation=src.generation,phase='owned-baoyu:'+str(job['ordinal']))if before else None
    quoted=copy.copy(o);quoted.rng=rng
    issued=dict(root=root,flow=src.flow,generation=src.generation,ordinal=job['ordinal'],skill=row['id'],kind='dedicated')
    if root==14101001:
        from native_career_sequence import phase_annotation
        issued['career_sequence']=phase_annotation(src.plan,job['ordinal'])
    return Phase(PHASE_SEAL,o,e,issued,
        e.scope,copy.deepcopy(e.state),e.generation,e.serial,profile_fingerprint(e.profile),builder,facts,rng,quoted,modifier,None,(),row['id'])

def accept(owner,raw):
    return _accept(owner,raw,())

def accept_one(owner,raw,*,action=None):
    """接受同一已发放job，完成原Store、目标、资源和预算尾链。"""
    from native_tangmen_boundary import begin,complete,channel_state
    e=owner.c.active[0].entry_skills
    if not owns(owner,raw):raise ValueError('暗器独立接受要求本服务原阶段')
    service=next(s for s in _services(e)if raw in s.issued and(s.source is None or s.source.owner is owner))
    service.last_completion=None;source=service.source;before=begin(owner,action)
    packets=_accept(owner,raw,(),boundary=(before,action))
    if service.last_completion is None:
        # 原取消、模式转换和等待也保留精确来源及状态，不能冒充命中。
        service.last_completion=complete('channel-issue',owner,service,before,source,
            channel_state(service),action=action)
    return packets,service.last_completion

def _accept(owner,raw,hit_counts,*,boundary=None):
    e=owner.c.active[0].entry_skills
    if not owns(owner,raw):return None
    s=next(s for s in _services(e)if raw in s.issued and(s.source is None or s.source.owner is owner));root=s.root
    s.sync_mode()
    job=s.issued[raw]
    if s.pending is not job or not s.valid()or job.get('epoch')!=s.epoch:return []
    src=s.source;ctx=_context(owner,e);registry=bind(owner,e,ctx);l=s.lease();st=job['stage']
    if src.private_target and(root not in(DARK|{ROOT})or src.private_target[0]>>48!=0x1f):
        try:t=selected(registry,src.private_target[0])
        except ValueError:s.cancel();return []
        if t.generation!=src.private_target[1]:s.cancel();return []
    puppet=None
    if l['mode']=='puppet_only'or st['row'].get('_career_tangmen_channel',{}).get('source_mode')=='puppet':
        try:puppet=_puppet(owner,e,ctx)
        except ValueError:return [] # Actual outbox/pose owner must finish;no guessed anchor.
        if puppet['actor']!=l['actor']:s.cancel();return []
        if root==fusion.POJUN and puppet['mode']!='placed':s.cancel();return []
    origin=tuple(puppet['position'])if puppet else tuple(ctx['position'])
    if root in(14101001,14114001):
        actor=src.commit.cast.mechanic_context['target']
        try:targets=(selected(registry,actor),)
        except ValueError:targets=()
        targets=tuple(t for t in targets if t.physical[3]==origin[3]and math.dist(t.physical[:3],origin[:3])<=st['row']['selection']['distanceMax'])
    elif root==14119001:
        direction=src.plan['direction'];targets=[]
        for target in within(registry,origin,2200):
            dx=target.physical[0]-origin[0];dy=target.physical[1]-origin[1]
            if 0<=dx*math.cos(direction)+dy*math.sin(direction)<=2200 and abs(-dx*math.sin(direction)+dy*math.cos(direction))<=327:targets.append(target)
        targets=tuple(targets)
    else:targets=within(registry,origin,1000 if root in fusion.ROOTS else 600)
    if src.generation_map is not None:targets=tuple(t for t in targets if src.generation_map.get(t.actor)==t.generation)
    from native_tangmen_owned_image import candidates as image_candidates,stage as stage_image,validate as validate_image,installed as install_image
    from native_career_image_remote import RemoteTarget,facts as image_facts
    targets=(*targets,*image_candidates(s,registry,origin))
    ctx=dict(ctx,target=None,target_powers={});rng=copy.deepcopy(owner.rng);builder=None;phase=None
    world=None if ctx['private']else copy.deepcopy(owner.state);draft=copy.deepcopy(owner.store.state)
    receipt='owned-baoyu:'+_hash((src.scope,src.flow,src.generation,job['ordinal']))
    quotes=[];primary_deaths=[];damages=[];tails=[];image_strikes=[]
    count=hit_counts[-1]if hit_counts else len(targets)
    from native_career_phase_sources import caster as source_caster
    from native_career_phase_bridge import quote_player
    from world_mob_combat import _mob,_context as world_context,apply_quote
    for target in targets:
        target_context=image_facts(target.selection,ctx)if type(target)is RemoteTarget else dict(ctx,target=target.actor)
        phase=_phase(owner,e,s,job,target_context,builder,rng,count,origin,puppet);builder=phase.builder
        caster=owner._player(ctx['position'])if ctx['private']else owner._caster(owner._sample())
        caster,_,_=source_caster(e,caster,st['row'])
        if type(target)is RemoteTarget:
            image_strikes.append(stage_image(s,job,phase,target,caster,puppet));continue
        npc=owner._npc(target.node,context=ctx)if ctx['private']else _mob(target.before,world_context(world),generation=target.generation,service_actor_ids=registry.service_ids)
        plan=quote_player(phase,phase.quote_owner,st['row']['id'],caster,npc,root=root,context=phase.facts,rng=rng,
            career_modifiers=phase.math,aggregate_combo=False,policy='offline-dungeon-combat-v1')
        resolved_hit(phase,plan)
        plan=copy.deepcopy(plan)
        plan.update(actual_owned_baoyu_source=root==ROOT,source_career_root=root,source_channel_flow=src.flow,
            source_channel_generation=src.generation,coefficient_policy=copy.deepcopy(st['row'].get('_local_career_damage_source')),
            physical_origin_policy='LOCAL owner learned-root arithmetic at actual acknowledged puppet center'if puppet else'actual native sampled owner center')
        q=dict(context=world_context(world)if world is not None else dict(owner=e.actor,map_id=src.scope[1],scene=src.scope[2]),
            receipt=receipt+':'+str(target.actor),target=target.actor,generation=target.generation,template_id=target.before.get('template_id'),
            expected_position=target.physical,damage_plan=plan,death_token=f'{src.scope[2]}:{target.actor}:{target.generation}'if plan['killed']else None)
        quotes.append(q)
        if ctx['private']:
            ins=draft.travel['instance'];ins['hp'][str(target.actor)]=list(plan['new_hp'])
            if plan['killed']:
                from native_dungeon_units import prepare_death
                prepare_death(owner,draft,target.node,rng,at=ctx['now']);primary_deaths.append(target.actor)
        else:world,_=apply_quote(world,q)
        if plan['damage']:damages.append(damage_row(target.actor,plan))
        tails.append(build_unit_powers(target.actor,hp=plan['new_hp'],dingli=plan['new_dingli']))
        if plan['killed']:
            import time
            tails.append(build_unit_dead(target.actor,timestamp=int(time.time())))
    if phase is None:phase=_phase(owner,e,s,job,ctx,None,rng,0,origin,puppet)
    if root==fusion.QISHA and job['ordinal']==1:
        actual=sum(q['damage_plan']['damage']>0 for q in quotes)
        if actual!=count:
            if len(hit_counts)>=4:raise ValueError('Linghua actual first-hit count did not converge')
            return _accept(owner,raw,(*hit_counts,actual),boundary=boundary)
    if root==14119001:
        actual=sum(any(hit['hit']for hit in q['damage_plan']['hits'])for q in quotes)
        if actual!=count:
            if len(hit_counts)>=4:raise ValueError('Ruyan actual target count did not converge')
            return _accept(owner,raw,(*hit_counts,actual),boundary=boundary)
    if ctx['private']:draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
    else:world['receipts']=[*world['receipts'],receipt][-512:]
    commit=finish(phase,e.fresh_state(ctx['scope']),ctx,None,{},draft,world_draft=world,resolved=True,primary_deaths=tuple(primary_deaths),primary_quotes=tuple(quotes))
    if not s.valid()or s.pending is not job or job['epoch']!=s.epoch:raise ValueError('Actual Baoyu channel source changed before Store')
    from native_career_target_registry import validate as validate_target
    try:
        for target in targets:validate_target(target)
        for strike in image_strikes:validate_image(strike)
        if puppet:
            current=_puppet(owner,e,ctx)
            if(current['actor'],current['revision'],tuple(current['position']))!=(puppet['actor'],puppet['revision'],tuple(puppet['position'])):
                raise ValueError('Actual owned Baoyu puppet pose changed before Store')
    except ValueError as error:
        owner.emit('career_tangmen_owned_source_rejected',reason=str(error),store_unchanged=True,policy=POLICY);s.cancel();return []
    try:
        if ctx['private']:owner._commit(commit.store)
        else:owner.store._commit(commit.store);owner.mall._restore()
    except OSError:
        # Actions保留原边界重试，失败时须保留历史捕获的原job。
        if boundary is not None:raise
        job['attempts']+=1;job['retry_at']=e.clock()+.3
        return []
    result=install_phase(commit);install_image(commit,image_strikes);owner.c.active[1].bag.effect_handler.powers.update(result['changes'])
    if ctx['private']:
        if quotes:
            from native_dungeon_units import install_hits
            tails.extend(install_hits(owner,quotes,derived=result['quotes'],effects=commit.action))
            for q in quotes:
                plan=q['damage_plan']
                owner.emit('dungeon_player_hit',instance=owner.instance,stage=owner.index+1,spell=root,
                    resolved=plan['resolved_spell'],damage=plan['damage'],hp=tuple(plan['new_hp']),policy=POLICY)
    else:
        cast=owner.casts[(root,src.flow)]
        owner._install_hit(result['world'],[*quotes,*result['quotes']],(root,src.flow),dict(cast,entry_controller=id(e)),dict(skill_id=root))
    # A transferred Qisha pair consumes one original semantic slot only once.
    if l['mode']=='puppet_only':
        semantic=st.get('semantic_ordinal',job['ordinal'])
        s.done.update(i for i,v in enumerate(src.stages,1)if v.get('semantic_ordinal',i)==semantic)
        hold=st['hold']if root in fusion.ROOTS else .6
    else:s.done.add(job['ordinal']);hold=st['hold']
    s.pending=None;s.issued[raw]=dict(done=True);s.next_at=action_now(e)+hold
    if s.matches_pending():e.pending['next_at']=s.next_at
    owner.emit('career_tangmen_owned_phase_committed',root=root,source_flow=src.flow,source_generation=src.generation,
        current_generation=e.generation,ordinal=job['ordinal'],source='puppet'if puppet else'owner',
        actual_targets=[t.actor for t in targets],damage=sum(q['damage_plan']['damage']for q in quotes),policy=POLICY)
    feedback=append_damage_feedback(raw,damages,caster=e.actor,skill_id=root,request_flow=job['wire_flow'])if damages else raw
    if damages:
        from npc_terrain import show_native_damage_if_missing
        show_native_damage_if_missing(owner.terrain,ctx['scope'],feedback)
    powers=[build_unit_powers(e.actor,powers=result['changes'])]if result['changes']else[]
    packets=[feedback,*tails,*result['packets'],*powers]
    if boundary is not None:
        from native_tangmen_boundary import complete,channel_state
        before,action=boundary
        s.last_completion=complete('channel-hit',owner,s,before,commit,
            (receipt,raw,job['ordinal'],id(src),s.epoch,channel_state(s)),action=action)
    return packets
