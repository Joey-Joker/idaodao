"""Original fixed/self-choice boxes and approved offline draws, atomically."""
import copy,hashlib,secrets
from dataclasses import asdict,replace
from functools import cache
from family_league_rewards import VICTORY_GIFT_MODE
from gift_catalog import load_catalog,reward_grants
from gift_weighted_rules import TAMBOURINE_GIFT
from native_items import EquipmentItem,NormalItem,decode_use,build_result,build_used
from native_purchase_store import Offer,PurchaseError,MAX_RECEIPTS,MAX_LINES,MAX_MONEY,transaction_lock
import island_profit_state
import gift_generic_rules
import gift_pity_rules

WEIGHTED_MODES = ('native_weighted_normal', 'native_weighted_refreshing', gift_pity_rules.MODE, gift_generic_rules.MODE,
                  VICTORY_GIFT_MODE)

@cache
def runtime_catalog():
    return load_catalog()

class Gifts:
    def __init__(self,mall,role,nonce,emit,*,catalog=None,clock=None,randbelow=secrets.randbelow,island_profit_limit=None,
                 child_profile_hooks=None,timed_appearance=None,housing=None,lingshi_item_power=None):
        self.mall=mall;self.role=role;self.nonce=nonce;self.emit=emit;self.clock=mall.store.mono_clock if clock is None else clock
        self.catalog=runtime_catalog() if catalog is None else catalog;self.randbelow=randbelow
        self.island_profit_limit=island_profit_limit
        self.child_profile_hooks=child_profile_hooks
        self.timed_appearance=timed_appearance
        self.housing=housing
        self.lingshi_item_power=lingshi_item_power
        offline=[int(key) for key,row in self.catalog['items'].items() if row.get('mode')=='offline_equal_choice']
        selected=sum(row.get('mode')=='native_select' for row in self.catalog['items'].values())
        guaranteed=[int(key) for key,row in self.catalog['items'].items() if row.get('mode')=='offline_guaranteed_only']
        weighted=[int(key)for key,row in self.catalog['items'].items()if row.get('mode') in WEIGHTED_MODES]
        cached=[int(key)for key,row in self.catalog['items'].items()if row.get('mode')=='native_cached_random']
        nonrepeat=[int(key)for key,row in self.catalog['items'].items()if row.get('mode')in ('native_nonrepeat_fashion','native_nonrepeat_reward')]
        self.emit('gift_rules_initialized',actor=mall.actor,fixed=len(self.catalog['items'])-len(offline)-selected-len(guaranteed)-len(weighted)-len(cached)-len(nonrepeat),
                  offline=sorted(offline),selected=selected,guaranteed_only=sorted(guaranteed),weighted=sorted(weighted),cached_random=sorted(cached),nonrepeat=sorted(nonrepeat))

    @property
    def ready_at(self):return self.mall.store.state.gift_ready_at

    def _identified_lingshi(self,item,seed):
        from native_lingshi_catalog import RandomStream
        from native_lingshi_gold import identified_draw_reward

        try:
            extension=identified_draw_reward(item.template_id,RandomStream(seed),self.lingshi_item_power)
        except ValueError as error:
            raise PurchaseError(str(error)) from error
        return replace(item,lingshi=extension)

    def repair_legacy_lingshi_rewards(self):
        store=self.mall.store
        grants={f"use.{r['id']}.1.0":r['lingshi_reward'] for r in self.catalog['items'].values()
                if 'lingshi_reward' in r}
        targets=set(grants.values())
        with transaction_lock(store):
            state=store.state
            missing=[index for index,item in enumerate(state.items)
                     if type(item) is EquipmentItem and item.flags==1 and item.lingshi is None
                     and item.template_id in targets]
            if not missing:return
            issued={line['template_id'] for receipt in state.receipts.values() for line in store._receipt_lines(receipt)
                    if grants.get(line['product_id'])==line['template_id']
                    and (line['flags'],line['pack_count'],line['quantity'])==(1,1,1)}
            repairs=[index for index in missing if state.items[index].template_id in issued]
            if not repairs:return
            store.assert_current_save()
            proposed=copy.deepcopy(state)
            for index in repairs:
                item=proposed.items[index]
                seed=hashlib.sha256(f'lingshi-box-repair:{store.actor}:{item.guid}:{item.template_id}'.encode()).digest()
                proposed.items[index]=self._identified_lingshi(item,seed)
            store._commit(proposed)
            self.mall._restore()
            self.emit('legacy_lingshi_rewards_repaired',actor=store.actor,count=len(repairs))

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

    def _request_token(self,inner):
        # The header sequence distinguishes separate clicks with identical bodies.
        return 'gift.'+self.nonce+'.'+hashlib.sha256(inner).hexdigest()

    def _receipt_reply(self,request,previous):
        store=self.mall.store
        line=store._receipt_lines(previous)[0];_,source_id,source_bound,_=line['product_id'].split('.')
        source_id=int(source_id)
        try:
            store.assert_current_save()
        except (PurchaseError,OSError) as error:
            self.emit('gift_use_rejected',actor=store.actor,template_id=source_id,reason=str(error))
            return [build_result(request['action'],-120008,source_id,request['callback'])]
        replay_rule=self.catalog['items'][str(source_id)]
        pity=replay_rule.get('mode')==gift_pity_rules.MODE
        extra=[self.mall.money()]if (pity or replay_rule.get('mode')==gift_generic_rules.MODE
                                    or replay_rule.get('wallet_grants')or replay_rule.get('cached_wallets'))else[]
        if pity:extra.append(gift_pity_rules.snapshot(store.state.gift_pity))
        if 'charm_unlock' in replay_rule:
            from charm_reward_items import packets as charm_packets
            extra.extend([self.mall.money(), *charm_packets(store.state,replay_rule['charm_unlock'],now=store.wall_clock())])
        if any(g['currency']=='xiuwei'for g in replay_rule.get('wallet_grants',[])):
            from jingmai_protocol import build_xiuwei_sync
            extra.append(build_xiuwei_sync(store.state.wallets.get('xiuwei',0)))
        if 'head_print' in replay_rule:
            from native_head_print import initial as head_print_sync
            extra.extend(head_print_sync(store.state,store.wall_clock()))
        if 'avatar_frame' in replay_rule or 'card_background' in replay_rule:
            from native_avatar_frame import initial as avatar_frame_sync
            extra.extend(avatar_frame_sync(store.state,store.wall_clock()))
        if 'wallpaper' in replay_rule:
            from housing_wallpaper import notification
            extra.append(notification(store.state))
        if 'child_skill' in replay_rule:
            from child_protocol import build_full
            extra.append(build_full(store.state.children))
        if 'medal' in replay_rule:
            from native_medals import query_packet
            key=replay_rule['medal']['key']
            extra.append(query_packet(key,store.state.medals[key]))
        if 'photo_weather' in replay_rule:
            from native_photo_weather import sync
            extra.append(sync(store.state))
        if 'timed_appearance' in replay_rule:
            extra.extend(self.timed_appearance.sync())
        if 'villa_template' in replay_rule:
            from housing_template_books import snapshot as villa_snapshot
            extra.append(villa_snapshot(store.state))
        if 'villa_furniture' in replay_rule:
            from housing_furniture import warehouse_packet
            extra.extend((self.mall.money(),warehouse_packet(store.state.furniture,full=True)))
        if 'hair_palette' in replay_rule:
            from native_hair_palette import snapshot
            extra.append(snapshot(store.state))
        if 'tie_dye_pattern' in replay_rule:
            from native_fashion_tie_dye import pattern_sync
            extra.append(pattern_sync(store.state))
        if source_id == TAMBOURINE_GIFT:
            from wardrobe_achievements import refresh_packets
            extra.extend(refresh_packets(store.state,self.role['career'],gift_used=source_id,now=store.wall_clock()))
        return [*self.mall.snapshot_packets(),*extra,build_used(source_id,request['batch'] or 1,int(source_bound)),
                build_result(request['action'],0,source_id,request['callback'])]

    def replay_request(self,inner):
        previous=self.mall.store.state.receipts.get(self._request_token(inner))
        if previous is not None:
            return self._receipt_reply(decode_use(inner),previous)

    def handle_request(self,mid,inner):
        if mid==gift_pity_rules.QUERY:
            return gift_pity_rules.query(inner,self.mall.actor,self.mall.store.state.gift_pity)
        if mid!=0x3e80 or len(inner)<29 or inner[28] not in (3,7,8):return None
        request=decode_use(inner);actor=self.mall.actor
        if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('foreign gift request owner')
        token=self._request_token(inner)
        store=self.mall.store;previous=store.state.receipts.get(token)
        if previous is not None:
            return self._receipt_reply(request,previous)
        source=self.mall.items.bag.items.get((request['container'],request['position']))
        if type(source) is not NormalItem:return None
        if source.template_id == 9554053:
            from native_system_chat import build_system_chat
            self.emit('item_use_rejected', actor=actor, template_id=source.template_id, reason='flying_boost_consumer_pending')
            return [build_system_chat('一飞冲天的等级直升及配套奖励规则尚未接通，道具已保留。', server_time=int(store.wall_clock())),
                    build_result(request['action'], -120008, source.template_id, request['callback'])]
        if source.template_id in (18031387, 18031388):
            from native_system_chat import build_system_chat
            return [build_system_chat('名士堂计分尚未接通，道具已保留。', server_time=int(store.wall_clock())),
                    build_result(request['action'], -120008, source.template_id, request['callback'])]
        from child_skill_books import LEGACY_BOOKS, LEGACY_NOTICE
        if source.template_id in LEGACY_BOOKS:
            from native_system_chat import build_system_chat
            return [build_system_chat(LEGACY_NOTICE,server_time=int(store.wall_clock())),
                    build_result(request['action'],-120008,source.template_id,request['callback'])]
        from native_mall_catalog import SHIP_SAIL_PAINT
        if source.template_id == SHIP_SAIL_PAINT:
            from native_ship_refit import PAINT_USE_NOTICE
            from native_system_chat import build_system_chat
            return [build_system_chat(PAINT_USE_NOTICE, server_time=int(store.wall_clock())),
                    build_result(request['action'], -120008, source.template_id, request['callback'])]
        from career_transfer_rules import YANWU_BOX, YANWU_BOX_USE_NOTICE, YANWU_UNAVAILABLE
        if source.template_id == YANWU_BOX:
            from native_system_chat import build_system_chat
            self.emit('gift_use_rejected',actor=actor,template_id=source.template_id,reason=YANWU_UNAVAILABLE)
            return [build_system_chat(YANWU_BOX_USE_NOTICE,server_time=int(store.wall_clock())),
                    build_result(request['action'],-120008,source.template_id,request['callback'])]
        from native_mall_catalog import RALLY_ITEMS,RALLY_UNAVAILABLE,RALLY_USE_NOTICE
        if source.template_id in RALLY_ITEMS:
            from native_system_chat import build_system_chat
            self.emit('item_use_rejected',actor=actor,template_id=source.template_id,reason=RALLY_UNAVAILABLE)
            return [build_system_chat(RALLY_USE_NOTICE,server_time=int(store.wall_clock())),
                    build_result(request['action'],-120008,source.template_id,request['callback'])]
        from medal_calendar import item_use_issue
        if issue:=item_use_issue(source.template_id,store.wall_clock()):
            from native_system_chat import build_system_chat
            self.emit('gift_use_rejected',actor=actor,template_id=source.template_id,reason=issue)
            return [build_system_chat(issue,server_time=int(store.wall_clock())),
                    build_result(request['action'],-120008,source.template_id,request['callback'])]
        row=self.catalog['items'].get(str(source.template_id))
        if row is not None and isinstance(row.get('child_skill'),dict):
            row=dict(row,**row['child_skill'][str(self.role['career'])])
        if row is not None and 'level_variants'in row:
            row=next(v['rule']for v in row['level_variants']if v['min_level']<=self.role['level']<=v['max_level'])
        unsupported=self.catalog['unsupported'].get(str(source.template_id))
        if row is None and unsupported is None:return None
        reason=None;selections=[];is_select=row is not None and row.get('mode')=='native_select'
        simple=row is not None and row.get('mode')in('native_simple_rewards','native_reusable_wallet_rewards')
        pity=row is not None and row.get('mode')==gift_pity_rules.MODE
        weighted=row is not None and row.get('mode') in WEIGHTED_MODES
        cached=row is not None and row.get('mode')=='native_cached_random'
        nonrepeat=row is not None and row.get('mode')in ('native_nonrepeat_fashion','native_nonrepeat_reward')
        state_reward=row is not None and any(key in row for key in ('head_print','avatar_frame','card_background','wallpaper','child_skill','medal','photo_weather','footprint','bliss_flower','timed_appearance','hair_palette','villa_template','villa_furniture','tie_dye_pattern','charm_unlock'))
        supports_batch=is_select or simple or weighted or nonrepeat
        batch=request['batch'] or 1
        if row is None:reason=unsupported['reason']
        elif request['action']!=3:reason='batch_open_not_supported'
        elif supports_batch and not 1<=batch<=min(row['batch_max'],source.count):reason='selection_batch_out_of_bounds'
        elif not supports_batch and request['batch'] not in (0,1):reason='batch_open_not_supported'
        elif request['target_type']!=0 or any(request['target']):reason='unexpected_item_target'
        elif not is_select and (request['reward'] or request['slots'] or request['amounts']):reason='unexpected_target_or_choice'
        elif request['container']!=2:reason='not_in_bag'
        elif 'charm_genders' in row and int.from_bytes(bytes.fromhex(self.role['model'])[:4],'big') not in row['charm_genders']:reason='unsupported_gender'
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
            result=build_result(request['action'],-120008,source.template_id,request['callback'])
            if row is None:
                from gift_decoded_cached_rules import (
                    PENDING_SPECIAL_OFFER_BOXES,PENDING_WELCOME_GIFT,SPECIAL_OFFER_USE_NOTICE,
                    ZANHUA_GIFT,ZANHUA_GIFT_USE_NOTICE,
                )
                notice=None
                if source.template_id in PENDING_SPECIAL_OFFER_BOXES or source.template_id == PENDING_WELCOME_GIFT:
                    notice=SPECIAL_OFFER_USE_NOTICE
                elif source.template_id == ZANHUA_GIFT:
                    notice=ZANHUA_GIFT_USE_NOTICE
                if notice:
                    from native_system_chat import build_system_chat
                    return [build_system_chat(notice,server_time=int(store.wall_clock())),result]
            return [result]
        before=store.state
        proposed=copy.deepcopy(before)
        if len(proposed.receipts)>=MAX_RECEIPTS:return [build_result(request['action'],-120008,source.template_id,request['callback'])]
        original=next((i for i in proposed.items if i.guid==source.guid),None)
        if original!=source:raise ValueError('gift source differs from authoritative inventory')
        consumed=batch if row.get('consume_source',True)else 0
        if consumed:
            proposed.items.remove(source)
            if source.count>consumed:proposed.items.append(replace(source,count=source.count-consumed))
        entries=[];draw_results=[];drawn_wallets=[];source_bound=int(bool(source.flags&1) or row['binding'] in (1,2))
        child_profile=None
        replay_previous=None
        try:
            if 'charm_unlock' in row:
                from charm_reward_items import unlock as unlock_charm_reward
                drawn_wallets.extend(unlock_charm_reward(proposed,row['charm_unlock'],store.wall_clock()))
            if 'head_print' in row:
                from native_head_print import unlock
                unlock(proposed,row['head_print'],store.wall_clock())
            if 'avatar_frame' in row:
                from native_avatar_frame import unlock
                unlock(proposed)
            if 'card_background' in row:
                from native_avatar_frame import unlock_background
                unlock_background(proposed,store.wall_clock())
            if 'wallpaper' in row:
                from housing_wallpaper import unlock as unlock_wallpaper
                unlock_wallpaper(proposed,row['wallpaper'])
            if 'child_skill' in row:
                from child_skill_books import learn
                learn(proposed.children,row)
                from achievement_events import record_child_skill
                record_child_skill(proposed,row['child_skill'])
            if 'medal' in row:
                from native_medals import unlock as unlock_medal
                unlock_medal(proposed,row['medal'])
            if 'photo_weather' in row:
                from native_photo_weather import unlock as unlock_photo_weather
                unlock_photo_weather(proposed,row['photo_weather'])
            if any(key in row for key in ('footprint','bliss_flower','timed_appearance')):
                if self.timed_appearance is None:raise PurchaseError('装扮状态服务未就绪，道具未消耗。')
                self.timed_appearance.apply(proposed,row)
            if 'hair_palette' in row:
                from native_hair_palette import unlock as unlock_palette
                palette_rid=unlock_palette(store,proposed,row['hair_palette'])
            if 'tie_dye_pattern' in row:
                from native_fashion_tie_dye import unlock
                unlock(proposed,row['tie_dye_pattern'],row['pattern_duplicate_notice'])
            if 'villa_template' in row:
                from housing_template_books import unlock_template
                unlock_template(proposed,row['villa_template'])
            if 'villa_furniture' in row:
                from housing_template_books import unpack_furniture
                if self.housing is None:raise PurchaseError('别业仓库尚未就绪，图纸未消耗。')
                modified,refunds=unpack_furniture(self.housing,proposed,row['villa_furniture'])
                drawn_wallets.extend(refunds)
            if 'family_gold_weekly' in row:
                from family_gift_depot import open_gold
                open_gold(proposed,store.wall_clock(),row['family_gold_weekly'])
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
            elif nonrepeat:
                from gift_nonrepeat_rules import draw_nonrepeat
                planned,draw_results=draw_nonrepeat(row,store,self.randbelow,batch)
            elif pity:
                planned,draw_results,drawn_wallets=gift_pity_rules.draw(row,batch,proposed.gift_pity,self.randbelow)
            elif row.get('mode')==gift_generic_rules.MODE:
                planned,draw_results,drawn_wallets=gift_generic_rules.draw(row,store,self.randbelow)
            elif weighted:
                from gift_weighted_rules import draw_weighted
                planned,draw_results=draw_weighted(row,batch,proposed.treasure_gift_draws,self.randbelow)
                if 'league_victory_chapters' in row:
                    (grant, _), = planned
                    weapon, chapter, soul = row['league_victory_chapters'][grant['template_id']]
                    owned = proposed.shenbing['rows'].get(weapon)
                    part = owned['zhiliao'].get(chapter) if owned else None
                    if part is not None and part['level'] == 16:
                        planned = []
                        drawn_wallets.append(dict(currency='shenbing_soul', count=soul))
            elif cached:
                from gift_cached_random_rules import draw_cached
                planned,draw_results,drawn_wallets=draw_cached(row,self.randbelow,include_wallets=True)
            else:planned=[(g,batch if simple else 1) for g in row['grants']]
            if len(planned)>MAX_LINES or not (planned or row.get('wallet_grants') or weighted or cached or state_reward):
                raise PurchaseError('gift_reward_line_bound_exceeded')
            wallet_rewards=[dict(currency=g['currency'],count=g['count']*(batch if not weighted or g['batch_scaled']else 1))for g in row.get('wallet_grants',[])]
            wallet_rewards.extend(drawn_wallets)
            xiuwei_rewards=[reward for reward in wallet_rewards if reward['currency']=='xiuwei']
            if xiuwei_rewards:
                from pet_passive import max_effect
                rate=max_effect(proposed,'PST_XIUWEI_ADD_RATE')
                for reward in xiuwei_rewards:
                    reward['count']+=reward['count']*rate//100
            capacity_checks=row.get('wallet_capacity_checks',[])
            for check in capacity_checks:
                actual=sum(g['count']for g in wallet_rewards if g['currency']==check['currency'])
                required=max(check['required']*batch,actual)
                if not required:continue
                if not check['min_level']<=self.role['level']<=check['max_level']:raise PurchaseError('unrecovered_money_limit_level')
                if proposed.wallets.get(check['currency'],0)+required>check['maximum']:
                    if 'island_profit' in row:raise PurchaseError(island_profit_state.BALANCE_LIMIT_NOTICE)
                    raise PurchaseError(check.get('notice','reward_currency_capacity_exceeded'))
            if 'island_profit' in row:
                if self.island_profit_limit is None:raise PurchaseError('缺少角色宋钱利润上限')
                proposed.island_profit=island_profit_state.credit(proposed.island_profit,store.wall_clock(),
                    row['island_profit'],self.island_profit_limit())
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
                store._offer(offer);store._deliver(proposed,offer,quantity,fragment_reward=grant.get('fragment_reward'))
                if row.get('lingshi_reward')==offer.template_id:
                    proposed.items[-1]=self._identified_lingshi(proposed.items[-1],secrets.token_bytes(32))
                entries.append(dict(asdict(offer),quantity=quantity))
            # Currency-only uses still need a durable source identity for retry.
            marker=dict(asdict(Offer(f'use.{source.template_id}.{source_bound}.0',source.template_id,1,'points',0,source_bound)),quantity=batch)
            proposed.receipts[token]={'lines':entries or [marker]}
            now=self.clock()
            proposed.gift_ready_at={tid:deadline for tid,deadline in proposed.gift_ready_at.items()if deadline>now}
            if row['cooldown_ms']:proposed.gift_ready_at[source.template_id]=now+row['cooldown_ms']/1000
            # Commit before live-bag replacement or success packets. Failed IO,
            # capacity or validation retains the source untouched.
            with transaction_lock(store):
                store.assert_current_save()
                if store.state is not before:
                    if token in store.state.receipts:
                        replay_previous=store.state.receipts[token]
                    else:
                        raise PurchaseError('礼包使用期间角色存档已更新。')
                if replay_previous is None:
                    if 'child_skill' in row and self.child_profile_hooks is not None:
                        child_profile,proposed.powers=self.child_profile_hooks[0](proposed)
                    store._commit(proposed)
        except OSError as error:
            self.emit('gift_use_rejected',actor=actor,template_id=source.template_id,reason=str(error))
            return [build_result(request['action'],-120008,source.template_id,request['callback'])]
        except PurchaseError as error:
            self.emit('gift_use_rejected',actor=actor,template_id=source.template_id,reason=str(error))
            if str(error)=='nonrepeat_fashions_exhausted':
                from native_system_chat import build_system_chat
                return [build_system_chat('你已获得本礼包的全部奖励，礼包未消耗。',server_time=int(store.wall_clock())),
                    build_result(request['action'],-120008,source.template_id,request['callback'])]
            if any(key in row for key in ('avatar_frame','card_background','wallpaper','child_skill','medal','photo_weather','footprint','bliss_flower','timed_appearance','hair_palette','villa_template','villa_furniture','tie_dye_pattern')):
                from native_system_chat import build_system_chat
                return [build_system_chat(str(error),server_time=int(store.wall_clock())),
                        build_result(request['action'],-120008,source.template_id,request['callback'])]
            if (str(error) in (island_profit_state.BALANCE_LIMIT_NOTICE,island_profit_state.WEEKLY_LIMIT_NOTICE)
                or any(check.get('notice')==str(error) for check in row.get('wallet_capacity_checks',[]))):
                from native_system_chat import build_system_chat
                return [build_system_chat(str(error),server_time=int(store.wall_clock())),
                    build_result(request['action'],-120008,source.template_id,request['callback'])]
            return [build_result(request['action'],-120008,source.template_id,request['callback'])]
        if replay_previous is not None:
            return self._receipt_reply(request,replay_previous)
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
        if 'charm_unlock' in row:
            from charm_reward_items import packets as charm_packets
            extra.extend(charm_packets(store.state,row['charm_unlock'],acquired=not wallet_rewards,now=store.wall_clock()))
        if pity:extra.append(gift_pity_rules.snapshot(store.state.gift_pity))
        if 'head_print' in row:
            from native_head_print import initial as head_print_sync
            from native_system_chat import build_system_chat
            now=store.wall_clock()
            extra.extend(head_print_sync(store.state,now))
            extra.append(build_system_chat(row['head_print_notice'],server_time=int(now)))
        if 'avatar_frame' in row or 'card_background' in row:
            from native_avatar_frame import BACKGROUND_NOTICE, NOTICE, initial as avatar_frame_sync
            from native_system_chat import build_system_chat
            now=store.wall_clock()
            extra.extend(avatar_frame_sync(store.state,now))
            extra.append(build_system_chat(BACKGROUND_NOTICE if 'card_background' in row else NOTICE,server_time=int(now)))
        if 'photo_weather' in row:
            from native_photo_weather import NOTICE, sync
            from native_system_chat import build_system_chat
            extra.extend((sync(store.state), build_system_chat(NOTICE, server_time=int(store.wall_clock()))))
        if any(key in row for key in ('footprint','bliss_flower','timed_appearance')):
            extra.extend(self.timed_appearance.sync())
        if 'hair_palette' in row:
            from native_hair_palette import added
            extra.append(added(palette_rid,row['hair_palette']))
        if 'tie_dye_pattern' in row:
            from native_fashion_tie_dye import pattern_sync
            from native_system_chat import build_system_chat
            extra.extend((pattern_sync(store.state),build_system_chat(row['pattern_notice'],server_time=int(store.wall_clock()))))
        if 'villa_template' in row:
            from housing_template_books import snapshot as villa_snapshot
            from native_system_chat import build_system_chat
            extra.extend((villa_snapshot(store.state),build_system_chat(row['villa_notice'],server_time=int(store.wall_clock()))))
        if 'villa_furniture' in row:
            from housing_furniture import warehouse_packet
            extra.append(warehouse_packet(modified,full=False))
        if 'wallpaper' in row:
            from housing_wallpaper import notification
            extra.append(notification(store.state))
        if 'child_skill' in row:
            from child_protocol import build_skill_collection,build_skill_learn
            extra.extend((build_skill_learn(row['child_skill']),
                          build_skill_collection(store.state.children['skills']['collect_value'])))
            if child_profile is not None:
                extra.extend(self.child_profile_hooks[1](child_profile))
        if 'medal' in row:
            from native_medals import query_packet
            key=row['medal']['key']
            extra.append(query_packet(key,store.state.medals[key]))
        if any(g['currency']=='xiuwei'for g in row.get('wallet_grants',[])):
            from jingmai_protocol import build_xiuwei_sync
            extra.append(build_xiuwei_sync(store.state.wallets.get('xiuwei',0)))
        if source.template_id == TAMBOURINE_GIFT:
            from wardrobe_achievements import refresh_packets
            extra.extend(refresh_packets(store.state,self.role['career'],gift_used=source.template_id,now=store.wall_clock()))
        return [*self.mall.snapshot_packets(),*extra,build_used(source.template_id,batch,source_bound),
                build_result(request['action'],0,source.template_id,request['callback'])]
