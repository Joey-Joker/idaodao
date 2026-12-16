"""After-Store lifecycle adapter, using the *existing* CareerPuppet binding.

No game,Store,socket or RPM access occurs here. prepare never calls the old
on_ground_sample (which mutates created/emits too early). Native DA3/type9
bytes reuse native_puppet_protocol. Raw2 is not renamed a native placed enum.
Default strict mode needs a registered real pose reader. Optional LOCAL
authoritative_native_sync needs a successful bound transport receipt before
its server-owned position/mode becomes usable. Native physics ACK is not
claimed by that policy. Yihua/sister purpose/model gaps remain unexecuted.
"""
from __future__ import annotations
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,re
from native_puppet_protocol import PuppetState,build_puppet_sync
from native_zhenwu_shadow import CareerPuppet
from native_movement_state import MovementState

NAMESPACE='career_puppet_owner'
STRICT='strict_native_observation';LOCAL='local_authoritative_native_sync'
CAREERS={4:'AC_TANGMEN',9:'AC_YIHUA',11:'AC_XUEYI'}
GENDERS={0:'E_GENDER_MALE',1:'E_GENDER_FMALE',2:'E_GENDER_LOLI'}
SOURCE=Path(__file__).resolve().parent/'static/careers/QSPuppetConfig_1.xml'
def _blob(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def _sha(v):return hashlib.sha256(v.encode('utf8')if isinstance(v,str)else v).hexdigest()
def _int(v,label,minimum=0):
    if type(v)is not int or v<minimum:raise ValueError('Puppet owner '+label+' unavailable')
    return v
def _time(v):
    if type(v)not in(int,float)or not math.isfinite(v):raise ValueError('Puppet owner finite clock required')
    return v
def _pos(v):
    if type(v)not in(list,tuple)or len(v)!=4 or any(type(n)is not int or not -2**31<=n<2**31 for n in v[:3])or type(v[3])is not int or not 0<=v[3]<=255:
        raise ValueError('Puppet native signed32 XYZ/byte layer required')
    return list(v)
def _dist(a,b):
    a=_pos(a);b=_pos(b);return math.dist(a[:3],b[:3])if a[3]==b[3]else math.inf
def _branch(state,career):return state.get(NAMESPACE,{}).get(str(career),{})
def _context_evidence(context):
    out={k:copy.deepcopy(context.get(k))for k in('scope','now','position','ground','event_id','actions','transport','old_scene_released_owner_verified')}
    m=context.get('movement')
    if m is not None:
        if type(m)is not MovementState:raise ValueError('Only actual MovementState evidence supported')
        out['movement']=dict(actor=m.actor,position=m.position,sampled=m.sampled,path_id=m.path_id)
    r=context.get('pose_receipt')
    if r is not None:
        if type(r)is not FixedPoseReceipt:raise ValueError('Fixed reader receipt required')
        out['pose_receipt']=[r.owner_token,r.reader_token,r.payload]
    return _blob(out)

@lru_cache(maxsize=1)
def resource_catalog():
    raw=SOURCE.read_bytes();text=raw.decode('utf8');rows={}
    # Original XML contains [XlsProp] attributes,which are not XML syntax.
    # Read only fixed row start attributes,not evaluate/repair the source.
    for tag in re.findall(r'<m_vecQSPuppetConfig\s+[^>]+>',text):
        a=dict(re.findall(r'([A-Za-z_][A-Za-z_0-9]*)="([^"]*)"',tag))
        if 'mID'in a:
            rid=int(a['mID'])
            if rid in rows:raise ValueError('Duplicate original puppet config')
            rows[rid]=a
    if len(rows)!=198:raise ValueError('Original198 puppet config source changed')
    return dict(source=str(SOURCE),sha256=_sha(raw),rows=rows)
def config_candidates(career,gender):
    if career not in CAREERS or gender not in GENDERS:raise ValueError('Unsupported puppet source career/gender')
    source=resource_catalog();rows=[]
    for rid,a in source['rows'].items():
        if a.get('m_eMasterType')=='PMT_PLAYER'and a.get('m_eMasterCareer')==CAREERS[career]and a.get('m_eMasterSex')==GENDERS[gender]:
            rows.append(dict(config=rid,index=int(a['m_nConfigIdx']),npc=int(a['m_nNpcID']),avatar_type=a.get('m_eAvatarType'),
                return_distance=int(a['m_nPuppetReturnDistance']),return_skill=int(a['m_nPuppetReturnSkillID']),
                purpose_binding_verified=career==4 and int(a['m_nConfigIdx'])==0))
    return dict(source_sha256=source['sha256'],career=career,gender=gender,candidates=rows,
        purpose_boundary='Tangmen index0 existing CareerPuppet proven;Yihua indices not bound to Dayin/Jieyu merely by rows;no AC_XUEYI config rows')

@dataclass(frozen=True)
class FixedPoseReceipt:
    owner_token:int
    reader_token:int
    payload:str

@dataclass(frozen=True)
class PuppetPlan:
    owner_token:int
    binding:tuple
    expected_created:bool|None
    created_after:bool|None
    scope:tuple
    before:str
    after:str
    plan_id:str
    context_evidence:str
    packets:tuple
    events_blob:str
    def proposed_state(self,state):
        career=json.loads(self.after)['career']
        if _blob(_branch(state,career))!=self.before:raise ValueError('Puppet Store proposal stale')
        out=copy.deepcopy(state);out.setdefault(NAMESPACE,{})[str(career)]=json.loads(self.after);return out
    @property
    def events(self):return json.loads(self.events_blob)
    @property
    def requests(self):return copy.deepcopy(json.loads(self.after).get('requests',[]))
    def validate(self,owner,state,context):
        if id(owner)!=self.owner_token or owner.scope!=self.scope or owner._binding()!=self.binding:raise ValueError('Puppet actual binding/scope changed')
        if owner._created()!=self.expected_created:raise ValueError('Puppet existing created state changed')
        if owner._ledger!=self.before or _blob(_branch(state,owner.career))!=self.before:raise ValueError('Puppet lifecycle CAS changed')
        if _context_evidence(context)!=self.context_evidence:raise ValueError('Puppet ground/movement/source receipt changed')
        return True

class CareerPuppetOwner:
    """One selected character/scene/connection;caller owns Store and sendall.

    Wiring:prepare -> plan.validate -> Store.commit(plan.proposed_state) ->
    install_committed -> send returned packets -> prepare('transport',receipt).
    Each arrow is sequential. Failed Store means no install/no packets/no emit.
    transport receipt must be made *after* actual successful sendall. These
    methods never fabricate a socket success or native observation themselves.
    """
    def __init__(self,role,scope,shadow=None,*,state=None,connection_id,position_policy=STRICT,fixed_pose_reader=None,reader_source=None):
        self.owner=_int(role.get('actor_id'),'selected actor',1);self.career=role.get('career');self.scope=tuple(scope)
        if self.career not in CAREERS or len(self.scope)!=4 or self.scope[0]!=self.owner:raise ValueError('Puppet selected role/scope')
        if not isinstance(connection_id,str)or not connection_id:raise ValueError('Bound original connection token required')
        if position_policy not in(STRICT,LOCAL):raise ValueError('Explicit puppet position policy')
        self.connection_id=connection_id;self.policy=position_policy
        model=bytes.fromhex(role.get('model',''))
        if len(model)<4:raise ValueError('Actual role gender prefix required')
        self.gender=int.from_bytes(model[:4],'big');self.candidates=config_candidates(self.career,self.gender)
        self.shadow=shadow
        if self.career==4:
            if type(shadow)is not CareerPuppet or shadow.career!=4 or shadow.owner!=self.owner:raise ValueError('Actual existing Tangmen CareerPuppet required')
            rows=[r for r in self.candidates['candidates']if r['index']==0 and r['config']==shadow.config]
            if len(rows)!=1:raise ValueError('Actual Tangmen config not original matching gender/index0')
            if type(shadow.actor)is not int or shadow.actor>>48!=0x1f or shadow.actor==self.owner:raise ValueError('Existing actual ET_PUPPET RID required')
            self.config_row=rows[0]
        elif shadow is not None:raise ValueError('Do not repurpose Tangmen/Zhenwu object for image/sister')
        self._ledger=_blob(_branch(state or{},self.career));self._commits=set()
        self._reader=fixed_pose_reader;self._reader_source=reader_source
        if fixed_pose_reader is not None and(not callable(fixed_pose_reader)or not isinstance(reader_source,str)or not reader_source):raise ValueError('Fixed pose reader/source qualification required')
        self._static_binding=self._binding()
    def _created(self):
        if self.shadow is None:return None
        if type(self.shadow.created)is not bool:raise ValueError('Actual CareerPuppet.created bool changed')
        return self.shadow.created
    def _binding(self):
        return (self.owner,self.career,self.connection_id,id(self.shadow),getattr(self.shadow,'owner',None),getattr(self.shadow,'actor',None),getattr(self.shadow,'config',None),getattr(self.shadow,'career',None))
    def _base(self,state,context,allow_old_scope=False):
        if self._binding()!=self._static_binding:raise ValueError('Actual puppet object was replaced/rebound')
        if tuple(context.get('scope',()))!=self.scope:raise ValueError('Puppet request foreign scene/instance')
        now=_time(context.get('now'));branch=_blob(_branch(state,self.career))
        if branch!=self._ledger:raise ValueError('Puppet lifecycle Store CAS stale')
        data=json.loads(branch)if branch!='{}'else dict(career=self.career,owner=self.owner,scope=self.scope,revision=0,requests=[],once=[],entity=None,pending=None)
        if(data['owner']!=self.owner or tuple(data['scope'])!=self.scope and not allow_old_scope):raise ValueError('Puppet ledger foreign scope')
        if now<data.get('last_clock',now):raise ValueError('Puppet owner clock regressed;explicit resync required')
        return now,data
    def read_fixed_pose(self):
        """Read-only hook,outside pure prepare. Never invents reader/RPM offsets."""
        if self.career!=4 or self._reader is None:raise ValueError('No bound actual native puppet pose reader')
        row=self._reader()
        if type(row)is not dict:raise ValueError('Actual fixed reader must return a record')
        return FixedPoseReceipt(id(self),id(self._reader),_blob(row))
    def _ground(self,context,destination):
        ground=context.get('ground')
        if type(ground)is not dict or ground.get('verified')is not True or tuple(ground.get('scope',()))!=self.scope or ground.get('owner')!=self.owner:
            raise ValueError('Actual scoped ground/path owner receipt required')
        if _pos(ground.get('position'))!=destination or not isinstance(ground.get('source'),str)or not ground['source'] or type(ground.get('version'))not in(int,str):
            raise ValueError('Ground receipt destination/source mismatch')
        return ground['source']
    def _wire(self,position,raw=2):
        return build_puppet_sync(self.owner,[PuppetState(self.shadow.actor,self.owner,self.shadow.config,raw,0,0,*position)])
    def _issue(self,data,context,now,position,desired,packets,events,*,raw=2,reason):
        if self.career!=4:raise ValueError('No original purpose-bound native owner for this career')
        if data['pending']:raise ValueError('Prior native puppet sync still awaiting delivery/observation')
        if raw!=0:self._ground(context,position)
        packet=self._wire(position,raw);data['revision']+=1
        token=str(context.get('event_id',''))
        if not token:raise ValueError('Original owner event id required')
        data['pending']=dict(token=token,position=position,desired=desired,raw=raw,packet_sha256=_sha(packet),issued_at=now,
            expires=now+5,reason=reason,transport_delivered=False)
        packets.append(packet);events.append(dict(event='career_puppet_sync_prepared',reason=reason,actor=self.shadow.actor,
            revision=data['revision'],packet_sha256=_sha(packet),position_policy=self.policy,not_yet_delivered=True))
    def _entity(self,data,position,mode,now,origin,ground,arrived):
        old=data['entity'];new=dict(actor=self.shadow.actor,owner=self.owner,scope=self.scope,config=self.shadow.config,
            position=position,mode=mode,raw_native_state=0 if mode=='missing'else 2,pose_at=now,pose_origin=origin,
            ground_verified=ground,arrived=arrived,semantic_origin='local lifecycle state,not a recovered raw state enum')
        if old is None or any(old.get(k)!=new.get(k)for k in('position','mode','actor','raw_native_state')):data['revision']+=1
        data['entity']=new
    def _unexecuted(self,data,action,now,context):
        source_cast=dict(root=action.get('source_root',context.get('root')),flow=context.get('flow'),generation=context.get('generation'),event_id=context['event_id'])
        token=_sha(_blob([source_cast,action]));old=next((r for r in data['requests']if r['token']==token and r['state']=='awaiting_original_owner'),None)
        if old:return
        data['requests'].append(dict(token=token,action=copy.deepcopy(action),state='awaiting_original_owner',executed=False,
            source_scope=self.scope,source_actor=self.owner,source_cast=source_cast,requested_at=now,expires=now+min(86400,max(1,action.get('seconds',5))),
            missing='Native image purpose/creation/combo binding'if self.career==9 else'Original sister actor/model/HP transaction owner'if self.career==11 else'Original skill/cosmetic/motion owner'))
        data['requests']=data['requests'][-64:]
    def prepare(self,event,state,context):
        """Pure:initialize/resync_existing/actions/transport/observe/owner_ground/tick/remove/reset_scene."""
        now,data=self._base(state,context,allow_old_scope=event=='reset_scene');before=self._ledger;packets=[];events=[];created_after=self._created()
        eid=context.get('event_id')
        if not isinstance(eid,str)or not eid:raise ValueError('Owned lifecycle event_id required')
        token=event+':'+eid
        if token not in data['once']:
            if event=='reset_scene':
                if context.get('old_scene_released_owner_verified')is not True:raise ValueError('Actual old world/scene release owner proof required')
                if self.career==4 and self.shadow.created:raise ValueError('New scene must supply actual fresh uncreated CareerPuppet')
                rev=data['revision']+1;data=dict(career=self.career,owner=self.owner,scope=self.scope,revision=rev,requests=[],once=[],entity=None,pending=None)
                events.append(dict(event='career_puppet_scene_rebased',old_native_objects_released_by_actual_world_owner=True))
            elif event in('initialize','resync_existing'):
                if self.career!=4:raise ValueError('Initialize only original Tangmen owner')
                if event=='initialize'and self.shadow.created:raise ValueError('Initialize only existing uncreated Tangmen owner')
                if event=='resync_existing'and(self.policy!=LOCAL or not self.shadow.created):raise ValueError('Explicit LOCAL resync only existing created Tangmen binding;STRICT must read actual pose')
                movement=context.get('movement')
                if type(movement)is not MovementState or movement.actor!=self.owner or movement.sampled is not True:raise ValueError('Actual owned MovementState ground sample required')
                position=_pos(movement.position);self._issue(data,context,now,position,'following',packets,events,reason='existing CareerPuppet initial native raw2'if event=='initialize'else'LOCAL explicit resync existing real binding at verified owner ground')
                created_after=True
            elif event=='displacement':
                entity=data['entity']
                if self.career!=4 or not entity or data['pending']or entity['mode']=='missing' or data.get('cosmetic_hidden'):
                    raise ValueError('Actual live Tangmen body required for dungeon displacement')
                destination=_pos(context['ground']['position'])
                self._issue(data,context,now,destination,entity['mode'],packets,events,
                    reason='LOCAL actual dungeon hit;grounded entity endpoint sync')
            elif event=='actions':
                for action in context.get('actions',[]):
                    if type(action)is not dict:raise ValueError('Lifecycle action object required')
                    feature=action.get('feature')
                    if self.career==4 and action.get('kind')=='delegate_mechanic'and feature in('puppet.place','shape.reposition'):
                        if not self.shadow.created and not data.get('cosmetic_hidden'):raise ValueError('Actual native puppet must first be initialized')
                        if action.get('puppet_actor')!=self.shadow.actor:raise ValueError('Action foreign puppet actor')
                        position=_pos(action.get('position'));owner_pos=_pos(context.get('position'))
                        if _dist(owner_pos,position)>2200:raise ValueError('Original Tangmen22m placement limit')
                        self._issue(data,context,now,position,'placed',packets,events,reason=feature)
                        created_after=True
                    elif self.career==4 and action.get('kind')=='delegate_mechanic'and feature in('puppet.display','puppet.battle_display_recall','puppet.restore'):
                        if action.get('puppet_actor')!=self.shadow.actor:raise ValueError('Display action foreign puppet actor')
                        show=True if feature=='puppet.restore'else action['show']
                        if type(show)is not bool:raise ValueError('Actual display intent must be boolean')
                        position=_pos(context['position'])
                        self._issue(data,context,now,position,'following'if show else'missing',packets,events,
                            raw=2 if show else 0,reason='LOCAL original entity lifecycle '+feature)
                        data['pending']['displayed']=show and feature=='puppet.display'
                        data['pending']['cosmetic_hidden']=not show
                        created_after=show
                    elif self.career==4 and action.get('kind')=='delegate_mechanic'and feature=='explosion.recall':
                        if not self.shadow.created:raise ValueError('Actual native puppet missing')
                        if self.policy!=LOCAL:self._unexecuted(data,action,now,context)
                        else:self._issue(data,context,now,_pos(context.get('position')),'following',packets,events,reason='LOCAL direct native position sync recall,not original return animation')
                    else:self._unexecuted(data,action,now,context)
            elif event=='transport':
                p=data['pending'];receipt=context.get('transport')
                if not p or type(receipt)is not dict:raise ValueError('No exact pending native transport receipt')
                if receipt.get('connection_id')!=self.connection_id or tuple(receipt.get('scope',()))!=self.scope or receipt.get('success')is not True or receipt.get('packet_sha256')!=p['packet_sha256']:
                    raise ValueError('Foreign/failed/wrong-packet transport acknowledgement')
                if receipt.get('pending_event')!=p['token']:raise ValueError('Transport original pending event mismatch')
                if not isinstance(receipt.get('write_id'),str)or not receipt['write_id']:raise ValueError('Actual successful sendall write receipt required')
                delivered=data.setdefault('delivered_write_ids',[])
                if receipt['write_id']in delivered:raise ValueError('Original socket write receipt already used')
                if now>=p['expires']:raise ValueError('Native sync receipt expired;resync required')
                data['delivered_write_ids']=(delivered+[receipt['write_id']])[-128:]
                p['transport_delivered']=True;p['write_id']=receipt['write_id']
                if self.policy==LOCAL or p['raw']==0:
                    self._entity(data,p['position'],p['desired'],now,'LOCAL successfully emitted authoritative native sync;not client physics ACK',p['raw']!=0,p['desired']=='placed')
                    data['pending']=None
                    data['displayed']=p.get('displayed',False);data['cosmetic_hidden']=p.get('cosmetic_hidden',False)
                events.append(dict(event='career_puppet_transport_confirmed',packet_sha256=p['packet_sha256'],write_id=receipt['write_id'],client_physics_observed=False))
            elif event=='observe':
                receipt=context.get('pose_receipt')
                if self.career!=4 or self._reader is None or type(receipt)is not FixedPoseReceipt or receipt.owner_token!=id(self)or receipt.reader_token!=id(self._reader):raise ValueError('Bound fixed actual pose reader receipt required')
                row=json.loads(receipt.payload)
                if row.get('actor')!=self.shadow.actor or row.get('owner')!=self.owner or row.get('config')!=self.shadow.config or tuple(row.get('scope',()))!=self.scope:
                    raise ValueError('Fixed reader foreign native identity/scope')
                observed=_time(row.get('observed_at'))
                if not 0<=now-observed<=1.5:raise ValueError('Fixed native pose stale/future')
                position=_pos(row.get('position'));pending=data['pending'];mode=data['entity']['mode']if data['entity']else'following'
                if row.get('raw_native_state')==0:mode='missing'
                elif row.get('raw_native_state')!=2:raise ValueError('Unrecovered native state meaning;no guessed mode mapping')
                ground=row.get('ground_verified')is True;arrived=row.get('arrival_verified')is True
                if pending:
                    if not pending['transport_delivered']:raise ValueError('Native pose cannot confirm an unsent pending sync')
                    if row['raw_native_state']!=pending['raw']:raise ValueError('Actual native pose state differs from pending wire state')
                    if row.get('pending_event')!=pending['token']or _dist(position,pending['position'])>20:raise ValueError('Actual native arrival mismatch/pending source')
                    if pending['desired']=='placed'and(not ground or not arrived):raise ValueError('Actual ground/arrival not confirmed')
                    mode=pending['desired'];data['pending']=None
                self._entity(data,position,mode,observed,self._reader_source,ground,arrived and mode=='placed')
                created_after=row['raw_native_state']!=0
            elif event=='owner_ground':
                movement=context.get('movement');e=data['entity']
                if self.career!=4 or type(movement)is not MovementState or movement.actor!=self.owner or movement.sampled is not True:raise ValueError('Actual owner ground MovementState required')
                position=_pos(movement.position)
                if e and e['mode']!='missing'and not data['pending']and _dist(position,e['position'])>self.config_row['return_distance']:
                    if self.policy==LOCAL:self._issue(data,context,now,position,'following',packets,events,reason='LOCAL authoritative sync at original return-distance threshold')
                    else:self._unexecuted(data,dict(kind='delegate_mechanic',feature='puppet.native_return',original_return_skill=self.config_row['return_skill'],new_child_permission=False),now,context)
            elif event=='remove':
                if self.career==4:
                    position=_pos(data['entity']['position'])if data['entity']else _pos(context.get('position'))
                    self._issue(data,context,now,position,'missing',packets,events,raw=0,reason='original native raw0 cleanup branch')
                    created_after=False
                else:self._unexecuted(data,dict(kind='remove_owned_entity',feature='scene.cleanup'),now,context)
            elif event=='tick':
                if data['pending']and now>=data['pending']['expires']:
                    events.append(dict(event='career_puppet_request_expired',request=data['pending']['token'],resync_required=True))
                    data['pending']=None
                    if data['entity']:data['entity']['pose_origin']='expired_native_sync;requires_fresh_pose';data['entity']['arrived']=False
                    data['revision']+=1
                for r in data['requests']:
                    if r['state']=='awaiting_original_owner'and now>=r['expires']:r['state']='expired_without_execution'
            else:raise ValueError('Unknown lifecycle event')
            data['once']=(data['once']+[token])[-128:]
        data['last_clock']=now
        after=_blob(data);pid=_sha(_blob([self.scope,event,eid,before,after]))
        return PuppetPlan(id(self),self._binding(),self._created(),created_after,self.scope,before,after,pid,_context_evidence(context),tuple(packets),_blob(events))
    def install_committed(self,plan,persisted_state,*,store_commit_id):
        """Only after successful real Store commit. Returns outbox,never sends."""
        if not isinstance(store_commit_id,str)or not store_commit_id or store_commit_id in self._commits:raise ValueError('Fresh successful Store commit receipt required')
        if type(plan)is not PuppetPlan or plan.owner_token!=id(self)or plan.binding!=self._binding()or self._ledger!=plan.before or self._created()!=plan.expected_created:
            raise ValueError('After-Store actual binding/CAS stale')
        if _blob(_branch(persisted_state,self.career))!=plan.after:raise ValueError('Store did not persist exact proposed owner state')
        # No fallible codec/IO/emit below this point.
        if self.shadow is not None:self.shadow.created=plan.created_after
        self._ledger=plan.after;self._commits.add(store_commit_id)
        return plan.packets,plan.events
    def snapshot(self,now):
        """Tangmen mechanics context view;pending never pretends arrived."""
        return snapshot_ledger(self._ledger,self.scope,self.policy,now)
    def pending_outbox(self,now):
        """Retry exact committed-but-unsent bytes;no new Store/phase/cost grant."""
        now=_time(now)
        if self._binding()!=self._static_binding:raise ValueError('Cannot retry rebound native owner')
        data=json.loads(self._ledger)
        if data and now<data.get('last_clock',now):raise ValueError('Cannot retry puppet outbox before committed clock')
        if data and tuple(data['scope'])!=self.scope:raise ValueError('Old scene outbox cannot be replayed in new scene')
        p=data.get('pending')if data else None
        if not p or p['transport_delivered']:return ()
        if now>=p['expires']:raise ValueError('Committed native outbox expired;explicit resync required')
        packet=self._wire(p['position'],p['raw'])
        if _sha(packet)!=p['packet_sha256']:raise ValueError('Committed native outbox source changed')
        return (packet,)


def snapshot_ledger(ledger,scope,policy,now):
    """原快照算式；历史读取方必须另行认证捕获ledger及绑定。"""
    now=_time(now);data=json.loads(ledger)
    if not data or not data.get('entity'):return None
    if now<data.get('last_clock',now):raise ValueError('Cannot read puppet snapshot before committed clock')
    e=data['entity'];pending=data.get('pending')
    if tuple(data['scope'])!=scope or tuple(e['scope'])!=scope:return None
    fresh=(policy==LOCAL and e['pose_origin'].startswith('LOCAL successfully emitted'))or 0<=now-e['pose_at']<=1.5
    if pending or e['pose_origin'].startswith('expired_'):fresh=False
    return dict(actor=e['actor'],owner=data['owner'],scope=scope,revision=data['revision'],revision_kind='state_transition',mode=e['mode'],
        displayed=data.get('displayed',False),cosmetic_hidden=data.get('cosmetic_hidden',False),
        position=e['position'],identity_verified=True,state_verified=True,pose_fresh=fresh,ground_verified=e['ground_verified'],arrived=e['arrived']and not bool(pending),
        raw_native_state=e['raw_native_state'],semantic_origin=e['semantic_origin'],pose_origin=e['pose_origin'],pending=copy.deepcopy(pending))
