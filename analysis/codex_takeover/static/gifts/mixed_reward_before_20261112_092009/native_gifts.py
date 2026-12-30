"""Original fixed/self-choice boxes and approved offline draws, atomically."""
import copy,hashlib,secrets
from dataclasses import asdict,replace
from gift_catalog import load_catalog,reward_grants
from native_items import NormalItem,decode_use,build_result,build_used
from native_purchase_store import Offer,PurchaseError,MAX_RECEIPTS,MAX_LINES,MAX_MONEY

class Gifts:
    def __init__(self,mall,role,nonce,emit,*,catalog=None,clock=None,randbelow=secrets.randbelow):
        self.mall=mall;self.role=role;self.nonce=nonce;self.emit=emit;self.clock=mall.store.mono_clock if clock is None else clock
        self.catalog=load_catalog() if catalog is None else catalog;self.randbelow=randbelow
        offline=[int(key) for key,row in self.catalog['items'].items() if row.get('mode')=='offline_equal_choice']
        selected=sum(row.get('mode')=='native_select' for row in self.catalog['items'].values())
        guaranteed=[int(key) for key,row in self.catalog['items'].items() if row.get('mode')=='offline_guaranteed_only']
        weighted=[int(key)for key,row in self.catalog['items'].items()if row.get('mode')=='native_weighted_normal']
        cached=[int(key)for key,row in self.catalog['items'].items()if row.get('mode')=='native_cached_random']
        self.emit('gift_rules_initialized',actor=mall.actor,fixed=len(self.catalog['items'])-len(offline)-selected-len(guaranteed)-len(weighted)-len(cached),
                  offline=sorted(offline),selected=selected,guaranteed_only=sorted(guaranteed),weighted=sorted(weighted),cached_random=sorted(cached))

    @property
    def ready_at(self):return self.mall.store.state.gift_ready_at

    @staticmethod
    def select_grants(row,request,batch=1):
        """Original UI indices are zero-based; no implicit first-option grant."""
        choices=row['choices']
        if row.get('choose_num')!=1:raise PurchaseError('unsupported_choice_count')
        if row.get('multi_select')==1:
            indices=request['slots'];amounts=request['amounts']
            if request['reward'] or not indices or len(indices)!=len(amounts) or len(indices)>20:
                raise PurchaseError('missing_or_conflicting_selection')
            if len(set(indices))!=len(indices):raise PurchaseError('duplicate_selection_index')
            if any(type(i)is not int or not 0<=i<len(choices) for i in indices):
                raise PurchaseError('selection_index_out_of_bounds')
            if any(type(n)is not int or not 0<=n<=batch for n in amounts) or sum(amounts)!=batch:
                raise PurchaseError('selection_count_must_equal_batch')
            selected=[(index,count) for index,count in zip(indices,amounts) if count]
        else:
            if request['slots'] or request['amounts']:raise PurchaseError('unexpected_selection_arrays')
            index=request['reward']
            if type(index)is not int or not 0<=index<len(choices):
                raise PurchaseError('selection_index_out_of_bounds')
            selected=[(index,batch)]
        result=[]
        for index,count in selected:
            choice=choices[index]
            if choice['index']!=index or not choice['grants']:raise PurchaseError('invalid_selection_rule')
            result.append(dict(choice,quantity=count))
        return result
    def handle_request(self,mid,inner):
        if mid!=0x3e80 or len(inner)<29 or inner[28] not in (3,7,8):return None
        request=decode_use(inner);actor=self.mall.actor
        if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('foreign gift request owner')
        # Include changing request-header sequence, so another real click with
        # an identical body consumes another box. Callback alone is not unique.
        token='gift.'+self.nonce+'.'+hashlib.sha256(inner).hexdigest()
        store=self.mall.store;previous=store.state.receipts.get(token)
        if previous is not None:
            line=store._receipt_lines(previous)[0];_,source_id,source_bound,_=line['product_id'].split('.')
            source_id=int(source_id)
            replay_rule=self.catalog['items'][str(source_id)]
            extra=[self.mall.money()]if replay_rule.get('wallet_grants')or replay_rule.get('cached_wallets')else[]
            if any(g['currency']=='xiuwei'for g in self.catalog['items'][str(source_id)].get('wallet_grants',[])):
                from jingmai_protocol import build_xiuwei_sync
                extra.append(build_xiuwei_sync(store.state.wallets.get('xiuwei',0)))
            return [*self.mall.snapshot_packets(),*extra,build_used(source_id,request['batch'] or 1,int(source_bound)),build_result(request['action'],0,source_id,request['callback'])]
        source=self.mall.items.bag.items.get((request['container'],request['position']))
        if type(source) is not NormalItem:return None
        row=self.catalog['items'].get(str(source.template_id))
        if row is not None and 'level_variants'in row:
            row=next(v['rule']for v in row['level_variants']if v['min_level']<=self.role['level']<=v['max_level'])
        unsupported=self.catalog['unsupported'].get(str(source.template_id))
        if row is None and unsupported is None:return None
        reason=None;selections=[];is_select=row is not None and row.get('mode')=='native_select'
        simple=row is not None and row.get('mode')in('native_simple_rewards','native_reusable_wallet_rewards')
        weighted=row is not None and row.get('mode')=='native_weighted_normal'
        cached=row is not None and row.get('mode')=='native_cached_random'
        batch=request['batch'] or 1
        if row is None:reason=unsupported['reason']
        elif request['action']!=3:reason='batch_open_not_supported'
        elif (is_select or simple or weighted) and not 1<=batch<=min(row['batch_max'],source.count):reason='selection_batch_out_of_bounds'
        elif not (is_select or simple or weighted) and request['batch'] not in (0,1):reason='batch_open_not_supported'
        elif request['target_type']!=0 or any(request['target']):reason='unexpected_item_target'
        elif not is_select and (request['reward'] or request['slots'] or request['amounts']):reason='unexpected_target_or_choice'
        elif request['container']!=2:reason='not_in_bag'
        elif self.role['level']<row['min_level'] or (row['max_level'] and self.role['level']>row['max_level']):reason='level_restricted'
        elif self.clock()<self.ready_at.get(source.template_id,0):reason='item_cooldown'
        if reason is None and is_select:
            try:selections=self.select_grants(row,request,batch)
            except PurchaseError as error:reason=str(error)
        if reason is None:
            from native_item_lifetime import initial_fields,activate
            try:
                activate(source,store.wall_clock())
                grants=[g for choice in selections for g in choice['grants']]if is_select else reward_grants(row)
                # Random pools are checked before drawing; unsupported timed
                # branches must not become a free reroll of the other rewards.
                for grant in grants:initial_fields(grant['template_id'],store.wall_clock())
            except ValueError as error:reason=str(error)
        if reason:
            self.emit('gift_use_rejected',actor=actor,template_id=source.template_id,reason=reason)
            return [build_result(request['action'],-120008,source.template_id,request['callback'])]
        proposed=copy.deepcopy(store.state)
        if len(proposed.receipts)>=MAX_RECEIPTS:return [build_result(request['action'],-120008,source.template_id,request['callback'])]
        original=next((i for i in proposed.items if i.guid==source.guid),None)
        if original!=source:raise ValueError('gift source differs from authoritative inventory')
        consumed=batch if row.get('consume_source',True)else 0
        if consumed:
            proposed.items.remove(source)
            if source.count>consumed:proposed.items.append(replace(source,count=source.count-consumed))
        entries=[];draw_results=[];drawn_wallets=[];source_bound=int(bool(source.flags&1) or row['binding'] in (1,2))
        try:
            if 'required_free_slots'in row:
                occupied={i.position for i in store.state.items if i.container==2 and i.position<store.state.bag_slots}
                if store.state.bag_slots-len(occupied)<row['required_free_slots']:
                    raise PurchaseError('gift_requires_free_bag_slots_before_consumption')
            if is_select:planned=[(grant,choice['quantity']) for choice in selections for grant in choice['grants']]
            elif row.get('mode')=='offline_equal_choice':
                choices=row['random_choices'];planned=[(g,1) for g in choices[self.randbelow(len(choices))]]
            elif row.get('mode')=='native_career':
                career=self.role['career']
                if career not in row['career_grants']:raise PurchaseError('unsupported_career')
                planned=[(g,1) for g in row['career_grants'][career]]
            elif row.get('mode')=='native_gender':
                gender=int.from_bytes(bytes.fromhex(self.role['model'])[:4],'big')
                if gender not in row['gender_grants']:raise PurchaseError('unsupported_gender')
                planned=[(g,1)for g in row['gender_grants'][gender]]
            elif weighted:
                planned=[(g,batch if g['batch_scaled']else 1)for g in row['grants']]
                for draw in row['weighted_draws']:
                    for _ in range(batch if draw['batch_scaled']else 1):
                        ticket=self.randbelow(draw['total_weight'])
                        for choice in draw['choices']:
                            if ticket<choice['weight']:break
                            ticket-=choice['weight']
                        planned.extend((g,1)for g in choice['grants'])
                        draw_results.append(dict(control_id=draw['control_id'],drop_id=choice['drop_id'],reward_id=choice['reward_id']))
            elif cached:
                from gift_cached_random_rules import draw_cached
                planned,draw_results,drawn_wallets=draw_cached(row,self.randbelow,include_wallets=True)
            else:planned=[(g,batch if simple else 1) for g in row['grants']]
            if not 0<=len(planned)<=MAX_LINES or not planned and not row.get('wallet_grants')and not(weighted or cached):raise PurchaseError('gift_reward_line_bound_exceeded')
            wallet_rewards=[dict(currency=g['currency'],count=g['count']*(batch if not weighted or g['batch_scaled']else 1))for g in row.get('wallet_grants',[])]
            wallet_rewards.extend(drawn_wallets)
            for check in row.get('wallet_capacity_checks',[]):
                if not check['min_level']<=self.role['level']<=check['max_level']:raise PurchaseError('unrecovered_money_limit_level')
                actual=sum(g['count']for g in wallet_rewards if g['currency']==check['currency'])
                required=max(check['required']*batch,actual)
                if proposed.wallets.get(check['currency'],0)+required>check['maximum']:
                    raise PurchaseError('reward_currency_capacity_exceeded')
            for grant in wallet_rewards:
                currency=grant['currency'];balance=proposed.wallets.get(currency,0)+grant['count']
                if balance>MAX_MONEY:raise PurchaseError('reward_balance_overflow')
                proposed.wallets[currency]=balance
            for index,(grant,quantity) in enumerate(planned):
                bound=grant['bound']
                if is_select and type(bound)is not bool:raise PurchaseError('Unknown explicit selection binding')
                if bound is None:bound=bool(source.flags&1) or row['binding'] in (1,2)
                if grant['binding'] is None and not bound:raise PurchaseError('Unknown reward binding')
                bound=bool(bound) or grant['binding']==2
                offer=Offer(f'use.{source.template_id}.{source_bound}.{index}',grant['template_id'],grant['count'],'points',0,int(bound))
                store._offer(offer);store._deliver(proposed,offer,quantity)
                entries.append(dict(asdict(offer),quantity=quantity))
            # Currency-only uses still need a durable source identity for retry.
            marker=dict(asdict(Offer(f'use.{source.template_id}.{source_bound}.0',source.template_id,1,'points',0,source_bound)),quantity=batch)
            proposed.receipts[token]={'lines':entries or [marker]}
            now=self.clock()
            proposed.gift_ready_at={tid:deadline for tid,deadline in proposed.gift_ready_at.items()if deadline>now}
            if row['cooldown_ms']:proposed.gift_ready_at[source.template_id]=now+row['cooldown_ms']/1000
            # Commit before live-bag replacement or success packets. Disk errors
            # propagate; capacity/validation errors retain the source untouched.
            store._commit(proposed)
        except PurchaseError as error:
            self.emit('gift_use_rejected',actor=actor,template_id=source.template_id,reason=str(error))
            return [build_result(request['action'],-120008,source.template_id,request['callback'])]
        self.mall._restore()
        self.emit('gift_opened',actor=actor,template_id=source.template_id,source_guid=str(source.guid),
            consumed=consumed,remaining=source.count-consumed,policy=row.get('mode','native_fixed'),
            selected_index=selections[0]['index'] if len(selections)==1 else None,
            selected_reward_id=selections[0]['reward_id'] if len(selections)==1 else None,
            wallet_rewards=wallet_rewards,weighted_draws=draw_results,
            binding_token_repair=row.get('binding_token_repair'),
            selections=[dict(index=c['index'],reward_id=c['reward_id'],quantity=c['quantity']) for c in selections],
            rewards=[{'template_id':e['template_id'],'count':e['pack_count']*e['quantity'],
                      'pack_count':e['pack_count'],'quantity':e['quantity'],'bound':e['flags']} for e in entries])
        extra=[self.mall.money()]if wallet_rewards else[]
        if any(g['currency']=='xiuwei'for g in row.get('wallet_grants',[])):
            from jingmai_protocol import build_xiuwei_sync
            extra.append(build_xiuwei_sync(store.state.wallets.get('xiuwei',0)))
        return [*self.mall.snapshot_packets(),*extra,build_used(source.template_id,batch,source_bound),
                build_result(request['action'],0,source.template_id,request['callback'])]
