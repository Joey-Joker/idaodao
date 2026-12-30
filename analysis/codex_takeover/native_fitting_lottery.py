"""神池问影、灵势、文心及本地奇珍绘彩的 SSR 事务。"""
from collections import Counter
import copy
import datetime
from dataclasses import replace
from functools import cache
import hashlib
import json
from pathlib import Path
import secrets
import time

from fashion_encore_protocol import build_claim as build_score_claim
from fitting_lottery_protocol import (INFO_REQ,DRAW_REQ,REWARD_REQ,decode_request,
                                     build_info,build_draw,build_reward)
from fitting_lottery_state import (BOUND_LINGSHI_POOL,POINT_LINGSHI_POOL,BOUND_WENXIN_POOL,
                                   POINT_WENXIN_POOL,WEEKLY_POOLS,reward_thresholds)
from mall_period_policy import LOCAL_TIME
from native_purchase_store import Offer,PurchaseError,transaction_lock

CATALOG=Path(__file__).resolve().parent/'static/fitting_lottery/runtime_catalog.json'
POLICY='user-offline-fitting-equal-original-guarantees-v1'
ERROR=-120008
PAINT_ACTIVITY=14
PAINT_DRAW_NOTICE='青丝绘彩的抽取规则尚待核实，绘彩宝匣已保留。'
QIZHEN_ACTIVITY=15
QIZHEN_DRAW_NOTICE='琳琅奇珍的抽取规则尚待核实，奇珍令已保留。'
SEASONS=((16,19),(22,23),(26,27),(28,29),(32,33),(34,35),(36,37))
BOUND_LINGSHI_ACTIVITIES=(7,12,17)
POINT_LINGSHI_ACTIVITIES=(8,13,18)
# 公示基础金率为2%，四个部位等分。三档材料按公示综合比例分配剩余98%。
BOUND_LINGSHI_WEIGHTS=(475*196,395*196,99*196,969,969,969,969)
# 绝品基础3.88%，含一金/二金按公示7:1，神品基础0.12%。
# 普通五类按本机综合概率之比在剩余96%中分配。
_POINT_LINGSHI_COMMON=(1845,3259,2043,1495,498)
_POINT_LINGSHI_COMMON_TOTAL=sum(_POINT_LINGSHI_COMMON)
POINT_LINGSHI_WEIGHTS=(
    *(32*9600*rate for rate in _POINT_LINGSHI_COMMON[:3]),
    *([388*7*_POINT_LINGSHI_COMMON_TOTAL]*4),
    *([388*_POINT_LINGSHI_COMMON_TOTAL]*4),
    *([12*8*_POINT_LINGSHI_COMMON_TOTAL]*4),
    *(32*9600*rate for rate in _POINT_LINGSHI_COMMON[3:]),
)
BOUND_WENXIN_ACTIVITIES=(21,25,31)
POINT_WENXIN_ACTIVITIES=(20,24,30)
# 原组依次为古墨2、古墨5、三绿、三蓝、三紫、三金。初始金率0.38%，同品质三心境等分。
# 非金奖励按原公示综合期望之比在初始非金的99.62%中分配。
BOUND_WENXIN_WEIGHTS=(3*3555*9962,3*1000*9962,*([2500*9962]*3),*([2000*9962]*3),
                     *([800*9962]*3),*([38*9855]*3))
# 稀有基础率按公示。其余奖励按本机活动说明的综合比例分配剩余97.44%。
# 组顺序为松烟2/5/10、要诀、三蓝、三紫、三金、三橙。
POINT_WENXIN_WEIGHTS=(*(3*rate*9744 for rate in (3052,1350,500,1200)),
                      *([2000*9744]*3),*([1500*9744]*3),
                      *([205*9602]*3),*([51*9602]*3))
WEEKLY_DRAW_WEIGHTS={**dict.fromkeys(BOUND_LINGSHI_ACTIVITIES,BOUND_LINGSHI_WEIGHTS),
                     **dict.fromkeys(POINT_LINGSHI_ACTIVITIES,POINT_LINGSHI_WEIGHTS),
                     **dict.fromkeys(BOUND_WENXIN_ACTIVITIES,BOUND_WENXIN_WEIGHTS),
                     **dict.fromkeys(POINT_WENXIN_ACTIVITIES,POINT_WENXIN_WEIGHTS)}
