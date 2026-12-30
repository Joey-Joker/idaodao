"""玩家主击的owner邮箱：受方Store成功后ACK，源方只安装会话命中收益。

只接收已由原Entry付款、关系与伤害适配器认证的独立数据。此模块不授权
技能、不计算伤害、不读远端Entry/Store。接入者须把普通状态修改放进
run_gameplay，并在替换Entry、场景或注销lease之前close。
"""
from collections import OrderedDict,deque
from dataclasses import dataclass,field,replace
import copy,hashlib,marshal,math,os,threading,uuid
from native_purchase_store import PurchaseStore
from native_raid_team import Registry,TeamRejected,MAX_OUTBOX


class TransferRejected(ValueError):pass
class CommittedTransferError(RuntimeError):pass
class UncommittedStoreError(OSError):pass


def _plain(value):
    prefixes={}
    def sort_key(item):
        key=item[1];prefix=prefixes.get(key)
        if prefix is None:
            prefix=repr(item[:2])[:-1]+', '
            prefixes[key]=prefix
        return prefix
    def visit(value):
        if value is None or type(value)in(bool,int,str,bytes):return value
        if type(value)is float:
            if not math.isfinite(value):raise ValueError('玩家事务数据含非有限数值')
            return value
        if type(value)in(tuple,list):return(type(value).__name__,tuple(visit(v)for v in value))
        if type(value)is dict:
            if any(type(k)not in(str,int)for k in value):raise ValueError('玩家事务数据键必须为文字或整数')
            # 只复用本次遍历内不可变键的排序前缀；所有子值仍按原顺序完整校验。
            return tuple(sorted(((type(k).__name__,k,visit(v))for k,v in value.items()),key=sort_key))
        raise ValueError('玩家事务只接受独立数据，不接受Entry/Store/回调/来源对象')
    return visit(value)


def _stamp(value):return hashlib.sha256(repr(_plain(value)).encode('utf8')).hexdigest()


@dataclass(frozen=True)
class Binding:
    actor:int
    lease_token:str
    nonce:str
    scope:tuple
    entry_id:int
    token:str
    save_root:str=''
    save_name:str=''


@dataclass(frozen=True)
class Request:
    token:str
    key:str
    source:Binding
    target:Binding
    payload:dict
    created:float
    deadline:float


@dataclass(frozen=True)
class Ack:
    accepted:bool
    value:dict
    error:str|None=None
    target_committed_at:float|None=None


@dataclass(frozen=True)
class Prepared:
    """prepare回调只产草稿；validate无写，install只安装本owner已验证的内存状态。"""
    store:object
    validate:object
    install:object
    value:dict
    packets:tuple=()
    changes:dict|None=None
    commit:object=None


@dataclass
class _Job:
    request:Request
    signature:str
    source_snapshot:str
    request_fingerprint:bytes|None=field(init=False)
    status:str='pending'
    ack:Ack|None=None
    ack_signature:str|None=None
    target_committed:bool=False
    contact_verified:bool=False
    error:str|None=None
    target_finished:threading.Event|None=None

    def __post_init__(self):
        # marshal 对 bytes 和其他缓冲区使用相同编码；含 bytes 的请求继续逐次验签。
        self.request_fingerprint=(None if _has_bytes(_request_values(self.request))
                                  else _request_fingerprint(self.request))


class Packet(bytes):
    def __new__(cls,raw,recipient,request):
        result=super().__new__(cls,raw);result.recipient=recipient;result.request=request
        return result


def _request_values(request):
    return (request.token,request.key,vars(request.source),vars(request.target),
            request.payload,request.created,request.deadline)


def _request_signature(request):return _stamp(_request_values(request))


def _has_bytes(value):
    kind=type(value)
    if kind is bytes:return True
    if kind is dict:return any(_has_bytes(v)for v in value.values())
    if kind in(tuple,list):return any(_has_bytes(v)for v in value)
    return False


def _request_fingerprint(request):
    # 版本2不记录共享引用；对象引用计数变化不会触发全量验签。
    return hashlib.sha256(marshal.dumps(_request_values(request),2)).digest()


def _copy_request(request):return replace(request,payload=copy.deepcopy(request.payload))


