"""Owned, finite original-NPC assassination adapter; no global neutral hostility.

Parent installs this on Identity and routes exclusive target casts/feedback.
Offline quota/hour/reward/composition policy is explicitly named in rules.
No process access, native invocation or service-NPC impersonation occurs here.
"""
import copy,hashlib,math,time,uuid
import identity_assassination as rules
import identity_assassination_protocol as wire
from identity_assassination_catalog import catalog
from native_identity_contracts import Contracts
from native_world_mob_runtime import actor_id
from npc_protocol import build_npc_leave
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure
from native_purchase_store import PurchaseError
from world_mob_combat import request_target,WorldCombatRejected
from static.world_mobs.world_mob_packets import accepted_identity
from native_system_chat import build_system_chat

REQUESTS=wire.REQUESTS
ERROR=-120008
ASSASSIN_SKILLS=frozenset((2115001,2116001,2117001,2119101,2119111,2119001))

class Assassination:
    def __init__(self,host,*,terrain=None,monotonic=time.monotonic):
        self.h=host;self.c=host.c;self.mono=monotonic
        self.terrain=terrain or getattr(getattr(self.c,'world_mobs',None),'terrain',None)
        self.pending=None;self.session=uuid.uuid4().hex;self.plan=None;self.cast_requests={}
        self.member_notice=1
        self.combat=Contracts.create_encounter_runtime(self)
    @property
    def state(self):return rules.validate_state(self.h.state['activities'].get('assassination',rules.initial_state()))
    def _identity(self,state):
        rules.validate_state(state);out=copy.deepcopy(self.h.state);out['activities']['assassination']=copy.deepcopy(state);return out
    def _save(self,state):
        proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(state)
        self.h.mall.store._commit(proposed);self.h.mall._restore()
    def _has_identity(self):
        return any(r['identity_id']==10 and r['identity_state']==2 for r in self.h.state['core']['identities'])
    def _public(self):
        self.h._ready()
        if not self._has_identity():raise ValueError('原杀手身份未选择')
        if self.c.instance_id or self.h.mall.store.state.travel.get('instance'):raise ValueError('暗杀仅限公共地图')
        if self.h.mall.store.state.powers[0][0]<=0:raise ValueError('角色死亡，暗杀终止')
        if self.terrain is None:raise ValueError('暗杀需要实际原地图导航数据')
        sample=self.terrain.player_sample(self.c.npcs.scene,self.h.mall.actor,self.c.travel.location['map_id'])
        if not sample:raise ValueError('暗杀需要当前原客户端位置')
        return sample
    def _scope(self):
        self._public()
        return dict(owner=self.h.mall.actor,scene=self.c.npcs.scene,map_id=self.c.travel.location['map_id'])
    def _same(self,job):
        try:scope=self._scope()
        except ValueError:return False
        return all(job.get(k)==v for k,v in scope.items())
    def _broker(self,rid):
        if type(rid)is not int or not rid:raise ValueError('需要真实交互中的暗杀发布NPC')
        self._public();point=self.c.npcs.interaction_point(rid)
        if not point:raise ValueError('暗杀发布NPC不在原交互距离内')
        # The third native request RID comes from current interaction manager.
        # Caller may further require an audited broker template. A source NPC
        # must expose the original assassination service (not any vendor).
        from identity_assassination_services import broker_template
        verify=getattr(self.c,'identity_assassination_broker',None)
        if not broker_template(point.get('template_id'))or (callable(verify)and verify(rid,copy.deepcopy(point))is not True):
            raise ValueError('尚未验证此原NPC的暗杀发布服务')
        return point
    def _row(self,a):
        t=catalog().task(a['task_id'])['targets'][a['target_index']];p=t['point']
        terms=rules.terms(a['task_id'],a['level'],a.get('member_multiple',1))
        return dict(serial=a['serial'],object_rid=a['target_rid'],object_map=a['map_id'],
            map_x=int(float(p['PosX'])),map_y=int(float(p['PosY'])),map_index=0,object_map_rid=0,
            object_level=a['level'],online=1,reward_money=sum(terms['wallet_grants'].values()),
            left_secs=max(0,a['expires']-int(self.h.clock())))
    def _sync(self):
        a=self.state['active'];out=[wire.accepted_sync([self._row(a)]if a else[])]
        if a:
            t=catalog().task(a['task_id'])['targets'][a['target_index']];p=t['point']
            out.append(wire.target_positions([dict(serial=a['serial'],target_rid=a['target_rid'],
                x=int(float(p['PosX'])),y=int(float(p['PosY'])),z=int(float(p['PosZ'])),layer=int(p.get('AlignedLayer',0)))]))
        else:out.append(wire.target_positions([]))
        return out
    def initial(self):
        a=self.state['active']
        if a and a['session']!=self.session:return self._terminate('restart')+self._sync()
        return self._sync()
    def _commit(self,state,op,command,inner,*,materials=(),grants=(),wallet=None,response=()):
        return self.h._commit(op,command,inner,self.h._plan(self._identity(state),
            template_costs=list(materials),grants=list(grants),wallet_grants=wallet or{},response=list(response)))
    def _list(self,command):
        scope=self._scope();size=command['size'];start=command['start']
        if not 0<=start<=10000 or not 1<=size<=wire.MAX_PAGE:raise ValueError('暗杀列表分页无效')
        # Retained request filter1 is U8 union. Other unknown filters/order keys
        # cannot silently be ignored and return a fabricated matching list.
        if any(r['type']!=1 or r['value']not in(0,1)for r in command['filters']):raise ValueError('原暗杀筛选尚未恢复')
        rows=rules.offers(self.state,scope['owner'],self.h.role['level'],scope['map_id'],int(self.h.clock()))
        # Original ordering semantics are not recovered. Deterministic original
        # resource order is a local roster policy, never a forged player offer.
        entries=[]
        for o in rows:
            t=o['task'];terms=rules.terms(t['task_id'],self.h.role['level'],self.c.membership.maximum_multiple())
            rid=actor_id(scope['scene'],scope['map_id'],f"asn-offer:{o['serial']}",1)
            entries.append(dict(serial=o['serial'],object_rid=rid,object_level=self.h.role['level'],
                object_name=t['original']['Target_name'],online=1,object_map=scope['map_id'],failure_count=0,
                reward_money=sum(terms['wallet_grants'].values()),fee=0,due_date=int(self.h.clock())+int(t['original']['Last_time'])*3600,
                is_open=1,is_mine=0,status=0,next_accept=0))
        if command['descending']==0:entries.reverse()
        packets=[wire.reward_list(start,len(entries),entries[start:start+size]),*self._sync()]
        multiple=self.c.membership.maximum_multiple()
        if multiple!=self.member_notice:
            packets.append(build_system_chat('本地会员暗杀倍率：'+str(multiple)+'倍，接单材料和完成奖励均按此倍率结算。',server_time=int(self.h.clock())))
            self.member_notice=multiple
        return packets
    def _prepare(self,command,inner):
        scope=self._scope();self._broker(command['npc_rid'])
        if command['fee']!=0:raise ValueError('原NPC暗杀所有等级段费用为0，不能使用客户端自报费用')
        if self.pending:
            if self.pending['inner']==inner:return []
            raise ValueError('暗杀原地图点验证中')
        s=self.state
        if s['active']:raise ValueError('已有暗杀目标')
        offer=rules.find_offer(s,scope['owner'],self.h.role['level'],scope['map_id'],command['serial'],int(self.h.clock()))
        token=uuid.uuid4().hex;targets=offer['task']['targets']
        index=int.from_bytes(hashlib.sha256(token.encode()).digest()[:4],'big')%len(targets);t=targets[index];p=t['point']
        point=dict(key='target',x=int(float(p['PosX'])),y=int(float(p['PosY'])),layer=int(p.get('AlignedLayer',0)))
        rid=actor_id(scope['scene'],scope['map_id'],f"asn-offer:{command['serial']}",1)
        definition=rules.compose(t['template_id'],self.h.role['level'])
        # Verify original template policies before debit/spawn. No synthetic item.
        multiple=self.c.membership.maximum_multiple()
        terms=rules.terms(offer['task']['task_id'],self.h.role['level'],multiple)
        for r in(*terms['template_costs'],*terms['grants']):
            if r['template_id']not in self.h.mall.store.policies:raise ValueError('原暗杀物品模板未恢复')
        sample=self._public();job=dict(scope,token=token,command=copy.deepcopy(command),inner=inner,target_index=index,
            target_rid=rid,point=point,definition=definition,level=self.h.role['level'],deadline=self.mono()+15,member_multiple=multiple)
        job['terrain_token']=self.terrain.request(scope['scene'],scope['owner'],scope['map_id'],[point],sample['position'][2])
        if not job['terrain_token']:raise ValueError('暗杀原地图点验证不可用，未扣令牌')
        self.pending=job;return []
    def _build(self,job,answer):
        self._broker(job['command']['npc_rid'])
        if not self._same(job)or self.h.role['level']!=job['level']:raise ValueError('暗杀验证期间角色场景改变')
        rows=answer.get('points',[])
        if answer.get('scene')!=job['scene']or len(rows)!=1 or rows[0].get('key')!='target' or rows[0].get('ok')is not True:
            raise ValueError('暗杀原地图点验证失败，未扣令牌')
        ground=rows[0]
        if type(ground.get('wire_z'))is not int or type(ground.get('physical_z'))not in(int,float)or not math.isfinite(ground['physical_z']):
            raise ValueError('暗杀原地图高度不可信')
        command=job['command'];now=int(self.h.clock())
        q=rules.quote_accept(self.state,owner=job['owner'],level=job['level'],map_id=job['map_id'],scene=job['scene'],
            serial=command['serial'],now=now,token=job['token'],target_index=job['target_index'],target_rid=job['target_rid'],session=self.session,member_multiple=job['member_multiple'])
        plan=Contracts.prepare_treasure_encounters(scene=job['scene'],map_id=job['map_id'],owner=job['owner'],encounter_id=job['token'],
            rows=[dict(job['point'],definition=job['definition'])],heights={'target':ground})
        # Helper generated encounter RID is replaceable before any packet/commit;
        # preflight again with original actor key which equals the listing RID.
        row=plan['rows'][0];row['actor']=job['target_rid']
        from npc_protocol import NpcSpawn
        from static.world_mobs.world_mob_packets import spawn_feedback
        d=row['definition'];p=row['point'];plan['packets']=spawn_feedback(NpcSpawn(job['target_rid'],d['npc_id'],p['x'],p['y'],ground['wire_z'],
            layer=p['layer'],name=d['name'],level=d['level'],hp=(d['hp'],)*2,camp=d['camp'],nature=d['nature']),dingli=(int(d['attributes'].get('nMAX_DINGLI',0)),)*2)
        active=q['state_after']['active'];result=self._commit(q['state_after'],'assassination_accept',command,job['inner'],
            materials=q['template_costs'],response=[wire.result(0x4851,command['serial']),wire.accepted_add(self._row(active))])
        self._install(plan);self.plan=plan
        self.h.emit('identity_assassination_accepted',policy=rules.POLICY,composition=rules.COMPOSITION,official_formula_recovered=False,
            serial=active['serial'],target=active['target_rid'],template=active['template_id'],original_task=active['task_id'])
        return result+self.combat.atomic(self.combat.poll_replies)+self._sync()
    def _install(self,plan):
        # Deliberately avoid activate_treasure_encounters: it sets camp hostility.
        c=self.combat;c.reset();c.scene=plan['scene'];c.map_id=plan['map_id'];c.resource={'kind':'owned-original-assassination'}
        c.state=dict(map_id=c.map_id,scene=c.scene,owner=plan['owner'],mobs={},receipts=[],deaths=[])
        for r in plan['rows']:
            key=r['key'];d=r['definition'];p=r['point']
            c.entries[key]=dict(point_id=key,generation=1,actor=r['actor'],hp=(d['hp'],)*2,dingli=(int(d['attributes'].get('nMAX_DINGLI',0)),)*2,
                alive=True,dead_at=None,respawn_at=None)
            c.points[key]=dict(p,point_id=r['index'],template_id=d['npc_id'],definition_key=key,heading_radians=0.,respawn_seconds=None)
            c.definitions[key]=dict(d,native_verified=True,original_definition={'attributes':d['attributes']})
            c.heights[key]=r['ground']
    def _persist_combat(self,c):
        s=self.state;a=s['active']
        if not a or a['session']!=self.session or not self._same(a)or int(self.h.clock())>=a['expires']:raise ValueError('暗杀战斗作用域失效或已到期')
        for m in c.state['mobs'].values():
            if m['actor']!=a['target_rid']or m['generation']!=a['generation']:raise ValueError('非本次暗杀目标')
            if not a['mode']and (list(m['hp'])!=a['hp']or not m['alive']):raise ValueError('未进入原暗杀模式不能结算命中')
            a['hp']=list(m['hp']);a['dingli']=list(m['dingli'])
            if not m['alive']:
                if m['hp'][0]!=0:raise ValueError('暗杀死亡缺少0HP')
                a['death_receipt']=f"{a['scene']}:{a['target_rid']}:{a['generation']}"
        a['cast_receipts']=list(c.state['receipts'])[-512:];rules.validate_state(s)
        proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(s)
        if c.staged_mp is not None:proposed.powers[1]=c.staged_mp
        self.h.mall.store._commit(proposed);self.h.mall._restore()
    def _begin(self,command,inner):
        self._public();s=self.state;a=s['active']
        if not a or command['target_rid']!=a['target_rid']or not self._same(a)or int(self.h.clock())>=a['expires']:
            raise ValueError('暗杀目标不属于当前有效悬赏')
        if a['target_rid']not in self.combat.state.get('mobs',{}):raise ValueError('先接近原地点的暗杀目标')
        sample=self._public();target=self.combat.state['mobs'][a['target_rid']]['physical_position']
        if sample['position'][3]!=target[3]or sum((sample['physical_position'][i]-target[i])**2 for i in range(3))>1200**2:
            raise ValueError('暗杀目标距离过远')
        active={r['skill_id']for r in getattr(self.c,'profile',{}).get('_identity_active_skills',())}
        if 2115001 not in active:raise ValueError('未学习原龙鳞刺天赋')
        if a['mode']:return [wire.result(0x4853,a['target_rid']),*self._sync()]
        a['mode']=True
        return self._commit(s,'assassination_begin',command,inner,response=[wire.result(0x4853,a['target_rid'])])
    def _terminate(self,outcome,*,command=None,inner=None):
        self.pending=None;s=self.state;a=s['active'];leaves=[build_npc_leave(r)for r in sorted(self.combat.visible)]
        if not a:self.combat.reset();self.plan=None;return leaves
        q=rules.finish(s,int(self.h.clock()),outcome);success=outcome=='success'
        responses=[wire.fight_finish(q['serial'],1 if success else 0),wire.removed(q['serial'],0),wire.accepted_sync([]),wire.target_positions([])]
        if command is not None:responses.insert(0,wire.result(0x4852,q['serial']))
        cmd=command or dict(token=a['token'],outcome=outcome)
        raw=inner if inner is not None else f"{a['token']}:{outcome}".encode()
        result=self._commit(q['state_after'],'assassination_'+outcome,cmd,raw,grants=q['grants'],wallet=q['wallet_grants'],response=responses)
        self.combat.reset();self.plan=None
        self.h.emit('identity_assassination_finished',token=a['token'],serial=a['serial'],outcome=outcome,policy=rules.POLICY)
        return result+leaves
    def poll_replies(self):
        packets=[]
        if self.pending:
            j=self.pending
            if not self._same(j)or self.mono()>j['deadline']:
                self.pending=None;return [wire.failure(j['command'],ERROR)]
            answer=self.terrain.take(j['terrain_token'])
            if answer is not None:
                self.pending=None
                try:packets+=self._build(j,answer)
                except ValueError as error:
                    self.h.emit('identity_assassination_rejected',action='preflight',reason=str(error));packets.append(wire.failure(j['command'],ERROR))
        a=self.state['active']
        if not a:return packets
        if a['session']!=self.session or not self._same(a):return packets+self._terminate('context_lost')
        if int(self.h.clock())>=a['expires']:return packets+self._terminate('expired')
        if a['death_receipt']:return packets+self._terminate('success')
        return packets+self.combat.atomic(self.combat.poll_replies)
    def close(self):
        try:return self._terminate('context_lost')
        except PurchaseError:
            try:self.h.mall.store.assert_current_save()
            except PurchaseError:
                leaves=[build_npc_leave(r)for r in sorted(self.combat.visible)]
                self.pending=None;self.combat.reset();self.plan=None
                return leaves
            raise
    def allows_activity_skill(self,skill,target):
        a=self.state['active']
        learned={r['skill_id']for r in getattr(self.c,'profile',{}).get('_identity_active_skills',())}
        return bool(skill in ASSASSIN_SKILLS and skill in learned and a and a['mode']and self._same(a)
            and target==a['target_rid']and not a['death_receipt'])
    def owns_request(self,mid,inner):
        if mid!=0x172 or not self.combat.active():return False
        try:
            req=decode_cast_request(inner)
            try:target=request_target(req)
            except WorldCombatRejected:target=0
            if target:return target==self.state['active'].get('target_rid')
            from native_career_bianfu_request import owns_canonical_recast
            return owns_canonical_recast(self.combat,inner,req)
        except (ValueError,WorldCombatRejected):return False
    def preflight(self,mid,inner):
        if not self.owns_request(mid,inner):return None
        r=decode_cast_request(inner);key=(r['spell_id'],r['request_flow']);a=self.state['active']
        if not a['mode']or not self._same(a)or int(self.h.clock())>=a['expires']:return [build_cast_failure(*key)]
        if r['spell_id']in ASSASSIN_SKILLS:
            # 2115001 uses DoPercentDamage+DoIdentityDamage; 4853 exposes the
            # separate hidden2117001 UI action. Never substitute ordinary flat
            # attack arithmetic for those unrecovered activity-specific effects.
            self.h.emit('identity_assassination_skill_rejected',skill=r['spell_id'],reason='original activity effect handler not yet recovered')
            return [build_cast_failure(*key)]
        digest=hashlib.sha256(inner).hexdigest()
        if key in self.cast_requests and (self.cast_requests[key]!=digest or key not in self.combat.casts):return []
        result=self.combat.preflight(mid,inner)
        if result is None:
            self.cast_requests[key]=digest
            while len(self.cast_requests)>4096:del self.cast_requests[next(iter(self.cast_requests))]
        return result
    def accepted(self,packets):
        a=self.state['active']
        if not a:return []
        if a['session']!=self.session or not self._same(a):return self._terminate('context_lost')
        if int(self.h.clock())>=a['expires']:return self._terminate('expired')
        if not a['mode']:return []
        return self.combat.atomic(self.combat.accepted,packets)
    def owns_feedback(self,packet):
        if int.from_bytes(packet[4:8],'big')!=0x15f:return False
        try:r=accepted_identity(packet)
        except ValueError:return False
        return r['caster']==self.h.mall.actor and any(k[1]==r['request_flow']for k in self.combat.casts)
    def handle_request(self,mid,inner):
        if mid not in REQUESTS:return None
        command=None
        try:
            command=wire.decode_request(mid,inner,self.h.mall.actor)
            if command['action']in('asn_list','asn_mine_list'):
                self.h.mall.store.assert_current_save()
            if command['action']=='asn_list':return self._list(command)
            if command['action']=='asn_mine_list':return [wire.mine_list_empty(),*self._sync()]
            if command['action']=='asn_post':raise ValueError('离线NPC暗杀不提供玩家悬赏发布')
            if command['action']=='asn_accept':
                previous=self.h.tx.previous('assassination_accept',command,inner)
                if previous is not None:return [p for p in previous if int.from_bytes(p[4:8],'big')==0x4851]+self._sync()
                return self._prepare(command,inner)
            if command['action']=='asn_begin':return self._begin(command,inner)
            if command['action']=='asn_giveup':
                previous=self.h.tx.previous('assassination_giveup',command,inner)
                if previous is not None:
                    # Old finish/remove notifications reset the native mode;
                    # replay only the ACK and current authoritative tracking.
                    return [p for p in previous if int.from_bytes(p[4:8],'big')==0x4852]+self._sync()
                a=self.state['active']
                if not a or a['serial']!=command['serial']:raise ValueError('无此暗杀悬赏')
                return self._terminate('giveup',command=command,inner=inner)
        except ValueError as error:
            self.h.emit('identity_assassination_rejected',action=command.get('action')if command else'parse',reason=str(error))
            if command and command['action']not in('asn_list','asn_mine_list'):return [wire.failure(command,ERROR)]
            # Queries carry no original scalar error field. Return authoritative
            # empty page (not success ACK to a charged operation), log rejection.
            return [wire.reward_list(0,0,[])]