POINT_LINGSHI_SCORE_TYPE=1
BOUND_LINGSHI_SCORE_TYPE=2
POINT_WENXIN_SCORE_TYPE=5
BOUND_WENXIN_SCORE_TYPE=6
WEEK_SCORE_WINDOW=('2024-10-01 00:00:01','2030-10-01 23:59:59')
# ScoreRewardCfgTable rows 2, 3, 6 and 7, CommonReward 1904940..1904951 and 1906927..1906938.
WEEKLY_SCORE_RULES={
    POINT_LINGSHI_SCORE_TYPE:dict(
        pool=str(POINT_LINGSHI_POOL),key='point-lingshi',
        stages=((3333051,1),(3333051,3),(3333042,2),(3333042,3),(3333051,10)),cycle=(3333051,3),
        unbound=(3333051,),mail=10012,title='灵势每周点券唤灵奖励补发',
        text='亲爱的少侠您好，您上周的灵势点券唤灵奖励尚未领取，现通过邮件进行补发，请少侠注意查收~'),
    BOUND_LINGSHI_SCORE_TYPE:dict(
        pool=str(BOUND_LINGSHI_POOL),key='bound-lingshi',
        stages=((3333041,1),(3333051,2),(3333041,2),(3333051,3),(3333041,3)),cycle=(3333041,1),
        mail=10011,title='灵势每周绑点唤灵奖励补发',
        text='亲爱的少侠您好，您上周的灵势绑点唤灵奖励尚未领取，现通过邮件进行补发，请少侠注意查收~'),
    POINT_WENXIN_SCORE_TYPE:dict(
        pool=str(POINT_WENXIN_POOL),key='point-wenxin',
        stages=((33350031,5),(33350021,1),(33350021,2),(33350021,3),(33350031,50)),cycle=(33350031,15),
        unbound=(33350031,),mail=10014,title='文心每周点券抽取奖励补发',
        text='亲爱的少侠您好，您上周的文心点券抽取次数奖励尚未领取，现通过邮件进行补发，请少侠注意查收~'),
    BOUND_WENXIN_SCORE_TYPE:dict(
        pool=str(BOUND_WENXIN_POOL),key='bound-wenxin',
        stages=((33350022,1),(33350032,20),(33350022,2),(33350032,40),(33350022,3)),cycle=(33350022,1),
        mail=10015,title='文心每周绑点抽取奖励补发',
        text='亲爱的少侠您好，您上周的文心绑点抽取次数奖励尚未领取，现通过邮件进行补发，请少侠注意查收~'),
}


@cache
def market_draw_catalog():
    return json.loads(CATALOG.with_name('market_draw_original_20261118.json').read_bytes())


@cache
def qizhen_milestone_catalog():
    return json.loads((CATALOG.parents[1]/'mall/qizhen_token_original_draw_20261119.json').read_bytes())


def monday_of(local_date):
    return (local_date-datetime.timedelta(days=local_date.weekday())).isoformat()


