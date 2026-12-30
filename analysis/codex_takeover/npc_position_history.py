"""已验证物理位置的有界接收历史；点间路径采用LOCAL线性规则。

append_validated只接受原TerrainBridge已校验的payload，epoch须由实际来源回显。
commit的write_store须为失败抛异常的原Store提交；没有独立历史存档或伤害权限。
"""
from collections import deque
from dataclasses import dataclass
import threading
import time

SECOND=1_000_000_000
LOCAL_MAX_GAP_NS=500_000_000


class HistoryPaused(ValueError):
    def __init__(self,reason,**facts):
        self.reason=reason;self.facts=facts
        super().__init__(f'位置历史暂停：{reason}；{facts}')


@dataclass(frozen=True)
class Sample:
    epoch:int
    sequence:int
    received_ns:int
    physical:tuple
    wire:tuple
    source_sequence:int|None=None
    interpolated_from:tuple|None=None


@dataclass(frozen=True)
class Batch:
    scope:tuple
    before:Sample|None
    samples:tuple
    max_gap_ns:int

    @property
    def after(self):return self.samples[-1]

    def segments(self):
        # 同刻相同位置保留原sequence，几何中不伪造正时长。
        return tuple((a,b)for a,b in zip(self.samples,self.samples[1:])if a.received_ns<b.received_ns)

    def position_at(self,received_ns):
        if not self.samples[0].received_ns<=received_ns<=self.after.received_ns:
            raise HistoryPaused('outside-covered-interval',at=received_ns)
        exact=[s for s in self.samples if s.received_ns==received_ns]
        if exact:
            s=exact[-1]
            return dict(at=received_ns,physical=s.physical,wire=s.wire,
                source='LOCAL-linear-interpolation'if s.interpolated_from is not None else'server-received-sample',
                sequences=s.interpolated_from if s.interpolated_from is not None else(s.sequence,))
        for a,b in self.segments():
            if a.received_ns<received_ns<b.received_ns:
                fraction=(received_ns-a.received_ns)/(b.received_ns-a.received_ns)
                physical=tuple(a.physical[i]+fraction*(b.physical[i]-a.physical[i])for i in range(3))+(a.physical[3],)
                wire=tuple(a.wire[i]+fraction*(b.wire[i]-a.wire[i])for i in range(3))+(a.wire[3],)
                sources=(a.interpolated_from[0]if a.interpolated_from is not None else a.sequence,
                    b.interpolated_from[-1]if b.interpolated_from is not None else b.sequence)
                return dict(at=received_ns,physical=physical,wire=wire,source='LOCAL-linear-interpolation',sequences=sources)
        raise HistoryPaused('missing-bracket',at=received_ns)

    def flower_ticks(self,*,origin_ns,first_index,period_ns=100_000_000):
        # 调用方持久的next_tick决定首tick；右边界包含，左边界不得重复消费。
        if type(first_index)is not int or first_index<0 or type(period_ns)is not int or period_ns<=0:
            raise ValueError('花tick索引与周期无效')
        first=origin_ns+first_index*period_ns
        if first<=self.samples[0].received_ns:raise HistoryPaused('tick-already-before-cursor',at=first)
        count=max(0,(self.after.received_ns-first)//period_ns+1)
        return tuple(self.position_at(first+i*period_ns)for i in range(count))


class PositionHistory:
    def __init__(self,*,capacity=256,max_gap_ns=LOCAL_MAX_GAP_NS,clock_ns=time.monotonic_ns):
        if type(capacity)is not int or capacity<2:raise ValueError('历史容量至少2')
        if type(max_gap_ns)is not int or max_gap_ns<=0:raise ValueError('最大接收间隔必须为正整数纳秒')
        self.capacity=capacity;self.max_gap_ns=max_gap_ns;self.clock_ns=clock_ns
        self.lock=threading.Lock();self.lifecycle=threading.RLock()
        self.epoch=0;self.sequence=0;self.scope=None;self.rows=deque()
        self.cursor=None;self.pending=None;self.last_received_ns=None
        self.last_source_sequence=0
        self.readers={}
        self.archived={}

    def begin_epoch(self,scope):
        # 与Store提交串行，与append分开：磁盘写期间仍可接收新样本。
        with self.lifecycle,self.lock:
            if self.readers and self.scope is not None:
                samples=tuple(self.rows)
                if self.cursor is not None and(not samples or self.cursor.received_ns<samples[0].received_ns):
                    samples=(self.cursor,*samples)
                self.archived[self.epoch]=(self.scope,samples)
            self.epoch+=1;self.scope=tuple(scope)if scope is not None else None
            self.rows.clear();self.cursor=None;self.pending=None
            self.last_source_sequence=0
            return self.epoch

    def append_validated(self,payload,*,epoch,received_ns=None,source_sequence=None):
        with self.lock:
            scope=(payload['scene'],payload['actor'],payload['map_id'])
            if self.scope is None or epoch!=self.epoch or scope!=self.scope:
                raise HistoryPaused('wrong-source-epoch-or-scope',epoch=epoch,current_epoch=self.epoch)
            now=self.clock_ns()if received_ns is None else received_ns
            if type(now)is not int or now<0:raise ValueError('接收单调时钟须为非负整数纳秒')
            if self.last_received_ns is not None and now<self.last_received_ns:
                raise HistoryPaused('receive-clock-regressed',previous=self.last_received_ns,received=now)
            if source_sequence is not None:
                if type(source_sequence)is not int or not self.last_source_sequence<source_sequence<2**53:
                    raise HistoryPaused('source-sequence-replayed',sequence=source_sequence,previous=self.last_source_sequence)
                self.last_source_sequence=source_sequence
            self.sequence+=1;self.last_received_ns=now
            sample=Sample(epoch,self.sequence,now,tuple(payload['physical_position'])+(payload['position'][3],),tuple(payload['position']),source_sequence)
            self.rows.append(sample)
            if len(self.rows)>self.capacity:
                if not self.readers:self.rows.popleft()
                else:self._prune_readers()
            return sample

    def prepare_anchor(self):
        with self.lock:
            if self.pending is not None:return self.pending
            if self.cursor is not None:raise ValueError('已有消费游标，不可无声跳过历史重锚')
            if not self.rows:raise HistoryPaused('no-sample')
            # 显式首锚：本遭遇有效时间从此开始，之前尚未创建的机关不补算。
            self.pending=Batch(self.scope,None,(self.rows[-1],),self.max_gap_ns)
            return self.pending

    def prepare(self):
        return self._prepare(None)

    def prepare_until(self,received_ns):
        """按原请求接收时刻截断；右端实际样本必须先到，余段保留待消费。"""
        if type(received_ns)is not int or received_ns<0:raise ValueError('动作接收时刻须为非负整数纳秒')
        return self._prepare(received_ns)

    def _prepare(self,until_ns):
        with self.lock:
            if self.pending is not None:
                if until_ns is not None and until_ns!=self.pending.after.received_ns:
                    raise HistoryPaused('different-pending-boundary',pending=self.pending.after.received_ns,requested=until_ns)
                return self.pending
            if self.cursor is None:raise HistoryPaused('anchor-not-committed')
            if until_ns is not None and until_ns<=self.cursor.received_ns:
                raise HistoryPaused('boundary-already-consumed',cursor=self.cursor.received_ns,requested=until_ns)
            newer=tuple(s for s in self.rows if s.sequence>self.cursor.sequence)
            if not newer:raise HistoryPaused('await-next-sample',cursor=self.cursor.sequence)
            if until_ns is not None:
                if until_ns>newer[-1].received_ns:
                    raise HistoryPaused('await-right-endpoint',requested=until_ns,latest=newer[-1].received_ns)
                # 夹住右端的同刻样本也须全部校验，不能选择其中一个矛盾位置插值。
                right_at=next(s.received_ns for s in newer if s.received_ns>=until_ns)
                newer=tuple(s for s in newer if s.received_ns<=right_at)
            if newer[0].sequence!=self.cursor.sequence+1:
                raise HistoryPaused('history-truncated',expected=self.cursor.sequence+1,oldest_available=newer[0].sequence)
            samples=(self.cursor,*newer)
            for a,b in zip(samples,samples[1:]):
                if b.sequence!=a.sequence+1:raise HistoryPaused('sequence-gap',left=a.sequence,right=b.sequence)
                if a.source_sequence is not None and b.source_sequence!=a.source_sequence+1:
                    raise HistoryPaused('source-sequence-gap',left=a.source_sequence,right=b.source_sequence)
                gap=b.received_ns-a.received_ns
                if gap>self.max_gap_ns:raise HistoryPaused('sample-gap',left=a.sequence,right=b.sequence,gap_ns=gap)
                if gap==0 and (a.physical!=b.physical or a.wire!=b.wire):
                    raise HistoryPaused('same-time-conflicting-position',left=a.sequence,right=b.sequence)
                if a.physical[3]!=b.physical[3]:raise HistoryPaused('layer-change',left=a.sequence,right=b.sequence)
            if until_ns is not None and samples[-1].received_ns>until_ns:
                completed=tuple(s for s in samples if s.received_ns<=until_ns)
                a,b=completed[-1],samples[-1];fraction=(until_ns-a.received_ns)/(b.received_ns-a.received_ns)
                physical=tuple(a.physical[i]+fraction*(b.physical[i]-a.physical[i])for i in range(3))+(a.physical[3],)
                wire=tuple(a.wire[i]+fraction*(b.wire[i]-a.wire[i])for i in range(3))+(a.wire[3],)
                sources=(a.interpolated_from[0]if a.interpolated_from is not None else a.sequence,b.sequence)
                # 插值不消费右侧真实样本的sequence，也不冒充客户端新采样。
                end=Sample(a.epoch,a.sequence,until_ns,physical,wire,a.source_sequence,sources)
                samples=(*completed,end)
            self.pending=Batch(self.scope,self.cursor,samples,self.max_gap_ns)
            return self.pending

    def commit(self,batch,write_store):
        with self.lifecycle:
            with self.lock:
                if batch is not self.pending or batch.scope!=self.scope or batch.after.epoch!=self.epoch or batch.before is not self.cursor:
                    raise HistoryPaused('stale-prepared-batch')
            # 原Store异常直接传播；pending与cursor原样保留，重试使用同一批。
            result=write_store()
            with self.lock:
                self.cursor=batch.after;self.pending=None
                if self.readers:self._prune_readers()
                else:
                    while self.rows and self.rows[0].sequence<self.cursor.sequence:self.rows.popleft()
            return result

    def _prune_readers(self):
        if self.cursor is None:return
        oldest=min((*self.readers.values(),self.cursor.received_ns))
        # 与已提交游标同一时刻到达的后续样本仍须逐条核对。
        while (len(self.rows)>1 and self.rows[1].sequence<=self.cursor.sequence
               and self.rows[1].received_ns<=oldest):
            self.rows.popleft()

    def retain_reader(self,reader,received_ns):
        with self.lock:
            self.readers[reader]=received_ns
            self._prune_readers()

    def release_reader(self,reader):
        with self.lock:
            self.readers.pop(reader,None)
            if not self.readers:self.archived.clear()

    def read_interval(self,start_ns,end_ns,*,epoch=None):
        """只读原Sample区间，复用原连续性检查，不触碰本人pending/cursor。"""
        with self.lock:
            if epoch is None or epoch==self.epoch:
                scope=self.scope;samples=tuple(self.rows)
                if self.cursor is not None and(not samples or self.cursor.received_ns<samples[0].received_ns):
                    samples=(self.cursor,*samples)
            else:scope,samples=self.archived[epoch]
            left=next((s for s in reversed(samples)if s.received_ns<=start_ns),None)
            if left is None:raise HistoryPaused('history-truncated',requested=start_ns)
            if end_ns>samples[-1].received_ns:raise HistoryPaused('await-right-endpoint',requested=end_ns)
            if start_ns==end_ns==left.received_ns:return Batch(scope,left,(left,),self.max_gap_ns)
            clone=PositionHistory(capacity=self.capacity,max_gap_ns=self.max_gap_ns,clock_ns=self.clock_ns)
            clone.scope=scope;clone.epoch=left.epoch;clone.cursor=left
            clone.rows=deque(s for s in samples if s.sequence>left.sequence)
        result=clone.prepare_until(end_ns)
        if left.received_ns==start_ns:return result
        value=result.position_at(start_ns)
        actual=max((s for s in result.samples if s.received_ns<start_ns),key=lambda s:s.sequence)
        first=Sample(actual.epoch,actual.sequence,start_ns,value['physical'],value['wire'],
                     actual.source_sequence,tuple(value['sequences']))
        return Batch(result.scope,first,(first,*(s for s in result.samples if s.received_ns>start_ns)),result.max_gap_ns)
