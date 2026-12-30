"""原自身动作先检查实际物理位置，再沿现有Skills/Entry事务施放。"""
import math,struct,time
from fashion_spatial_skills import SPECS,supported
from literal_skill_books import material
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure
from native_system_chat import build_system_chat


def point(sample):
    return list(struct.unpack('<3f',struct.pack('<3f',*sample['physical_position'])))


class SpatialCast:
    def __init__(self,coordinator,terrain,emit,*,clock=time.monotonic):
        self.c=coordinator;self.terrain=terrain;self.emit=emit;self.clock=clock
        self.placement=None;self.pending=None

    def _scope(self):
        c=self.c
        if not c.scene_ready or not c.role or not c.npcs or len(c.active)<3:return None
        return c.role['actor_id'],c.npcs.map_id,c.npcs.scene,c.instance_id

    def _sample(self,scope,spell):
        if self._scope()!=scope:raise ValueError('角色或场景已改变')
        c=self.c;store=c.active[2].store
        if spell not in c.profile.get('_literal_book_skills',()):raise ValueError('尚未学习该动作')
        if not c.active[0].entry_skills.handles(spell):raise ValueError('该动作尚未就绪')
        if store.state.powers[0][0]<=0:raise ValueError('角色已重伤')
        if store.state.travel.get('pending')is not None:raise ValueError('正在切换地图')
        sample=self.terrain.player_sample(scope[2],scope[0],scope[1])if self.terrain else None
        if sample is None:raise ValueError('暂时无法确认当前位置')
        battle=sample.get('native_status',{}).get('battle',{})
        row=material()['rows'][spell]
        needs_battle=any(cell['operation_name']=='IsInStatus'and[a['value']for a in cell['arguments']]==['EventSource','StatusBattle']
            for fn in row['functions'].values()for frame in fn['frames']for cell in frame['conditions'])
        if needs_battle and battle.get('known')is not True:raise ValueError('暂时无法确认角色状态')
        if not supported(row):raise ValueError('原动作空间条件已改变')
        return sample

    def _reject(self,spell,flow,reason):
        self.emit('fashion_spatial_rejected',spell=spell,flow=flow,reason=str(reason))
        return [build_cast_failure(spell,flow),build_system_chat('【'+SPECS[spell][0]+'】'+str(reason),server_time=int(time.time()))]

    def handle(self,mid,packet):
        if mid!=0x172 or len(packet)<39:return None
        spell=int.from_bytes(packet[32:36],'big')
        if spell not in SPECS:return None
        scope=self._scope()
        if scope is None or int.from_bytes(packet[16:24],'big')!=scope[0]:return []
        flow=int.from_bytes(packet[36:38],'big');key=(spell,flow)
        entry=self.c.active[0].entry_skills
        if key in entry.seen or self.pending and self.pending['key']==key:return []
        try:
            if self.pending:raise ValueError('正在确认动作所需空间')
            request=decode_cast_request(packet)
            if not math.isfinite(request['caster_direction']):raise ValueError('施放方向无效')
            sample=self._sample(scope,spell)
            # 固定SM_SELF图不消费客户端当前选中对象或地面联合体。
            body=struct.pack('>IIHBffQB',request['sequence_id'],spell,flow,3,request['caster_direction'],
                request['caster_level_direction'],0,0)
            effective=struct.pack('>I',28+len(body))+packet[4:28]+body
            if self.placement is None:self.placement=self.terrain.enable_fashion_placement()
            position=point(sample)
            deadline=self.clock()+3
            ticket=self.placement.request(scope[2],scope[0],scope[1],spell,position)
            if ticket is None:raise ValueError('暂时无法确认动作空间')
        except ValueError as error:return self._reject(spell,flow,error)
        self.pending=dict(scope=scope,key=key,packet=effective,ticket=ticket,position=position,deadline=deadline,
            store=self.c.active[2].store,skills=self.c.active[0],entry=entry,
            cancel_serial=entry.cancellation_serial,sender=self.terrain.sender)
        self.emit('fashion_spatial_started',spell=spell,flow=flow,position=position)
        return []

    def poll(self):
        job=self.pending
        if job is None:return []
        c=self.c;spell,flow=job['key'];scope=job['scope']
        if(self._scope()!=scope or c.active[2].store is not job['store']or c.active[0]is not job['skills']
           or c.active[0].entry_skills is not job['entry']or self.terrain.sender is not job['sender']
           or job['entry'].cancellation_serial!=job['cancel_serial']):return self.clear()
        if self.clock()>=job['deadline']:
            self.clear()
            return self._reject(spell,flow,'确认动作空间超时，请重试')
        result=self.placement.take(job['ticket'])
        if result is None:return []
        self.pending=None
        try:
            sample=self._sample(scope,spell)
            if point(sample)!=job['position']:raise ValueError('位置已改变，请重新使用动作')
            if result['known']is not True:raise ValueError('暂时无法确认动作空间')
            if sample.get('placement_sequence',0)<result['sample_sequence']:raise ValueError('动作位置样本尚未同步')
            battle=sample.get('native_status',{}).get('battle',{})
            proof=dict(scope=scope,skill_id=spell,position=job['position'],known=True,
                cylinder_ok=result['cylinder_ok'],battle=battle['value']if battle.get('known')is True else None,
                sample_sequence=result['sample_sequence'])
            out=c._handle_request(0x172,job['packet'],spatial=proof)
        except(ValueError,OSError)as error:return self._reject(spell,flow,error)
        self.emit('fashion_spatial_checked',spell=spell,flow=flow,cylinder_ok=result['cylinder_ok'],
            accepted=job['entry'].last_result.get('accepted')is True)
        return out if out is not None else []

    def clear(self):
        if self.pending is not None:self.placement.cancel(self.pending['ticket'])
        self.pending=None;return []
