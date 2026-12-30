"""Original-resource ShenBing transactions on the shared atomic role store.

Money2 uses the explicit offline policy: bound silver first, then silver.
No growth attributes, combat power or unsupported feature effects are invented.
"""
import copy,hashlib,time
from native_purchase_store import PurchaseError,MAX_MONEY,integer
from native_shenbing_catalog import default_catalog,ShenbingQuoteError
from shenbing_state import (MAX_HISTORY,validate_progress,result_from_packet,history_packet)
from shenbing_protocol import (ShenbingState,ZhiliaoState,decode_shenbing_request,
    build_shenbing_data,build_activate_response,build_shenbing_levelup_response,
    build_zhiliao_levelup_response,build_qls_toggle_response,build_zhuhun_response)

REQUESTS=frozenset((0x76c1,0x76c3,0x76c5,0x76c7,0x76ca,0x76cc))
UNSUPPORTED_EFFECTS=('m_nFxItemId','m_bFxActive','m_nBuffBehaviorId','m_nSkillDecoIdArray')


class Shenbing:
    def __init__(self,mall,role,nonce,emit,*,catalog=None,wall_clock=time.time,
                 on_change=None,prepare_profile=None,post_commit=None,rewards=None):
        """Callbacks do not own the transaction.

        prepare_profile(progress) is pure and returns (profile, HP/MP powers).
        With no prepare callback, saved powers remain unchanged. After commit,
        post_commit(profile) and on_change(progress) may return extra packets;
        callback exceptions are logged without denying an already saved upgrade.
        """
        if role.get('actor_id')!=mall.actor:raise ValueError('ShenBing role identity')
        if type(nonce) is not str or not nonce:raise ValueError('ShenBing session nonce')
        self.mall=mall;self.role=role;self.nonce=nonce;self.emit=emit
        self.catalog=catalog or default_catalog();self.wall_clock=wall_clock
        self.on_change=on_change;self.prepare_profile=prepare_profile;self.post_commit=post_commit
        self.rewards=rewards
        if 'shenbing_soul' not in mall.store.state.wallets:
            proposed=copy.deepcopy(mall.store.state);proposed.wallets['shenbing_soul']=0
            mall.store._commit(proposed);mall._restore()

    def initial(self):
        progress=self.mall.store.state.shenbing
        # Explicit wire0 clears the native resource cache's initial -1 sentinel
        # and enables real level1 quotes; saved progress remains sparse/owned.
        rows=self.catalog.snapshot_rows(progress)
        return build_shenbing_data(self.mall.actor,rows,qls_enabled=progress['qls_enabled'],
                                   last_toggle_time=progress['last_toggle'])

    def _response(self,request,metadata=None,*,error=0):
        row=metadata or {};action=request['action'];value=request['value']
        if action.startswith('activate_'):
            return build_activate_response(value,error=error,zhiliao=action=='activate_zhiliao')
        if action=='levelup_shenbing':
            return build_shenbing_levelup_response(value,row.get('dst_level',0),error=error)
        if action=='levelup_zhiliao':
            return build_zhiliao_levelup_response(value,row.get('dst_level',0),row.get('levelup_timestamp',0),error=error)
        progress=self.mall.store.state.shenbing
        if action=='toggle_qls':
            return build_qls_toggle_response(row.get('enabled',progress['qls_enabled']),
                                            row.get('timestamp',progress['last_toggle']),error=error)
        return build_zhuhun_response(row.get('enabled',progress['rows'].get(value,{}).get('zhuhun',0)),error=error)

    def _charge(self,proposed,plan):
        costs=plan['costs']
        total=integer(costs['silver_total'],0,MAX_MONEY,'ShenBing silver cost')
        soul=integer(costs['shenbing_soul'],0,MAX_MONEY,'ShenBing soul cost')
        bound=proposed.wallets.get('bound_silver',0);silver=proposed.wallets.get('silver',0)
        if total>bound+silver:raise PurchaseError('Insufficient ShenBing silver')
        if soul>proposed.wallets['shenbing_soul']:raise PurchaseError('Insufficient ShenBing soul')
        used_bound=min(total,bound)
        if used_bound:proposed.wallets['bound_silver']-=used_bound
        if total-used_bound:proposed.wallets['silver']-=total-used_bound
        proposed.wallets['shenbing_soul']-=soul
        for material in plan['materials']:
            tid=integer(material['template_id'],1,2**32-1,'ShenBing material')
            count=integer(material['count'],1,MAX_MONEY,'ShenBing material count')
            self.mall.store._item_currency('item.'+str(tid))
            self.mall.store._consume_exchange_items(proposed,tid,count)

    def _after_commit(self,profile):
        packets=[]
        callbacks=((self.post_commit,profile),
                   (self.on_change,copy.deepcopy(self.mall.store.state.shenbing)))
        for callback,value in callbacks:
            if callback is None:continue
            try:
                extra=callback(value)
                if extra is not None:
                    extra=list(extra)
                    if any(type(packet) is not bytes for packet in extra):raise ValueError('sync callback must return packets')
                    packets.extend(extra)
            except Exception as error:
                self.emit('shenbing_sync_callback_error',actor=self.mall.actor,error=str(error))
        return packets

    def _rejection_text(self,request,error):
        if isinstance(error,ShenbingQuoteError):
            details=error.details
            if error.code=='chapter_levels_required':
                name=self.catalog.shenbing[request['value']]['m_szShenBingName']
                return f"{name}升级条件：先将至少{details['required_count']}个注解升至{details['required_level']}级。"
            if error.code=='actor_level_required':return f"神兵升级需要角色达到{details['required']}级。"
            if error.code=='maximum_level':return '该神兵或注解已达到本版本最高等级。'
            if error.code=='cooldown_active':return '该神兵操作尚在冷却中。'
        return {'Insufficient ShenBing silver':'神兵升级所需碎银和银两不足。',
                'Insufficient ShenBing soul':'神兵升级所需神魄不足。',
                'Insufficient exchange items':'神兵升级材料不足，请按当前等级的材料需求补齐。'}.get(str(error))

    def handle_request(self,mid,inner):
        if mid not in REQUESTS:return None
        try:request=decode_shenbing_request(inner,self.mall.actor)
        except ValueError as error:
            self.emit('shenbing_invalid_request',actor=self.mall.actor,error=str(error));return []
        if request['mid']!=mid:
            self.emit('shenbing_invalid_request',actor=self.mall.actor,error='dispatch opcode mismatch');return []
        command={k:request[k] for k in ('action','value')}
        token='shenbing:'+hashlib.sha256(self.nonce.encode('utf-8')+b'\0'+bytes(inner)).hexdigest()
        store=self.mall.store;previous=store.state.shenbing_history.get(token)
        if previous is not None:
            if previous['command']!=command:raise PurchaseError('ShenBing request identity collision')
            self.mall._restore()
            return [*self.mall.snapshot_packets(),self.mall.money(),self.initial(),history_packet(previous)]
        profile=None
        try:
            if len(store.state.shenbing_history)>=MAX_HISTORY:raise PurchaseError('ShenBing history capacity reached')
            plan=self.catalog.quote(self.role,store.state.shenbing,request,self.wall_clock())
            validate_progress(plan['target'])
            # The one audited Peacock FX row is level-derived by the native
            # actor C9 consumer. Other unimplemented effects still fail before
            # any resources are charged.
            from native_shenbing_fx import fulfilled_flags
            fulfilled=fulfilled_flags(self.catalog,plan,store.state.shenbing,command)
            unsupported={name:plan['granted_flags'][name] for name in UNSUPPORTED_EFFECTS
                         if plan['granted_flags'].get(name) and name not in fulfilled and name!='m_nSkillDecoIdArray'}
            if unsupported:raise PurchaseError('Unsupported ShenBing granted effects: '+str(unsupported))
            granted_decorators=plan['granted_flags'].get('m_nSkillDecoIdArray',())
            from native_shenbing_runtime_support import conditional_skills
            runtime_profile_required=bool(granted_decorators or conditional_skills(plan['granted_skills']))
            if runtime_profile_required and self.prepare_profile is None:raise PurchaseError('ShenBing effects require prepared runtime profile')
            ack=self._response(request,plan['response'])
            result=result_from_packet(command,ack)
            proposed=copy.deepcopy(store.state)
            self._charge(proposed,plan)
            reward_id=integer(plan['granted_flags'].get('m_nRewardId',0),0,2**31-1,'ShenBing reward ID')
            grants=[]
            if reward_id:
                if self.rewards is None:
                    from native_shenbing_rewards import ShenbingRewards
                    self.rewards=ShenbingRewards()
                grants=self.rewards.deliver(store,proposed,reward_id)
            proposed.shenbing=copy.deepcopy(plan['target'])
            if self.prepare_profile is not None:
                profile,powers=self.prepare_profile(copy.deepcopy(proposed.shenbing))
                proposed.powers=copy.deepcopy(powers)
            if runtime_profile_required:
                from native_shenbing_runtime_support import validate_profile
                try:validate_profile(profile,proposed.shenbing,granted_decorators=granted_decorators,granted_skills=plan['granted_skills'])
                except ValueError as error:raise PurchaseError(str(error))from error
            proposed.shenbing_history[token]=dict(command=command,result=result)
            store._commit(proposed)
        except (ShenbingQuoteError,PurchaseError) as error:
            self.emit('shenbing_rejected',actor=self.mall.actor,command=command,reason=str(error))
            packets=[self._response(request,error=-1)]
            text=self._rejection_text(request,error)
            if text:
                from native_system_chat import build_system_chat
                packets.append(build_system_chat(text,server_time=int(self.wall_clock())))
            return packets
        # I/O failures propagate before restore/ACK. The store itself replaces
        # its live State only after durable os.replace has succeeded.
        self.mall._restore()
        extras=self._after_commit(profile)
        self.emit('shenbing_committed',actor=self.mall.actor,command=command,
                  source=plan['source'],costs=plan['costs'],materials=plan['materials'],rewards=grants)
        # C9 must introduce newly owned chapters before the C8 consumer runs.
        return [*self.mall.snapshot_packets(),self.mall.money(),self.initial(),ack,*extras]