class Transfers:
    def __init__(self,registry):
        if type(registry)is not Registry:raise ValueError('玩家事务需要真实在线Registry')
        self.registry=registry;self.bindings={};self.jobs={};self.inbox={};self.reserved={};self.faults={}

    def bind(self,lease,host,entry,*,snapshot,validate_request,prepare_target,prepare_source):
        with self.registry.lock:
            self.registry._peer(lease,owner=True)
            if lease.token in self.bindings:raise TransferRejected('玩家事务owner已经绑定')
            owner=Owner(self,lease,host,entry,snapshot,validate_request,prepare_target,prepare_source)
            self.bindings[lease.token]=owner.binding
            return owner

    def _live(self,binding):
        if self.bindings.get(binding.lease_token)is not binding:raise TransferRejected('玩家事务绑定已退休')
        peer=self.registry.peers.get(binding.lease_token)
        if peer is None:raise TransferRejected('玩家事务连接已注销')
        peer=self.registry._peer(peer.lease)
        if(peer.nonce!=binding.nonce or not peer.ready
           or (peer.lease.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0))!=binding.scope):
            raise TransferRejected('玩家事务连接或场景已更换')
        return peer

    def _check(self,job):
        if self.jobs.get(job.request.token)is not job:
            raise ValueError('玩家事务请求凭据已改变')
        previous=job.request_fingerprint
        fingerprint=previous
        if previous is not None:
            try:fingerprint=_request_fingerprint(job.request)
            except (TypeError,ValueError):
                _request_signature(job.request)
                raise
        if previous is None or fingerprint!=previous:
            if _request_signature(job.request)!=job.signature:
                raise ValueError('玩家事务请求凭据已改变')
            job.request_fingerprint=fingerprint
        if job.ack is not None and _stamp(vars(job.ack))!=job.ack_signature:
            raise ValueError('玩家事务回执已改变')

    def _reply(self,job,ack):
        job.ack=ack;job.ack_signature=_stamp(vars(ack));job.status='acknowledged'
        self._remove_incoming(job)

    def _remove_incoming(self,job):
        queue=self.inbox.get(job.request.target.lease_token)
        if queue is not None and job.request.token in queue:queue.remove(job.request.token)

    def _reject(self,job,reason):
        if job.status!='pending':return
        self._reply(job,Ack(False,{},str(reason)))


