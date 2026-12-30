"""挑战天峰共享首领状态；角色写入仍在各自 socket owner。

房间锁串行化同一首领的命中。跨文件提交先保留房间 WAL，再由原角色
Store 原子写入同一事务标记；恢复时凭该标记决定是否采用房间结果。
不会由一个连接写另一个角色的 Store。
"""
from contextlib import contextmanager
from pathlib import Path
import copy,json,os,tempfile,threading,uuid

SCHEMA='offline-tianfeng-shared-room-v1'
MAX_BYTES=4*1024*1024


def _read(path,limit=MAX_BYTES):
    raw=path.read_bytes()
    if len(raw)>limit:raise ValueError('天峰房间记录超过上限')
    return json.loads(raw)


def _atomic(path,value):
    raw=(json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode('utf8')
    if len(raw)>MAX_BYTES:raise ValueError('天峰房间记录超过上限')
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix=path.name+'.',suffix='.tmp',delete=False)as stream:
            temporary=Path(stream.name);stream.write(raw);stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path);temporary=None
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)


def _validate(state,instance,team):
    if type(state)is not dict or set(state)!={'schema','instance','team','map_id','revision','members','hp','dead','receipts','mechanics'}:
        raise ValueError('天峰房间字段不符')
    if(state['schema']!=SCHEMA or state['instance']!=instance or state['team']!=team or state['map_id']!=10531):
        raise ValueError('天峰房间身份不符')
    if type(state['revision'])is not int or state['revision']<0:raise ValueError('天峰房间版本无效')
    members=state['members']
    if(type(members)is not list or not 1<=len(members)<=40 or len(set(members))!=len(members)
       or any(type(a)is not int or(a>>48)&15!=1 for a in members)):
        raise ValueError('天峰真实成员列表无效')
    for key,pair in state['hp'].items():
        if(not key.isdecimal()or str(int(key))!=key or type(pair)is not list or len(pair)!=2
           or any(type(x)is not int for x in pair)or not 0<=pair[0]<=pair[1]<2**31):raise ValueError('天峰首领血量无效')
    if any(type(a)is not int or str(a)not in state['hp']for a in state['dead']):raise ValueError('天峰击杀记录无效')
    if len(state['receipts'])>256 or any(type(x)is not str or len(x)>128 for x in state['receipts']):raise ValueError('天峰结算凭据无效')
    if type(state['mechanics'])is not dict:raise ValueError('天峰机制快照无效')


class Room:
    def __init__(self,path,instance,team,members,hp,*,emit=lambda *a,**k:None):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.wal=self.path.with_suffix('.wal.json');self.lock=threading.RLock();self.emit=emit
        self.instance=instance;self.team=team;self.attached={};self.positions={};self.boss=None
        self.outbox={};self.encounter=None
        initial=dict(schema=SCHEMA,instance=instance,team=team,map_id=10531,revision=0,
            members=list(members),hp={str(a):list(pair)for a,pair in hp.items()},dead=[],receipts=[],mechanics={})
        self.state=_read(self.path)if self.path.exists()else initial
        _validate(self.state,instance,team)
        if tuple(self.state['members'])!=tuple(members):raise ValueError('不能将另一队成员接入旧天峰房间')
        if not self.path.exists():_atomic(self.path,self.state)
        self.recover()

    def recover(self):
        """上次角色事务成功则补房间落盘，未成功则丢弃未提交提案。"""
        with self.lock:
            if not self.wal.exists():return
            record=_read(self.wal)
            if set(record)!={'schema','before_revision','role_path','actor','marker','after'}or record['schema']!=SCHEMA:
                raise ValueError('天峰 WAL 字段不符')
            _validate(record['after'],self.instance,self.team)
            role_path=Path(record['role_path']).resolve()
            # WAL is written locally from a bound Store,never from a packet.
            if role_path.parent!=self.path.parent.parent.resolve():raise ValueError('天峰 WAL 角色目录不符')
            from native_purchase_store import MAX_BYTES as ROLE_MAX_BYTES
            role=_read(role_path,ROLE_MAX_BYTES)
            if role.get('actor_id')!=record['actor']:raise ValueError('天峰 WAL 角色身份不符')
            context=role['travel']['instance']
            committed=bool(context and context['id']==self.instance and record['marker']in context['casts'])
            if committed:
                if self.state['revision']not in(record['before_revision'],record['after']['revision']):
                    raise ValueError('天峰 WAL 与房间版本冲突')
                _atomic(self.path,record['after']);self.state=record['after']
            self.wal.unlink()

    def snapshot(self):
        with self.lock:return copy.deepcopy(self.state)

    def attach(self,actor,lease):
        with self.lock:
            if actor not in self.state['members']:raise ValueError('角色不是这次天峰的真实成员')
            old=self.attached.get(actor)
            if old is not None and old!=lease:raise ValueError('同一角色已有天峰连接')
            self.attached[actor]=lease;self.outbox.setdefault(actor,[])

    def detach(self,actor,lease):
        with self.lock:
            if self.attached.get(actor)!=lease:return
            self.attached.pop(actor);self.positions.pop(actor,None);self.outbox.pop(actor,None)

    def position(self,actor,lease,sample):
        with self.lock:
            if self.attached.get(actor)!=lease:raise ValueError('天峰成员连接已变化')
            self.positions[actor]=copy.deepcopy(sample)

    def broadcast(self,packets,*,exclude=()):
        with self.lock:
            for actor in self.attached:
                if actor not in exclude:self.outbox[actor].extend(packets)

    def drain(self,actor,lease):
        with self.lock:
            if self.attached.get(actor)!=lease:return []
            result=self.outbox[actor];self.outbox[actor]=[];return result

    def propose(self):return copy.deepcopy(self.state)

    def commit_role(self,store,proposed,after,*,after_store=None):
        """调用者已持有 operation 锁，Store 属于调用者本线程角色。"""
        with self.lock:
            self.recover();_validate(after,self.instance,self.team)
            if after['revision']!=self.state['revision']:raise ValueError('天峰共享状态在结算前已变化')
            context=proposed.travel['instance']
            if store.actor not in self.attached or context is None or context['id']!=self.instance:
                raise ValueError('天峰角色实例已变化')
            if store.path.parent.resolve()!=self.path.parent.parent.resolve():raise ValueError('角色 Store 不属于天峰房间目录')
            marker='tianfeng:'+uuid.uuid4().hex
            context['casts']=[*context['casts'],marker][-256:]
            target=copy.deepcopy(after);target['revision']+=1
            _atomic(self.wal,dict(schema=SCHEMA,before_revision=self.state['revision'],role_path=str(store.path.resolve()),
                actor=store.actor,marker=marker,after=target))
            store._commit(proposed)
            # Successful role os.replace is the commit point;the durable WAL
            # completes the room side even if its checkpoint write is delayed.
            self.state=target
            if after_store is not None:after_store()
            try:_atomic(self.path,target);self.wal.unlink()
            except OSError as error:
                self.emit('tianfeng_checkpoint_deferred',instance=self.instance,error=str(error))
            return marker

    @contextmanager
    def operation(self):
        with self.lock:
            self.recover()
            yield
