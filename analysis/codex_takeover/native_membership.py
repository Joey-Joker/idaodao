"""用户确认的本地点券消费会员，沿用原生等级及奖励。"""
import copy,hashlib,json,time
from pathlib import Path
import membership_protocol as wire
import welfare_state
import membership_state
import identity_member_benefits as benefits
import member_multiple_protocol as mult_wire
import cash_dart_protocol as cash_wire
from native_purchase_store import Offer,PurchaseError
from native_system_chat import build_system_chat
SOURCE=Path(__file__).resolve().parent/'static/welfare/25051243a1b0468d81948f9f9adbfe31_membership_resources.json'
ERROR=-120008

class Membership:
    def __init__(self,mall,nonce,emit,*,catalog=None,clock=time.time,coordinator=None):
        self.mall,self.nonce,self.emit,self.clock=mall,nonce,emit,clock
        self.coordinator=coordinator
        self.catalog=json.loads(SOURCE.read_bytes())if catalog is None else catalog
        self.config=self.catalog['configs'][0]
        if self.catalog['missing_rewards']:raise ValueError('会员原奖励配置不完整')
    def experience(self):return self.mall.consume()
    def grade(self):return sum(self.experience()>=n for n in self.config['level_exp'])
    def maximum_multiple(self):return benefits.maximum(self.config,self.experience())
    def action_multiple(self,value):return benefits.validate_multiple(self.config,self.experience(),value)
    def multiple(self,module,value=None):
        if value is None:value=benefits.state(self.mall.store.state.identity)['multipliers'][module]
        return benefits.select(self.config,self.experience(),module,value)
    def prepare(self,proposed):
        p=proposed.membership
        if not p['first_day']:p['first_day']=int(self.clock())
        membership_state.sync_history(p,self.experience(),self.clock())
        return p
    def info(self,p):
        last=p['daily_time']or p['first_day']-86400
        return wire.info(self.mall.actor,self.experience(),last,p['levels'],p['hidden'],benefits.state(self.mall.store.state.identity)['multipliers'],grade=self.grade())
    def _team(self):
        team=self.coordinator.team if self.coordinator is not None else None
        if team is None:return None,0,self.mall.actor,(self.mall.actor,)
        from native_raid_team import RaidTeam
        if isinstance(team,RaidTeam):
            team_id,_=team.own_membership()
            if team_id:
                room=team.registry.room_snapshot(team_id)
                return team,team_id,room['leader'],room['members']
        return None,team.team_id,self.mall.actor,(self.mall.actor,)
    def _multiple_request(self,mid,inner):
        try:value=mult_wire.decode(mid,inner,self.mall.actor)
        except ValueError as error:
            self.emit('membership_multiple_request_rejected',reason=str(error));return[]
        store=self.mall.store;key=self.nonce+'.'+hashlib.sha256(inner).hexdigest()
        previous=store.state.membership['history'].get(key)
        if previous is not None:return[bytes.fromhex(previous),self.info(store.state.membership)]
        module=value['module'];current=benefits.state(store.state.identity)['multipliers'][module]
        try:
            if value['use_extra']:raise PurchaseError('会员身份多倍不使用额外减负道具，请取消道具选项')
            selected=self.multiple(module,value['multiple'])
            team,team_id,leader,members=self._team()
            if mid==mult_wire.ASK_REQ:
                if leader!=self.mall.actor:raise PurchaseError('会员队伍倍率询问需要队长发起')
                targets=tuple(value['members'])or(self.mall.actor,)
                if len(set(targets))!=len(targets)or not set(targets)<=set(members):raise PurchaseError('会员倍率询问包含非本队成员')
                packet=mult_wire.notify(module,team_id,targets,leader,selected,0)
            else:
                if value['team']!=team_id:raise PurchaseError('会员倍率选择的队伍已经改变')
                targets=members
                packet=mult_wire.sync(module,self.mall.actor,selected,value['selected'],0)
            proposed=copy.deepcopy(store.state);p=self.prepare(proposed)
            if len(p['history'])>=4096:raise PurchaseError('会员事务记录已满')
            if mid==mult_wire.ASK_REQ or value['selected']:
                progress=benefits.state(proposed.identity);progress['multipliers'][module]=selected
                proposed.identity['activities']['member_benefits']=progress
            p['history'][key]=packet.hex()
            if team is not None:
                team.registry.member_multiple_relay(team.lease,targets,packet,leader_only=mid==mult_wire.ASK_REQ,commit=lambda:store._commit(proposed))
            else:store._commit(proposed)
        except(PurchaseError,ValueError,OSError)as error:
            self.emit('membership_multiple_rejected',actor=self.mall.actor,reason=str(error))
            return[mult_wire.sync(module,self.mall.actor,current,0,0),build_system_chat(str(error),server_time=int(self.clock()))]
        self.mall._restore();self.emit('membership_multiple_committed',actor=self.mall.actor,module=module,multiple=selected)
        return[packet,self.info(store.state.membership)]
    def initial(self):
        proposed=copy.deepcopy(self.mall.store.state);p=self.prepare(proposed)
        if p!=self.mall.store.state.membership:self.mall.store._commit(proposed)
        return self.info(p)
    def grant(self,proposed,reward_id,count=1):
        row=self.catalog['rewards'][str(reward_id)]
        extras=('money_types','money_counts','title_ids','achievement_ids','force_ids','force_points','score_types','score_counts','friendly_value','friendly_op_type','friendly_op_id','xiuwei','tongxin_exp','mentor_points')
        if any(row[k]for k in extras):raise PurchaseError('该会员奖励包含尚未恢复的附加效果')
        for tid,n,bound in zip(row['item_ids'],row['item_counts'],row['item_bind']):
            offer=Offer('membership.reward.'+str(reward_id),tid,n*count,'points',0,bound)
            self.mall.store._offer(offer);self.mall.store._deliver(proposed,offer,1)
    def responses(self,packet,p):return[*self.mall.snapshot_packets(),packet,self.info(p)]
    def handle_request(self,mid,inner):
        if mid==cash_wire.QUERY:
            try:cash_wire.decode(mid,inner,self.mall.actor)
            except ValueError as error:
                self.emit('cash_dart_query_rejected',reason=str(error));return[]
            return[cash_wire.balance(benefits.state(self.mall.store.state.identity)['cash_coupons'])]
        if mid in mult_wire.REQUESTS:return self._multiple_request(mid,inner)
        if mid not in wire.REQUESTS:return None
        try:_,value=wire.decode(inner,self.mall.actor)
        except ValueError as error:self.emit('membership_request_rejected',reason=str(error));return[]
        store=self.mall.store;proposed=copy.deepcopy(store.state);p=self.prepare(proposed)
        if mid==wire.INFO_REQ:
            if p!=store.state.membership:store._commit(proposed)
            return[self.info(p)]
        if mid==wire.HISTORY_REQ:
            if p!=store.state.membership:store._commit(proposed)
            return[wire.history(p['exp_records']),build_system_chat('会员明细保留最近500条；修复前未保存交易日期的消费合并显示在会员首次启用日期。',server_time=int(self.clock()))]
        key=self.nonce+'.'+hashlib.sha256(inner).hexdigest();old=p['history'].get(key)
        if old is not None:return self.responses(bytes.fromhex(old),p)
        reply=wire.daily(ERROR)if mid==wire.DAILY_REQ else wire.level(value,ERROR)if mid==wire.LEVEL_REQ else wire.hide(p['hidden'])
        try:
            if len(p['history'])>=4096:raise PurchaseError('会员事务记录已满')
            grade=self.grade()
            if mid==wire.DAILY_REQ:
                if not grade:raise PurchaseError('本地点券消费尚未达到会员一级')
                now=welfare_state.today(self.clock());last=welfare_state.today(p['daily_time']or p['first_day']-86400)
                count=min(self.config['daily_reward_max_day'],(now-last).days)
                if count<=0:raise PurchaseError('今日会员奖励已经领取')
                self.grant(proposed,self.config['level_daily_reward'][grade-1],count)
                p['daily_time']=int(self.clock());reply=wire.daily()
            elif mid==wire.LEVEL_REQ:
                if not 0<=value<grade or value in p['levels']:raise PurchaseError('会员等级奖励尚未达到或已经领取')
                self.grant(proposed,self.config['level_reward'][value]);p['levels'].append(value);p['levels'].sort();reply=wire.level(value)
            else:
                if value not in(0,1):raise PurchaseError('会员显示选项不符')
                p['hidden']=bool(value);reply=wire.hide(p['hidden'])
            p['history'][key]=reply.hex();store._commit(proposed)
        except(PurchaseError,OSError)as error:
            self.emit('membership_rejected',actor=self.mall.actor,reason=str(error))
            return[reply,build_system_chat(str(error),server_time=int(self.clock())),self.info(store.state.membership)]
        self.mall._restore();self.emit('membership_committed',actor=self.mall.actor,opcode=mid)
        return self.responses(reply,p)