class FittingLottery:
    def __init__(self,mall,nonce,emit,*,catalog=None,clock=time.time,randbelow=secrets.randbelow,lingshi_item_power=None):
        self.mall=mall;self.nonce=nonce;self.emit=emit;self.clock=clock;self.randbelow=randbelow
        self.catalog=json.loads(CATALOG.read_text(encoding='utf8'))if catalog is None else catalog
        self.lingshi_item_power=lingshi_item_power
        # 原请求标识附有本会话 nonce。周上限高于通用持久回执容量。
        self.weekly_draw_receipts={}
        from fitting_lottery_shop import FittingShop
        self.shop=FittingShop(mall,nonce,emit,self.catalog)
        self.emit('fitting_lottery_initialized',actor=mall.actor,policy=POLICY)

    def initial(self):
        progress=self.mall.store.state.fitting_lottery
        pools=[];draw_records=[]
        for key,row in progress['pools'].items():
            reported=row['groups']
            if key=='14':
                # 本地绘彩保存全部根/叶历史；原生INFO只同步六个配置根，绘板另发完整快照。
                reported={k:v for k,v in reported.items()if int(k)in (534,645,646,647,648,649)}
            groups=[int(k)for k,v in reported.items()if v[1]]
            records=[(int(k),*v)for k,v in reported.items()]
            pools.append((int(key),row['count'],5,row['guarantee'],groups,records,row['special'],row['extra']))
            if key in WEEKLY_POOLS:
                now=self.clock();local=datetime.datetime.fromtimestamp(now,LOCAL_TIME)
                counts=row.get('weeks',{}).get(monday_of(local.date()),{})
                draw_records.extend((int(cid),int(now),0,n,0,0) for cid,n in sorted(counts.items()))
            elif key in ('14','15'):
                now=self.clock();day=datetime.datetime.fromtimestamp(now,LOCAL_TIME).date().isoformat()
                current=row.get('day')==day
                daily=row.get('daily',0) if current else 0
                free=row.get('free',0) if current else 0
                configs=(27,28) if key=='14' else (29,30)
                draw_records.extend((cid,int(now),daily,0,0,free if cid==29 else 0) for cid in configs)
        return build_info(pools=pools,draw_records=draw_records,
                          lucky_records=[(int(k),v)for k,v in progress['claimed'].items()])

    def activity(self,lucky_id):
        row=self.catalog['lucky_draw'].get(str(lucky_id))
        if lucky_id not in {i for season in SEASONS for i in season} or row is None or row['eLuckyDrawType']!=4:
            raise PurchaseError('不是已开放的七期神池活动')
        return row

    def grant(self,proposed,reward_id,*,catalog=None,lingshi=None):
        if catalog is None:catalog=self.catalog
        row=catalog['rewards'][str(reward_id)]
        if row['nConditionArray']!=[0] or row['eRewardTypeArray']!=[0]:
            raise PurchaseError('神池奖励类型尚未恢复')
        tid,amount,bound=(row[k][0]for k in ('nRewardParam1Array','nRewardParam2Array','nRewardParam3Array'))
        if bound not in (0,1):raise PurchaseError('神池奖励绑定配置异常')
        offer=Offer('fitting.reward.'+str(reward_id),tid,amount,'points',0,bound)
        before={item.guid:item for item in proposed.items}
        store=self.mall.store;store._offer(offer);store._deliver(proposed,offer,1)
        index,item=next((i,item) for i,item in enumerate(proposed.items) if before.get(item.guid)!=item)
        if lingshi is not None and store.policies[tid].kind=='equipment':
            from native_lingshi_catalog import RandomStream
            from native_lingshi_gold import identified_draw_reward,unidentified_reward
            try:
                ext=(unidentified_reward(tid) if lingshi=='point'
                     else identified_draw_reward(tid,RandomStream(secrets.token_bytes(32)),self.lingshi_item_power))
            except ValueError as error:raise PurchaseError(str(error)) from error
            proposed.items[index]=replace(item,lingshi=ext)
        return item.guid

    def draw(self,proposed,lucky_id,ssr_id,draw_num):
        if lucky_id==QIZHEN_ACTIVITY:
            from offline_qizhen_lottery import draw
            return draw(self,proposed,ssr_id,draw_num)
        if lucky_id==PAINT_ACTIVITY:
            from offline_paint_lottery import draw
            return draw(self,proposed,ssr_id,draw_num)
        weights=WEEKLY_DRAW_WEIGHTS.get(lucky_id)
        weekly=weights is not None
        lingshi=None
        if lucky_id in POINT_LINGSHI_ACTIVITIES:
            lingshi='point'
        elif lucky_id in BOUND_LINGSHI_ACTIVITIES:
            lingshi='bound'
        independent_pity=lingshi=='point' or lucky_id in POINT_WENXIN_ACTIVITIES
        catalog=market_draw_catalog() if weekly else self.catalog
        if weekly:
            activity=catalog['activities'][str(lucky_id)]
            if (lingshi and self.lingshi_item_power is None) or self.mall.role['level']<activity['nLevelLimit']:
                raise PurchaseError('角色未解锁此抽取奖池')
            local=datetime.datetime.fromtimestamp(self.clock(),LOCAL_TIME)
            if not activity['sStartTime'].replace(',',' ')<=local.strftime('%Y-%m-%d %H:%M:%S')<=activity['sEndTime'].replace(',',' '):
                raise PurchaseError('抽取活动当前未开放')
        else:activity=self.activity(lucky_id)
        if not ssr_id or ssr_id not in (activity['nOneSSRId'],activity['nTenSSRId'],activity['nAnySSRId']):
            raise PurchaseError('神池奖池与活动不一致')
        cfg=catalog['configs'][str(ssr_id)]
        # 原常规单抽/十连发0，由配置给出次数；CustomSpin才发送实际抽数。
        if draw_num==0:draws=cfg['nOutputNum']
        elif 1<=draw_num<=200 and ssr_id==activity['nAnySSRId']:draws=draw_num
        else:raise PurchaseError('神池连续抽取次数或配置异常')
        cost,remainder=divmod(cfg['nItemNum']*draws,cfg['nOutputNum'])
        if not 1<=draws<=200 or remainder:raise PurchaseError('神池抽取次数或扣券比例异常')
        if cfg['eLimitType']not in ((2,) if weekly else (0,1)) or cfg['nBonusReward'] or cfg['nFreeNum'] or cfg['nWeekDiscount']:
            raise PurchaseError('神池配置含尚未恢复的附加规则')
        pool=proposed.fitting_lottery['pools'].setdefault(str(cfg['nPoolId']),
            dict(count=0,guarantee=[0]*5,groups={},special=0,extra=0))
        if weekly:
            counts=pool.setdefault('weeks',{}).setdefault(monday_of(local.date()),{})
            if sum(counts.values())+draws>cfg['nLimitNum']:raise PurchaseError('已达到每周抽取上限')
            counts[str(ssr_id)]=counts.get(str(ssr_id),0)+draws
        elif cfg['eLimitType']==1:
            day=datetime.datetime.fromtimestamp(self.clock(),LOCAL_TIME).date().isoformat()
            if pool.get('day')!=day:pool.update(day=day,daily=0)
            if pool['daily']+draws>cfg['nLimitNum']:raise PurchaseError('已达到本期神池每日抽取上限')
            pool['daily']+=draws
        self.mall.store._consume_exchange_items(proposed,cfg['nItemId'],cost)
        groups=catalog['groups'];outputs=[]
        fixed=dict(zip(cfg['nCountGuaranteeArray'],cfg['nCountGroupArray']))
        limits=list(zip(cfg['nGuaranteeArray'],cfg['eQualityArray']))
        for _ in range(draws):
            draw_weights=weights
            candidates=list(cfg['nOutputGroupArray'])
            # 当前捕获的神池组均为单项无条件奖励；整池核对后才扣券提交。
            if any(groups[str(g)]['eOutputType'] or groups[str(g)]['nCondition'] or
                   groups[str(g)]['bNoPutBack'] or groups[str(g)]['iLimitNum'] for g in candidates):
                raise PurchaseError('神池奖池含尚未恢复的条件')
            pool['count']+=1
            if not weekly:pool['special']+=1;pool['extra']+=1
            pool['guarantee']=[n+1 for n in pool['guarantee']]
            for record in pool['groups'].values():record[0]+=1
            due=[quality for count,quality in limits if pool['guarantee'][quality]>=count]
            if pool['count']in fixed:chosen=fixed[pool['count']]
            else:
                if due:
                    quality=max(due)
                    if lingshi=='point':
                        draw_weights=tuple(weight if groups[str(g)]['eQuality']==quality else 0
                                           for g,weight in zip(candidates,weights,strict=True))
                    else:
                        candidates=[g for g in candidates
                                    if groups[str(g)]['eQuality']==quality or
                                       not independent_pity and groups[str(g)]['eQuality']>quality]
                if not candidates:raise PurchaseError('神池保底奖池为空')
                if weekly and (not due or lingshi=='point'):
                    from native_lingshi_catalog import weighted_index
                    total=sum(draw_weights)
                    chosen=candidates[weighted_index(draw_weights,self.randbelow(total))]
                else:chosen=candidates[self.randbelow(len(candidates))]
            selected=[chosen]
            extra_id=cfg['iExtraGroupId'];extra_limit=cfg['iExtraGroupGuaNum']
            if extra_id and extra_limit and pool['extra']>=extra_limit and chosen!=extra_id:selected.append(extra_id)
            if len(outputs)+len(selected)>200:raise PurchaseError('神池抽取结果超过原协议上限')
            for group_id in selected:
                group=groups[str(group_id)];record=pool['groups'].setdefault(str(group_id),[0,0])
                first=int(record[1]==0);record[0]=0;record[1]+=1
                guid=self.grant(proposed,group['nRewardId'],catalog=catalog,lingshi=lingshi)
                quality=group['eQuality']
                if independent_pity:
                    if quality>=0:pool['guarantee'][quality]=0
                else:
                    for tier in range(quality+1):pool['guarantee'][tier]=0
                if group['bSpecialItem']:pool['special']=0
                if group_id==extra_id:pool['extra']=0
                outputs.append((group['nRewardId'],0,first,group_id,group['eQuality'],pool['count'],0,guid))
        return build_draw(lucky_id,ssr_id,draw_num,outputs)

    def claim(self,proposed,lucky_id):
        catalog=self.catalog
        if lucky_id==QIZHEN_ACTIVITY:
            catalog=qizhen_milestone_catalog()
            activity=catalog['activities'][str(lucky_id)]
        else:activity=self.activity(lucky_id)
        cfg=catalog['configs'][str(activity['nOneSSRId'])]
        pool=proposed.fitting_lottery['pools'].get(str(cfg['nPoolId']))
        count=0 if pool is None else pool['count']
        previous=proposed.fitting_lottery['claimed'].get(str(lucky_id),0)
        milestones=[(n,r)for n,r in zip(activity['nMilestoneCountArray'],activity['nMilestoneRewardArray'])if previous<n<=count]
        if not milestones:raise PurchaseError('尚无可领取的神池次数奖励')
        for _,reward in milestones:self.grant(proposed,reward,catalog=catalog)
        claimed=milestones[-1][0];proposed.fitting_lottery['claimed'][str(lucky_id)]=claimed
        return build_reward(lucky_id,claimed)

    def week_record(self,state,local,pool_id):
        week=monday_of(local.date())
        pool=state.fitting_lottery['pools'].get(pool_id,{})
        draws=sum(pool.get('weeks',{}).get(week,{}).values())
        thresholds,_=reward_thresholds(pool_id)
        record=pool.get('week_rewards',{}).get(week,dict(stages=[],cycle=thresholds[-1]))
        return week,draws,record

    def score_record(self,score_type=BOUND_LINGSHI_SCORE_TYPE):
        local=datetime.datetime.fromtimestamp(self.clock(),LOCAL_TIME)
        week,draws,record=self.week_record(self.mall.store.state,local,WEEKLY_SCORE_RULES[score_type]['pool'])
        reset=datetime.datetime.fromisoformat(week).replace(tzinfo=LOCAL_TIME)
        return draws,record['stages'],int(reset.timestamp()),record['cycle']

    def weekly_mail_rows(self,now,lifetime):
        rows=[]
        state=self.mall.store.state
        for rule in WEEKLY_SCORE_RULES.values():
            thresholds,cycle_step=reward_thresholds(rule['pool'])
            pool=state.fitting_lottery['pools'].get(rule['pool'],{})
            for week in pool.get('weeks',{}):
                start=datetime.datetime.fromisoformat(week).replace(tzinfo=LOCAL_TIME)
                end=start+datetime.timedelta(days=7)
                sent=int(end.timestamp())
                if not sent<=now<sent+lifetime or not WEEK_SCORE_WINDOW[0]<=end.strftime('%Y-%m-%d %H:%M:%S'):
                    continue
                _,draws,record=self.week_record(state,start,rule['pool'])
                attachments=Counter()
                for index,(threshold,(tid,amount)) in enumerate(zip(thresholds,rule['stages'],strict=True),1):
                    if threshold<=draws and index not in record['stages']:attachments[tid]+=amount
                cycles=max(0,(draws-record['cycle'])//cycle_step)
                if cycles:
                    tid,amount=rule['cycle']
                    attachments[tid]+=cycles*amount
                if not attachments:continue
                digest=hashlib.sha256(f"{rule['key']}-mail:{self.mall.actor}:{week}".encode()).digest()
                mail_id=(2<<48)|int.from_bytes(digest[:6],'big')
                status=pool.get('week_mail',{}).get(week,dict(read_at=0,claimed=False))
                rows.append(dict(status,id=mail_id,sender='系统',title=rule['title'],text=rule['text'],
                    sent=sent,expires=min(2**31-1,sent+lifetime),mail_template=rule['mail'],
                    ssr_week=(rule['pool'],week),event_key=rule['key'].replace('-','_'),
                    attachments=tuple(sorted(attachments.items())),
                    attachment_flags={tid:0 for tid in rule.get('unbound',()) if tid in attachments}))
        return rows

    def update_week_mail(self,proposed,row,now,claim):
        pool_id,week=row['ssr_week']
        pool=proposed.fitting_lottery['pools'][pool_id]
        record=pool.setdefault('week_mail',{}).setdefault(week,dict(read_at=0,claimed=False))
        granted=claim and not record['claimed']
        if granted:
            store=self.mall.store
            for tid,amount in row['attachments']:
                offer=Offer('fitting.mail.'+str(tid),tid,amount,'bound_points',0,row.get('attachment_flags',{}).get(tid,1))
                store._offer(offer);store._deliver(proposed,offer,1)
            record['claimed']=True
        if not record['read_at']:record['read_at']=max(now,row['sent'])
        return record,granted

    def claim_weekly_score(self,score_type,stage,cycle):
        local=datetime.datetime.fromtimestamp(self.clock(),LOCAL_TIME)
        store=self.mall.store
        rule=WEEKLY_SCORE_RULES[score_type]
        thresholds,cycle_step=reward_thresholds(rule['pool'])
        event=rule['key'].replace('-','_')
        try:
            stamp=local.strftime('%Y-%m-%d %H:%M:%S')
            if not WEEK_SCORE_WINDOW[0]<=stamp<=WEEK_SCORE_WINDOW[1]:
                raise PurchaseError('抽取奖池周奖励当前未开放')
            with transaction_lock(store):
                store.assert_current_save()
                proposed=copy.deepcopy(store.state)
                week,draws,record=self.week_record(proposed,local,rule['pool'])
                if 1<=stage<=len(thresholds) and cycle==0:
                    if stage in record['stages'] or draws<thresholds[stage-1]:
                        raise PurchaseError('周奖励未达成或已经领取')
                    tid,amount=rule['stages'][stage-1]
                    record['stages']=sorted([*record['stages'],stage])
                elif stage==0 and cycle==record['cycle']+cycle_step and cycle<=draws:
                    tid,amount=rule['cycle']
                    record['cycle']=cycle
                else:raise PurchaseError('循环档位无效或未达成')
                pool=proposed.fitting_lottery['pools'][rule['pool']]
                pool.setdefault('week_rewards',{})[week]=record
                offer=Offer('fitting.score.'+str(tid),tid,amount,'bound_points',0,int(tid not in rule.get('unbound',())))
                store._offer(offer);store._deliver(proposed,offer,1)
                store._commit(proposed)
        except (PurchaseError,OSError) as error:
            self.emit(event+'_score_rejected',actor=self.mall.actor,stage=stage,cycle=cycle,reason=str(error))
            return [build_score_claim(stage,ERROR,score_type=score_type)]
        self.mall._restore()
        self.emit(event+'_score_claimed',actor=self.mall.actor,stage=stage,cycle=cycle,template=tid,count=amount)
        return [*self.mall.snapshot_packets(),build_score_claim(stage,score_type=score_type)]

    def _confirmed_packets(self, mid, request, packet):
        try:
            self.mall._restore()
        except (ValueError, OSError) as error:
            self.emit('fitting_lottery_inventory_sync_failed', actor=self.mall.actor, reason=str(error))
        packets = []
        try:
            packets.extend(self.mall.snapshot_packets())
            if mid == DRAW_REQ and request[0] == PAINT_ACTIVITY:
                from native_hair_palette import snapshot
                packets.append(snapshot(self.mall.store.state))
            if mid == REWARD_REQ and request[0] == QIZHEN_ACTIVITY:
                packets.extend((self.mall.account(), self.mall.money()))
        except (ValueError, OSError) as error:
            self.emit('fitting_lottery_inventory_sync_failed', actor=self.mall.actor, reason=str(error))
        packets.append(packet)
        try:
            packets.extend(self.shop.condition_updates())
            packets.append(self.initial())
        except (ValueError, OSError) as error:
            self.emit('fitting_lottery_progress_sync_failed', actor=self.mall.actor, reason=str(error))
        return packets

    def handle_request(self,mid,inner):
        if mid==0x37de:
            result=self.shop.handle_request(mid,inner)
            return None if result is None else [*self.shop.condition_updates(),*result]
        if mid not in (INFO_REQ,DRAW_REQ,REWARD_REQ):return None
        _,request=decode_request(inner,self.mall.actor)
        if mid==INFO_REQ:
            with transaction_lock(self.mall.store):
                try:
                    self.mall.store.assert_current_save()
                    return [*self.shop.condition_updates(),self.initial()]
                except (PurchaseError,OSError):
                    return []
        token=self.nonce+'.'+hashlib.sha256(inner).hexdigest();store=self.mall.store
        weekly=mid==DRAW_REQ and request[0] in WEEKLY_DRAW_WEIGHTS
        with transaction_lock(store):
            try:
                store.assert_current_save()
                if weekly:previous=self.weekly_draw_receipts.get(token)
                else:
                    recorded=store.state.fitting_lottery['history'].get(token)
                    previous=bytes.fromhex(recorded) if recorded is not None else None
                if previous is not None:
                    return self._confirmed_packets(mid, request, previous)
                before=store.state
                proposed=copy.deepcopy(before)
                if not weekly and len(proposed.fitting_lottery['history'])>=4096:raise PurchaseError('神池抽取记录已满')
                packet=self.draw(proposed,*request)if mid==DRAW_REQ else self.claim(proposed,*request)
                if not weekly:proposed.fitting_lottery['history'][token]=packet.hex()
                if store.state is not before:raise PurchaseError('抽取期间角色存档已更新。')
                store.assert_current_save()
                store._commit(proposed)
                if weekly:self.weekly_draw_receipts[token]=packet
            except (PurchaseError,OSError)as error:
                self.emit('fitting_lottery_rejected',actor=self.mall.actor,request=request,reason=str(error))
                return [build_draw(*request,error=ERROR)if mid==DRAW_REQ else build_reward(request[0],0,error=ERROR)]
            policy=POLICY
            if mid==DRAW_REQ and request[0] in (PAINT_ACTIVITY,QIZHEN_ACTIVITY):policy='user-offline-progressive-lottery-v1'
            if mid==DRAW_REQ and request[0] in BOUND_LINGSHI_ACTIVITIES:policy='bound-lingshi-published-rates'
            if mid==DRAW_REQ and request[0] in POINT_LINGSHI_ACTIVITIES:policy='point-lingshi-published-rates'
            if mid==DRAW_REQ and request[0] in BOUND_WENXIN_ACTIVITIES:policy='bound-wenxin-published-rates'
            if mid==DRAW_REQ and request[0] in POINT_WENXIN_ACTIVITIES:policy='point-wenxin-published-rates'
            self.emit('fitting_lottery_committed',actor=self.mall.actor,opcode=mid,request=request,policy=policy)
            return self._confirmed_packets(mid, request, packet)