class Owner:
    def __init__(self,manager,lease,host,entry,snapshot,validate_request,prepare_target,prepare_source):
        from native_entry_skills import EntrySkills
        peer=manager.registry._peer(lease,owner=True)
        if type(entry)is not EntrySkills or type(host.store)is not PurchaseStore:
            raise ValueError('玩家事务需要原EntrySkills与实际PurchaseStore')
        c=host.c
        if(c.connection is not peer.connection or c.session_nonce!=peer.nonce or c.role['actor_id']!=lease.actor
           or c.team.registry is not manager.registry or c.team.lease is not lease
           or c.active[0].entry_skills is not entry or c.profile is not entry.profile
           or entry.actor!=lease.actor or host.store.actor!=lease.actor):
            raise ValueError('玩家事务owner与真实角色连接不符')
        self.manager=manager;self.lease=lease;self.host=host;self.entry=entry;self.store=host.store
        self.snapshot=snapshot;self.validate_request=validate_request
        self.prepare_target=prepare_target;self.prepare_source=prepare_source
        self.closed=False;self.active=None;self.outbox=deque();self.history=OrderedDict();self.executing=False;self.fault=None
        self.pending_combat_victories=[];self.combat_achievement_updated=False
        self._recover_victories_on_poll=True
        self.pojun_contact=None
        self.binding=None
        current=self._snapshot()
        scope=tuple(current['scope'])
        if scope!=(lease.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0)):
            raise ValueError('玩家事务快照作用域与连接不符')
        self.binding=Binding(lease.actor,lease.token,peer.nonce,scope,id(entry),uuid.uuid4().hex,
                             os.path.normcase(str(self.store.path.parent.resolve())),self.store.path.name)
        self.store._duel_recovery_enabled=True

    def _snapshot(self):
        value=self.snapshot()
        if type(value)is not dict:raise ValueError('玩家事务snapshot必须是独立字典')
        _plain(value)
        if self.binding is not None and tuple(value['scope'])!=self.binding.scope:
            raise TransferRejected('玩家事务快照作用域已退休')
        return value

    def _own(self,*,closing=False):
        if self.closed:raise TransferRejected('玩家事务owner已经关闭')
        registry=self.manager.registry
        if threading.get_ident()!=self.lease.owner_thread:raise TeamRejected('玩家事务必须回到所属socket线程')
        peer=registry.peers.get(self.lease.token)
        if peer is None or peer.lease is not self.lease:raise TeamRejected('玩家事务连接凭据已失效')
        if not closing:registry._peer(self.lease,owner=True)
        c=self.host.c
        if(self.manager.bindings.get(self.lease.token)is not self.binding
           or c.connection is not peer.connection or c.session_nonce!=self.binding.nonce or c.role['actor_id']!=self.lease.actor
           or peer.nonce!=self.binding.nonce or self.host.store is not self.store
           or c.active[0].entry_skills is not self.entry or c.profile is not self.entry.profile
           or c.team.lease is not self.lease or c.team.registry is not registry):
            raise TransferRejected('玩家事务owner已被角色或连接替换')
        if not closing:self.manager._live(self.binding)
        return peer

    @property
    def blocked(self):
        with self.manager.registry.lock:
            self._own()
            return (self.active is not None or bool(self.outbox) or self.executing or self.fault is not None
                    or self.pojun_contact is not None)

    def run_gameplay(self,callback,*args,**kwargs):
        with self.manager.registry.lock:
            if self.blocked:raise TransferRejected('玩家命中提交或反馈待完成')
        # Entry/Store只由本socket线程写；其他owner只能投递邮箱，不能安装状态。
        # 长技能计算不占全局Registry锁，源方submit后的active仍禁止后续写入。
        return callback(*args,**kwargs)

    def _available_target(self,target_lease):
        if self.blocked:raise TransferRejected('前一玩家命中或反馈尚未完成')
        if any(self.manager.jobs[token].status=='pending'for token in self.manager.inbox.get(self.lease.token,())):
            raise TransferRejected('先处理本owner已收到的玩家命中')
        target=self.manager.bindings.get(target_lease.token)
        if target is None or target.actor==self.lease.actor:raise TransferRejected('实际其他玩家owner必需')
        if target.save_root!=self.binding.save_root:raise TransferRejected('玩家事务双方必须使用同一存档目录')
        if os.path.normcase(target.save_name)==os.path.normcase(self.binding.save_name):raise TransferRejected('玩家事务双方不能使用同一角色存档文件')
        self.manager._live(target)
        if target_lease.token in self.manager.reserved:raise TransferRejected('目标正在结算自己的已付款主击')
        if target_lease.token in self.manager.faults:raise TransferRejected('目标存在已提交玩家事务故障')
        if len(self.manager.inbox.get(target_lease.token,()))>=MAX_OUTBOX:raise TransferRejected('目标玩家事务邮箱已满')
        return target

    def preflight(self,target_lease):
        with self.manager.registry.lock:
            self._own();self._available_target(target_lease)

    def validate_ack(self,request,ack):
        """源回调只消费本事务受方实际提交后记录的准确ACK副本。"""
        with self.manager.registry.lock:
            self._own();job=self.manager.jobs[request.token];self.manager._check(job)
            if(self.active!=request.token or job.status!='acknowledged'
               or _request_signature(request)!=job.signature or _stamp(vars(ack))!=job.ack_signature
               or ack.accepted!=(job.target_committed or job.contact_verified)):
                raise ValueError('玩家来源结算须有本Request唯一已确认回执')
            return True

    def submit(self,key,target_lease,payload,*,deadline):
        with self.manager.registry.lock:
            self._own()
            if type(key)is not str or not 1<=len(key)<=256 or type(payload)is not dict:
                raise ValueError('玩家事务需要原phase键与独立输入')
            signature=_stamp((target_lease.token,payload))
            previous=self.history.get(key)
            if previous is not None:
                if previous[0]!=signature:raise ValueError('同一玩家phase重复请求内容不同')
                return previous[1]
            target=self._available_target(target_lease)
            now=self.manager.registry.clock()
            if type(deadline)not in(int,float)or not math.isfinite(deadline)or deadline<=now:
                raise TransferRejected('玩家命中原phase已经过期')
            request=Request(uuid.uuid4().hex,key,self.binding,target,copy.deepcopy(payload),now,deadline)
            before=_stamp(self._snapshot());store=self.store.state
            self.validate_request(_copy_request(request))
            if _stamp(self._snapshot())!=before or self.store.state is not store:
                raise ValueError('玩家请求校验不能修改本方状态')
            job=_Job(request,_request_signature(request),before)
            self.manager.jobs[request.token]=job;self.manager.reserved[self.lease.token]=request.token
            self.manager.inbox.setdefault(target_lease.token,deque()).append(request.token)
            self.active=request.token;self.history[key]=(signature,request.token)
            while len(self.history)>512:
                _,(_,token)=self.history.popitem(last=False)
                old=self.manager.jobs.get(token)
                if old is not None and old.status in('settled','closed'):self.manager.jobs.pop(token)
            return request.token

    def _prepared(self,draft,job,*,source):
        if type(draft)is not Prepared or not callable(draft.validate)or not callable(draft.install):
            raise ValueError('玩家事务需要Prepared草稿及本owner安装回调')
        if type(draft.value)is not dict or type(draft.packets)is not tuple:
            raise ValueError('玩家事务回执与已编码包形状不符')
        _plain(draft.value)
        if any(type(packet)is not bytes or len(packet)<12 for packet in draft.packets):
            raise ValueError('玩家事务包必须在Store前完成原wire编码')
        if len(self.outbox)+len(draft.packets)>MAX_OUTBOX:raise TransferRejected('玩家事务反馈队列已满')
        if source:
            driver=job.request.payload.get('driver')
            allowed={3,9}
            if driver is not None:
                from native_player_combat_skills import HEGUANG
                allowed={3,10}if driver['parent']==HEGUANG else{10}
            if draft.store is not None or type(draft.changes)is not dict or set(draft.changes)-allowed:
                raise ValueError('玩家命中源方只能提交原阶段允许的会话资源收益')
        elif job.request.payload.get('pojun_probe') is True:
            from native_player_combat_skills import POJUN,CONGLONG_TAOTIE,CONGLONG_HUALONG,XUEYI_WEIMAN,TAIBAI_YULUO,TAIBAI_YULUO_LEAVES
            facts=job.request.payload['source']['facts']
            from native_zhenwu_shouzhong_swords import DAFA, LEAVES as SWORD_LEAVES, SHAPE as SWORD_SHAPE
            key=job.request.key
            original=(facts['root']==POJUN and key.startswith('pojun-second:'))
            sword=(facts['root']==DAFA and key.startswith('daofa-area:') and facts['phase'] in SWORD_LEAVES
                   and facts['area_geometry']['shape']==SWORD_SHAPE)
            from native_player_combat_skills import GUIXUAN,GUIXUAN_ENERGY
            guixuan=(facts['root']==GUIXUAN and facts['phase']==GUIXUAN_ENERGY and facts['pojun'] is True
                     and key.startswith('guixuan:') and facts['physical_ordinal']==facts['ordinal']+1)
            taotie=(facts['root']==CONGLONG_TAOTIE and facts.get('taotie_policy') is not None
                    and facts.get('taotie_stage')=='contact' and key.startswith('taotie-player:'))
            hualong=(facts['root']==CONGLONG_HUALONG and facts['phase']==11132007
                     and facts.get('hualong_stage')=='contact'
                     and type(facts['ordinal'])is int and 2<=facts['ordinal']<=9
                     and key.startswith('hualong-player:'))
            from native_player_combat_changsheng_high import ROOT as CHANGSHENG_HIGH,KEY as HIGH_KEY
            high=(facts['root']==CHANGSHENG_HIGH and facts['phase']==CHANGSHENG_HIGH
                  and facts.get('changsheng_high_stage')=='contact'
                  and type(facts['ordinal'])is int and 1<=facts['ordinal']<=4
                  and key.startswith(HIGH_KEY))
            from native_player_combat_changsheng_pojun import BASIC as CHANGSHENG_BASIC,WUJIN_KEY
            wujin=(facts['root']==CHANGSHENG_BASIC and facts['phase']==11150004
                   and facts.get('changsheng_pojun_policy') is not None
                   and facts.get('changsheng_pojun_stage')=='contact'
                   and key.startswith(WUJIN_KEY))
            shenwei=(facts['root']==15322450 and facts['phase']==15322450
                     and facts.get('shenwei_pojun_stage')=='contact'
                     and key.startswith('shenwei-pojun-player:'))
            xueyi=(facts['root']==XUEYI_WEIMAN and facts.get('xueyi_area_policy') is not None
                   and facts.get('xueyi_area_stage')=='contact' and key.startswith('xueyi-weiman-player:'))
            taibai=(facts['root']==TAIBAI_YULUO and facts['phase']==TAIBAI_YULUO_LEAVES[1]
                    and facts['ordinal']==2
                    and key.startswith('taibai-yuluo:'))
            from native_player_combat_skills import TIANXIANG_BLOOD,TIANXIANG_BLOOD_LEAF
            from native_tianxiang_current_source import BLOOD_SHAPE
            tianxiang=(facts['root']==TIANXIANG_BLOOD and facts['phase']==TIANXIANG_BLOOD_LEAF
                and facts['physical_ordinal']==facts['ordinal']==1
                and facts.get('tianxiang_blood_stage')=='contact'
                and facts['area_geometry']['shape']==BLOOD_SHAPE and key.startswith('tianxiang-blood:'))
            yingji=(facts['root']==facts['phase']==19170201 and facts['physical_ordinal']==facts['ordinal']==1
                    and facts['area_geometry']['shape']=='LOCAL_ShenDao_Yingji_rectangle' and key.startswith('shendao-yingji:'))
            from native_gaibang_zuiyin import ROOT as ZUIYIN, SHAPE as ZUIYIN_SHAPE
            zuiyin=(facts['root']==facts['phase']==ZUIYIN and facts['physical_ordinal']==facts['ordinal']==1
                    and facts['area_geometry']['shape']==ZUIYIN_SHAPE and key.startswith('gaibang-zuiyin:'))
            from native_wudu_feique_ground import ROOT as FEIQUE, FORM as FEIQUE_FORM, SHAPE as FEIQUE_CIRCLE
            feique=(facts['root']==FEIQUE and facts['phase']==FEIQUE_FORM and facts['physical_ordinal']==facts['ordinal']==1
                    and facts['area_geometry']['shape']==FEIQUE_CIRCLE and key.startswith('wudu-feique:'))
            from native_conglong_description_source import BAXIA,FRONT_RECTANGLE
            baxia=(facts['root']==facts['phase']==BAXIA and facts['physical_ordinal']==facts['ordinal']==1
                   and facts['area_geometry']['shape']==FRONT_RECTANGLE and key.startswith('conglong-baxia:'))
            from native_player_combat_shendao_zhuo import ROOT as ZHUO,SHAPE as ZHUO_SHAPE
            zhuo=(facts['root']==facts['phase']==ZHUO and facts['physical_ordinal']==facts['ordinal']==1
                  and facts['area_geometry']['shape']==ZHUO_SHAPE and key.startswith('shendao-zhuo:'))
            from native_career_missing_selection import PULAO,PULAO_SHAPE
            pulao=(facts['root']==facts['phase']==PULAO and facts['physical_ordinal']==facts['ordinal']==1
                   and facts['area_geometry']['shape']==PULAO_SHAPE and key.startswith('conglong-pulao:'))
            from native_player_combat_skills import DRIVER,HEGUANG
            driver_heguang=(facts['root']==DRIVER and facts.get('driver_parent_root')==HEGUANG
                            and facts.get('heguang_player_count_policy') is not None
                            and facts['target_player_count']==1 and facts['target_count']==1
                            and key.startswith('player-driver:') and key.endswith(':contact'))
            from native_player_combat_heguang import POJUN_AREA_SHAPE
            heguang_body=(facts['root']==HEGUANG and facts['phase']==HEGUANG
                          and facts['physical_ordinal']==facts['ordinal']==1
                          and facts['area_geometry']['shape']==POJUN_AREA_SHAPE
                          and facts['target_player_count']==facts['player_target_count']==1
                          and key.startswith('heguang-area:'))
            from native_player_combat_skills import WANXIANG_GUARD, WANXIANG_COUNTER, LEAVES
            wanxiang_fifth=LEAVES[WANXIANG_GUARD][1]
            wanxiang_phase=(facts['phase']==WANXIANG_COUNTER and facts.get('guard_fifth_stage') is not True
                            or facts['phase']==wanxiang_fifth and facts.get('guard_fifth_stage') is True)
            wanxiang=(facts['root']==WANXIANG_GUARD and wanxiang_phase
                       and facts.get('wanxiang_guard_receipt')==job.request.payload.get('wanxiang_guard_receipt')
                       and facts.get('wanxiang_wave_id')==job.request.payload.get('wanxiang_wave_id')
                       and job.request.payload.get('wanxiang_player_stage')=='contact'
                       and facts.get('derived_event') is True and facts.get('career_derived_event') is True
                       and key.startswith('wanxiang-guard:'))
            if (not (guixuan or (original or sword) and facts['physical_ordinal']==1 or taotie or hualong or high or wujin or shenwei or xueyi or taibai or tianxiang or pulao or baxia or feique or yingji or zhuo or zuiyin or driver_heguang or heguang_body or wanxiang) or not key.endswith(':contact')
                or draft.store is not None or draft.packets or draft.changes):
                raise ValueError('破军范围接触报价只能保留受方命中凭据')
        elif type(draft.store)is not type(self.store.state)or draft.store is self.store.state:
            raise ValueError('受方必须准备独立的实际Store草稿')
        return tuple(Packet(raw,self.binding.token,job.request.token)for raw in draft.packets)

    def _fault(self,job,stage,error):
        job.status=stage+'_fault';job.error=str(error);self.fault=job.request.token
        self.manager.faults[self.lease.token]=job.request.token
        raise CommittedTransferError('玩家事务已提交阶段异常，禁止重放：'+job.error)from error

    def _prepare_receive(self,job):
        manager=self.manager;manager._check(job)
        try:
            manager._live(job.request.source);manager._live(job.request.target)
            if manager.registry.clock()>=job.request.deadline:raise TransferRejected('玩家主击阶段已过期')
            contact=job.request.payload.get('pojun_apply')
            if contact is not None and (self.pojun_contact is None or contact!=self.pojun_contact.token
                                        or self.pojun_contact.source is not job.request.source):
                raise TransferRejected('破军二段原受方接触凭据已过期或更换')
            before=_stamp(self._snapshot());store=self.store.state;store_before=copy.deepcopy(store)
            self.validate_request(_copy_request(job.request))
            draft=self.prepare_target(_copy_request(job.request))
            frames=self._prepared(draft,job,source=False)
            ack_value=copy.deepcopy(draft.value);store_after=copy.deepcopy(draft.store)
            draft.validate();self.validate_request(_copy_request(job.request))
            if draft.store!=store_after:raise ValueError('玩家事务验证不能改变已准备Store草稿')
            plan=ack_value.get('plan')
            if plan is not None and plan.get('duel_defeat') is True:
                if draft.store is None:raise ValueError('切磋失败回执缺少受方存档提案')
                if draft.commit is not None:raise ValueError('切磋结算不能使用战场自定义提交')
            if plan is not None and 'manor_achievement_event' in plan:
                if (plan.get('killed') is not True or plan.get('duel_defeat') is True
                        or draft.store is None or draft.commit is not None):
                    raise ValueError('庄园击杀成就需要实际致死及受方原子存档')
            self._own();manager._check(job)
            manager._live(job.request.source);manager._live(job.request.target)
            if manager.registry.clock()>=job.request.deadline:raise TransferRejected('玩家主击在受方提交前过期')
            if _stamp(self._snapshot())!=before or self.store.state is not store or self.store.state!=store_before:
                raise TransferRejected('受方状态在提交前改变')
        except (TransferRejected,TeamRejected)as error:
            manager._reject(job,error);return
        if job.request.payload.get('pojun_probe') is True:
            draft.install()
            if _stamp(self._snapshot())!=before or self.store.state is not store or self.store.state!=store_before:
                raise ValueError('破军二段接触确认改变受方战斗或存档状态')
            if ack_value['hit']:self.pojun_contact=job.request
            job.contact_verified=True
            manager._reply(job,Ack(True,ack_value))
            return
        job.target_finished=threading.Event();job.status='target_committing'
        return draft,frames,ack_value,store,store_after

    def _commit_receive(self,job,draft,frames,ack_value,store,store_after):
        # 受方Store仅由所属socket线程写；预约保持到安装和ACK完成。
        # 磁盘等待不占用所有在线角色共用的Registry锁。
        manager=self.manager
        try:
            try:
                plan=ack_value.get('plan')
                if plan is not None and plan.get('duel_defeat') is True:
                    self.store._commit(draft.store,duel_victory=(job.request.token,job.request.source.actor,
                                                               plan['duel_elapsed_seconds'],job.request.source.save_name))
                elif plan is not None and 'manor_achievement_event' in plan:
                    self.store._commit(draft.store,manor_victory=(job.request.token,job.request.source.actor,
                                                                plan['manor_achievement_event'],job.request.source.save_name))
                elif draft.commit is None:
                    self.store._commit(draft.store)
                else:
                    draft.commit(draft.store)
                committed_at=manager.registry.clock()
                # Store在同次提交中消费更早的胜利并记录本次败局。
                store_after.achievements=copy.deepcopy(draft.store.achievements)
            except TransferRejected as error:
                with manager.registry.lock:
                    job.status='pending'
                    manager._reject(job,error)
                return
            except Exception as error:
                with manager.registry.lock:
                    if self.store.state is not store:
                        job.target_committed=True
                        self._fault(job,'target',error)
                    job.status='pending'
                if isinstance(error,OSError):raise UncommittedStoreError(str(error))from error
                raise
            with manager.registry.lock:
                job.target_committed=True;job.status='target_committed'
                try:
                    manager._check(job);self._own()
                    if self.store.state is not draft.store:raise ValueError('受方Store没有安装该准确草稿')
                    draft.install();self._own()
                    if self.store.state is not draft.store or self.store.state!=store_after:
                        raise ValueError('受方内存安装不能再次写入或修改Store')
                except Exception as error:self._fault(job,'target',error)
                self.outbox.extend(frames)
                manager._reply(job,Ack(True,ack_value,target_committed_at=committed_at))
                if job.request.payload.get('pojun_apply') is not None:self.pojun_contact=None
        finally:job.target_finished.set()

    def _settle(self,job):
        manager=self.manager;manager._check(job)
        if job.status.endswith('_fault'):
            raise CommittedTransferError('玩家事务已提交阶段异常，禁止重放：'+str(job.error))
        if job.status=='pending':
            try:manager._live(job.request.target)
            except (TransferRejected,TeamRejected)as error:manager._reject(job,error)
            if manager.registry.clock()>=job.request.deadline:manager._reject(job,'玩家主击阶段已过期')
        if job.status!='acknowledged':return
        if _stamp(self._snapshot())!=job.source_snapshot:
            self._fault(job,'source',ValueError('源方保留阶段状态在回执前改变'))
        store=self.store.state;store_before=copy.deepcopy(store)
        ack=replace(job.ack,value=copy.deepcopy(job.ack.value))
        draft=self.prepare_source(_copy_request(job.request),ack)
        frames=self._prepared(draft,job,source=True);draft.validate()
        self._own();manager._check(job)
        if _stamp(self._snapshot())!=job.source_snapshot or self.store.state is not store or self.store.state!=store_before:
            self._fault(job,'source',ValueError('源方结算准备改变了保留状态'))
        try:
            draft.install();self._own()
            if self.store.state is not store or self.store.state!=store_before:
                raise ValueError('源方会话收益安装不能写入或修改Store')
        except Exception as error:self._fault(job,'source',error)
        self.outbox.extend(frames);job.status='settled'
        plan=ack.value.get('plan')
        if ack.accepted and plan is not None:
            if plan.get('duel_defeat') is True:
                self.pending_combat_victories.append(plan['duel_elapsed_seconds'])
            elif 'manor_achievement_event' in plan:
                self.pending_combat_victories.append(plan['manor_achievement_event'])
        manager.reserved.pop(self.lease.token,None);self.active=None

    def _commit_pending_combat_victories(self,*,idle=False):
        if not self.pending_combat_victories and not (idle and self._recover_victories_on_poll):return
        from native_purchase_store import purchase_save_guard
        with purchase_save_guard:
            achievements=self.store.state.achievements
            try:self.store.recover_duel_victories()
            except OSError as error:raise UncommittedStoreError(str(error))from error
            if self.store.state.achievements!=achievements:self.combat_achievement_updated=True
        self.pending_combat_victories.clear()
        self._recover_victories_on_poll=False

    def poll(self):
        manager=self.manager
        with self.manager.registry.lock:
            self._own()
            if self.executing:raise ValueError('玩家事务poll不能重入')
            if self.fault is not None:
                raise CommittedTransferError('玩家事务已提交阶段异常，禁止重放：'+str(self.manager.jobs[self.fault].error))
            self.executing=True
        try:
            received=None
            with self.manager.registry.lock:
                if self.active is not None:self._settle(self.manager.jobs[self.active])
                if self.active is None and not self.outbox:
                    inbox=self.manager.inbox.setdefault(self.lease.token,deque())
                    hold=self.pojun_contact
                    if hold is not None and (manager.registry.clock()>=hold.deadline
                                              or manager.bindings.get(hold.source.lease_token)is not hold.source):
                        self.pojun_contact=hold=None
                    for token in tuple(inbox):
                        job=self.manager.jobs[token]
                        if job.status.endswith('_fault'):
                            raise CommittedTransferError('受方已提交阶段异常，禁止重放：'+str(job.error))
                        if job.status!='pending':inbox.remove(token);continue
                        if hold is not None and job.request.payload.get('pojun_apply')!=hold.token:continue
                        prepared=self._prepare_receive(job)
                        if prepared is not None:received=(job,*prepared)
                        elif hold is not None:self.pojun_contact=None
                        break
            if received is not None:self._commit_receive(*received)
            if self.active is None:
                # 首次领取与回执写盘都在源方阶段释放保留状态和Registry锁之后。
                self._commit_pending_combat_victories(idle=not self.outbox and self.pojun_contact is None)
            with self.manager.registry.lock:
                return tuple(self.outbox)
        finally:
            with self.manager.registry.lock:self.executing=False

    def send(self,connection,packet):
        if type(packet)is not Packet:return False
        with self.manager.registry.lock:
            peer=self._own()
            if connection is not peer.connection:raise TeamRejected('玩家反馈只能发送本owner真实socket')
            if packet.recipient!=self.binding.token:return True
            if not self.outbox or self.outbox[0]is not packet:
                if any(item is packet for item in self.outbox):raise ValueError('玩家反馈须按提交顺序发送')
                return True
            from native_local_server import wire
            connection.sendall(wire(packet));self.outbox.popleft()
            return True

    def close(self,reason='玩家连接关闭'):
        # 源退出等待本次已开始的受方写盘；等待期间不占Registry锁。
        # 受方自己的退出和写盘在同一socket线程串行，无需跨线程代写。
        manager=self.manager
        while True:
            with manager.registry.lock:
                if self.closed:return
                self._own(closing=True)
                job=manager.jobs[self.active]if self.active is not None else None
                waiting=job.target_finished if job is not None and job.status=='target_committing'else None
                if waiting is None:
                    if self.active is not None:
                        # 已确认命中先安装一次源收益；未提交请求仍按关闭撤销。
                        if(job.status=='acknowledged'and job.target_committed and job.ack is not None
                           and job.ack.accepted and _stamp(vars(job.ack))==job.ack_signature):
                            self._settle(job)
                        if self.active is not None and not job.status.endswith('_fault'):
                            job.status='closed'
                        manager._remove_incoming(job)
                        if self.active is not None:
                            manager.reserved.pop(self.lease.token,None);self.active=None
                    break
            if not waiting.wait(30):raise RuntimeError('玩家受方写盘尚未结束，保留原事务等待后再退出')
        # 家庭保存会在保存锁内查询Registry；胜利写盘须释放Registry锁。
        self._commit_pending_combat_victories()
        with manager.registry.lock:
            self._own(closing=True)
            for token in manager.inbox.pop(self.lease.token,()):manager._reject(manager.jobs[token],reason)
            self.outbox.clear();self.pojun_contact=None
            manager.bindings.pop(self.lease.token);manager.faults.pop(self.lease.token,None);self.closed=True
            self.history.clear()
            for token,job in tuple(manager.jobs.items()):
                if(job.request.source.lease_token not in manager.bindings and token not in manager.faults.values()
                   and job.status!='pending'):
                    manager.jobs.pop(token)
