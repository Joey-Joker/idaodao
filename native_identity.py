"""Owned offline identity UI and atomic original-cost life gameplay.

Enabled only by a reviewed local rules file. Uninitialized roles get one original
level-cap vitality balance; subsequent login/map changes never refill it. The
continuous recovery uses the user's selected local rule: one percent of the
original capacity per minute, alongside recovered daily literal amounts.
"""
import copy,json,os,random,re,time,xml.etree.ElementTree as ET
from pathlib import Path
from native_items import NormalItem,EquipmentItem,response
from native_purchase_store import PurchaseError
from skill_protocol import request_body
from identity_catalog import IdentityCatalog
import identity_protocol as core_wire
import identity_core
import identity_cooking as cooking
import identity_cooking_protocol as cook_wire
import identity_craft_protocol as craft_wire
import identity_crafting as crafting
import identity_practice as practice
import identity_practice_protocol as practice_wire
import identity_performance as performance
import identity_activity_effects as activity_effects
import identity_performance_protocol as music_wire
import identity_vitality_items as vitality_items
from identity_transaction import IdentityTransaction
from identity_vitality_policy import player_schedule
from vitality_state import base_maximum,initialize,advance
from vitality_protocol import build_sync,build_change

HERE=Path(__file__).resolve().parent

def enabled(root):
    path=Path(root)/'offline_identity_rules.json'
    if not path.exists():return False
    doc=json.loads(path.read_text(encoding='utf8'))
    return doc.get('version')==1 and doc.get('enabled') is True and doc.get('policy')=='offline-original-cost-identity-v1'

def vitality_schedule():
    paths=list((HERE/'static/identity/resource_tables').glob('Data.Table.VitalityRestoreCfgTable_*.xml'))
    if len(paths)!=1:raise ValueError('Original vitality schedule missing/ambiguous')
    root=ET.fromstring(re.sub(r'\s+\[[^\]]+\]="[^"]*"','',paths[0].read_text(encoding='utf8')))
    return tuple((int(e.attrib['iRestoreTime']),int(e.attrib['iRestoreRate'])) for e in root.iter('m_Items') if 'iRestoreTime' in e.attrib)

class Identity:
    def __init__(self,coordinator,emit,*,clock=time.time,rng=None,terrain=None):
        self.c=coordinator;self.mall=coordinator.active[2];self.role=coordinator.role;self.emit=emit;self.clock=clock
        self.terrain=terrain
        self.catalog=IdentityCatalog();self.rng=rng or random.Random();self._base_schedule=vitality_schedule()
        self.tx=IdentityTransaction(self.mall,coordinator.session_nonce,schedule=self._base_schedule)
        self._next_poll=0
        self.performance=performance.initial_state()
        self._ensure()
        from native_identity_fishing import Fishing
        self.fishing=Fishing(self)
        from native_identity_atlas import Atlas
        from identity_atlas_context import AtlasContextProvider
        self.atlas_context=AtlasContextProvider(terrain) if callable(getattr(terrain,'enable_identity_context',None)) else None
        self.atlas=Atlas(self,self.atlas_context)
        from native_identity_contracts import Contracts
        self.contracts=Contracts(self,terrain=terrain)
        from native_identity_treasure import Treasure
        self.treasure=Treasure(self,terrain=terrain)
        from native_identity_assassination import Assassination
        self.assassination=Assassination(self,terrain=terrain)
        from native_identity_hunting import NativeHunting,approved_local_policy,local_material_reward
        self.hunting=NativeHunting(self,terrain=terrain,policy=approved_local_policy(),reward_resolver=local_material_reward)
        from native_identity_capture import create_native_capture
        self.capture=create_native_capture(self,self.hunting)
        from native_identity_cook_boxes import CookBoxes
        self.cook_boxes=CookBoxes(self)
        from native_identity_pets import NativePets
        from native_pet_shop import PortableShop
        from identity_ui_predicate_bridge import IdentityPredicateBridge
        self.pets=NativePets(self);self.predicates=IdentityPredicateBridge(terrain,clock=self.clock)
        self.pet_shop=PortableShop(self)
        from native_identity_supplies import Supplies
        self.supplies=Supplies(self)
        from native_identity_city import City
        from identity_city_scenery import CityScenery
        from native_identity_merchant import Merchant
        self.city=City(self,terrain=terrain);self.city_scenery=CityScenery(self.city)
        self.merchant=Merchant(self,terrain=terrain)
        from native_identity_music import Music
        self.music=Music(self)
    def city_scene(self,map_id=None):
        context=self.mall.store.state.travel.get('instance')
        return bool(context and context['plane_id']==202618 and context['map_id']==202618
            and self.c.instance_id==context['id'] and(map_id is None or map_id==202618))
    @property
    def state(self):return self.mall.store.state.identity
    @property
    def schedule(self):return player_schedule(self.mall.store.state,self._base_schedule)
    def gender(self):
        return {0:'SEX_MALE',1:'SEX_FEMALE',2:'SEX_LOLI'}[int.from_bytes(bytes.fromhex(self.role['model'])[:4],'big')]
    def _ensure(self):
        proposed=copy.deepcopy(self.mall.store.state);p=proposed.identity;changed=False;now=int(self.clock())
        if not p['core']:
            p['core']=identity_core.initial_core(self.role['level'],self.gender(),now,self.catalog);changed=True
        if not p['vitality']:
            cap=base_maximum(self.role['career'],self.role['level'])
            p['vitality']=initialize(self.role['career'],self.role['level'],now,current=cap,restore_sec=0,restore_count=0);changed=True
            p['activities']['vitality_seeded']=cap>0
        else:
            cap=base_maximum(self.role['career'],self.role['level'])
            if p['vitality']['maximum']!=cap:
                # First positive original capacity is the single initial seed;
                # later level/map/login changes never manufacture a refill.
                if cap>0 and p['activities'].get('vitality_seeded') is False:
                    p['vitality']['current']=cap;p['activities']['vitality_seeded']=True
                else:p['vitality']['current']=min(p['vitality']['current'],cap)
                p['vitality']['maximum']=cap
                if p['vitality']['current']>=cap:p['vitality']['next_restore']=2**32-1
                changed=True
        import identity_vitality_policy as recovery
        configured=recovery.configure(p['vitality'],now,player_schedule(proposed,self._base_schedule))
        if configured!=p['vitality']:p['vitality']=configured;changed=True
        if p['activities'].get('vitality_recovery_policy')!=recovery.metadata():
            p['activities']['vitality_recovery_policy']=recovery.metadata();changed=True
        exp_row=self.catalog.exp[self.role['level']];exp=p['core']['talent_exp']
        for field,source in (('max_exp','iExpMax'),('max_cost_exp','iCostMax')):
            if exp[field]!=int(exp_row[source]):exp[field]=int(exp_row[source]);changed=True
        if exp['exp']>exp['max_exp']:exp['exp']=exp['max_exp'];changed=True
        if not p['craft']:p['craft']=crafting.initial_state();changed=True
        from identity_craft_unlocks import authorize as authorize_craft
        authorized=authorize_craft(p['craft'])
        if authorized!=p['craft']:p['craft']=authorized;changed=True
        if not p['cooking']:p['cooking']={'recipes':{}};changed=True
        if not p['activities'].get('practice'):
            p['activities']['practice']=practice.initial_practice(now);changed=True
        music=performance.owned_music(p['core'],p['activities'].get('music',[]))['rows']
        if p['activities'].get('music')!=music:p['activities']['music']=music;changed=True
        if changed:
            self.mall.store._commit(proposed);self.mall._restore()
            self.emit('identity_initialized',actor=self.mall.actor,maximum=p['vitality']['maximum'],initial_balance='original-level-cap-once',
                      recovery='original-client-daily-literal-values',continuous_default=recovery.POLICY)
    def vitality_packet(self):return build_sync(**self.state['vitality'])
    def attribute_packets(self, *, force=True):
        from native_pet_shop import OPEN_ATTRIBUTE, SALE_ATTRIBUTE
        attributes = self.catalog.attributes(self.state['core']['identities'])
        shop_attributes = self.pet_shop.projected_attributes(attributes)
        if not force and shop_attributes == self.pet_shop.last_attributes:
            return []
        if not shop_attributes[0]:
            self.pet_shop.close()
        elif not shop_attributes[1]:
            self.pet_shop.sales.close()
        self.pet_shop.last_attributes = shop_attributes
        attributes[OPEN_ATTRIBUTE], attributes[SALE_ATTRIBUTE] = shop_attributes
        return [core_wire.attributes(attributes)]
    def core_packets(self):
        return [core_wire.initial(**self.state['core']),*self.attribute_packets()]
    def craft_packets(self):
        return [craft_wire.skill_book(crafting.book_rows(self.state['craft'])),craft_wire.proficiency(crafting.proficiency_rows(self.state['craft']))]
    def cooking_packet(self):return response(cook_wire.INFO_RSP,cook_wire.info_response(cooking.info_rows(self.state['cooking'])))
    def initial(self):
        self.mall.store.assert_current_save()
        self._recover(force_anchor=True)
        self.fishing.poll_replies() # Revoke a persisted round from an old scene.
        return [self.vitality_packet(),*self.core_packets(),*self.craft_packets(),self.cooking_packet(),
                practice_wire.initial(self.state['activities']['practice']['rows']),
                *self.atlas.initial(),
                *self.treasure.initial(),
                *self.assassination.initial(),
                *self.hunting.initial(),
                *self.cook_boxes.initial(),
                *self.pets.initial(),
                *self.city.initial(),*self.merchant.initial(),*self.music.initial(),
                *performance.owned_music(self.state['core'],self.state['activities']['music'])['packets']]
    def _recover(self,*,force_anchor=False):
        old=self.state['vitality'];new=advance(old,int(self.clock()),self.schedule)
        if new==old:return []
        if not force_anchor and new['current']==old['current'] and new['next_restore']==old['next_restore']:return []
        proposed=copy.deepcopy(self.mall.store.state);proposed.identity['vitality']=new
        self.mall.store._commit(proposed);self.mall._restore()
        delta=new['current']-old['current']
        self.emit('identity_vitality_recovered',actor=self.mall.actor,delta=delta,current=new['current'],maximum=new['maximum'])
        return [self.vitality_packet(),*([build_change(delta)] if delta else [])]
    def poll_replies(self):
        self.mall.store.assert_current_save()
        if self.atlas_context and self.c.scene_ready and self.c.npcs.scene:
            context=self.atlas_context.prime(self.c.npcs.scene,self.mall.actor,self.c.travel.location['map_id'])
            if context is not None and context['ok']:
                self.c.achievements.observe_context(context)
        if self.clock()<self._next_poll:return []
        self._next_poll=self.clock()+1
        packets=[*self._recover(),*self._music_reconcile(),*self.fishing.poll_replies(),
                *self.atlas.poll_replies(),*self.contracts.poll_replies(),*self.treasure.poll_replies(),
                *self.assassination.poll_replies(),*self.hunting.poll_replies(),*self.capture.poll_replies(),*self.pets.poll_replies(),
                *self.supplies.poll_replies(),*self.city.poll_replies(),*self.city_scenery.poll_replies(),*self.merchant.poll_replies(),*self.music.poll_replies()]
        self._publish_predicates();return [*packets,*self.attribute_packets(force=False)]
    def _publish_predicates(self):
        if not hasattr(self,'predicates'):return
        if not getattr(self.c,'npcs',None)or not getattr(self.c,'travel',None):return
        value=self.pets.capability()
        if value is None:self.predicates.revoke();return
        self.predicates.publish({k:value[k]for k in('scene','actor','map_id')},
            {k:value[k]for k in('can_add_pet','capacity','owned_count','cage_guids')})
    def _music_context(self):
        import identity_tools
        tool=next((i for i in self.mall.store.state.equipped if i.container==7 and i.position==3),None)
        if tool is None or not self.c.scene_ready:return None
        return dict(actor=self.mall.actor,scene=self.c.npcs.scene,dead=self.mall.store.state.powers[0][0]<=0,core=self.state['core'],
                    tool=dict(container=7,position=3,template_id=tool.template_id,guid=tool.guid,
                              actions=identity_tools.row(tool.template_id)['equipment']['characteristics']))
    def _music_reconcile(self):
        if self.performance['scope'] is None:return []
        q=performance.reconcile(self._music_context(),self.performance,int(self.clock()))
        self.performance=q['progress'];return q['packets']
    def close(self):
        self.pet_shop.close()
        q=performance.reconcile(None,self.performance,int(self.clock()))
        self.performance=q['progress']
        if self.atlas_context:self.atlas_context.close()
        packets=[*q['packets'],*self.fishing.close(),*self.atlas.close(),*self.contracts.close(),*self.treasure.close(),*self.assassination.close(),*self.capture.close(),*self.hunting.close(),*self.pets.close(),*self.supplies.close(),
                 *self.city.close(),*self.city_scenery.close(),*self.merchant.close(),*self.music.close()]
        self.predicates.revoke();return packets
    def owned_combat(self,mid,inner):
        return next((a for a in(self.contracts,self.treasure,self.assassination) if a.owns_request(mid,inner)),None)
    def owned_feedback(self,packets):
        return next((a for a in(self.contracts,self.treasure,self.assassination) if any(a.owns_feedback(p) for p in packets)),None)
    def _music(self,command):
        self._ready()
        q=performance.quote(self._music_context(),self.performance,command,int(self.clock()))
        self.performance=q['progress']
        return [*q['packets'],*performance.owned_music(self.state['core'],self.state['activities']['music'])['packets']] if command['action']=='music_mode' and command.get('pattern') in (1,2) else q['packets']
    def _body(self,mid,inner):
        body=request_body(mid,inner)
        if int.from_bytes(inner[16:24],'big')!=self.mall.actor:raise ValueError('Identity request owner mismatch')
        return body
    def _inventory(self, *, equipment=False):
        return [dict(container=i.container,slot=i.position,template_id=i.template_id,
                     amount=i.count if type(i)is NormalItem else 1,uid=i.guid,flags=i.flags)
                for i in self.mall.store.state.items
                if type(i)is NormalItem or equipment and type(i)is EquipmentItem]
    def _plan(self,new,**kwargs):
        return dict(expected_identity=copy.deepcopy(self.state),identity=new,**kwargs)
    def _commit(self,operation,command,inner,plan,*,now_ms=None):
        plan['weekly_level']=self.role['level']
        old_weekly_statistics=dict(self.mall.store.state.weekly_calendar['statistics'])
        old_weekly_week=self.mall.store.state.weekly_calendar['week']
        old=self.state['vitality']['current']
        prepare=getattr(self.c,'prepare_identity_profile',None) if operation.startswith('core_') else None
        if now_ms is None:now_ms=int(self.clock()*1000)
        if type(now_ms)is not int or now_ms<0:raise ValueError('Invalid identity transaction wall clock')
        music_change=(operation=='music_complete' and 'music_local_gain' in plan['identity']['activities'])
        if music_change or operation in ('music_gain_expire','music_gain_reconcile'):
            music_prepare=getattr(self.c,'prepare_music_profile',None)
            if not callable(music_prepare):raise ValueError('Music gains require prepared authoritative profile integration')
            prepare=lambda state:music_prepare(state,now_ms=now_ms)
        ack,new=self.tx.commit(operation,command,inner,plan,now_ms//1000,prepare=prepare)
        if any(p[4:8] == b'\x00\x00\x0c\x63' for p in ack):
            current, = self.attribute_packets()
            ack = [current if p[4:8] == b'\x00\x00\x0c\x63' else p for p in ack]
        elif operation.startswith('pet_'):
            ack = [*ack, *self.attribute_packets(force=False)]
        if not new:
            # Earlier delta packets must not visually refill spent arrows or
            # resurrect a tool's old slot after replaying a completed request.
            ack=[p for p in ack if int.from_bytes(p[4:8],'big')not in(0x3e82,0x3e83)]
        from native_items import build_update
        packets=[*ack,*self.mall.snapshot_packets(),*([build_update(self.mall.store.state.equipped)] if not new else []),self.mall.money(),self.vitality_packet()]
        if new and prepare is not None:packets.extend(self.c.sync_shenbing_profile(self.tx.prepared))
        delta=self.state['vitality']['current']-old
        if new and delta:packets.append(build_change(delta))
        weekly=self.mall.store.state.weekly_calendar
        if new and (weekly['week']!=old_weekly_week or weekly['statistics']!=old_weekly_statistics):
            packets.extend(self.c.calendar.weekly.packets(weekly))
        self.emit('identity_operation',actor=self.mall.actor,operation=operation,committed=new,vitality_delta=delta)
        self._publish_predicates()
        return packets
    def _ready(self):
        if not self.c.scene_ready or self.mall.store.state.powers[0][0]<=0:raise ValueError('Identity action requires living loaded player')
    def _core_action(self,command,inner):
        previous=self.tx.previous('core_'+command['action'],command,inner)
        if previous is not None:return [*[p for p in previous if p[4:8] != b'\x00\x00\x0c\x63'],
                                         *self.core_packets(),*self.mall.snapshot_packets(),self.mall.money()]
        if command['action']=='cancel':return self._reset(command,inner)
        role={'level':self.role['level'],'gender':self.gender()}
        q=identity_core.quote(role,self.state['core'],command,int(self.clock()),self.catalog)
        new=copy.deepcopy(self.state);new['core']=q['progress'];cost=q['costs'];grants=[];title_grants=[]
        live_identity=os.environ.get('TD_FAST_MOVEMENT')=='1'
        if q['effects'] and not callable(getattr(self.c,'prepare_identity_profile',None)):
            raise ValueError('Identity effects require prepared authoritative integration')
        for effect in q['effects']:
            kind=effect['type']
            if kind in ('ITE_LEARN_SKILL','ITE_ADD_SPELL_DECO'):continue # Prepared full profile validates native sources.
            if kind=='ITE_LEARN_CRAFT_SKILL':
                typ,level=effect['param1'],effect['param2']
                if not typ:continue
                from identity_craft_catalog import catalog
                catalog().skill(typ,level)
                row=new['craft']['skills'].setdefault(str(typ),{'level':level,'exp':0,'recipes':[]})
                row['level']=max(row['level'],level)
            elif kind=='ITE_LEARN_CRAFT_RECIPE':
                rid=effect['param1']
                if not rid:continue
                from identity_craft_catalog import catalog
                typ=catalog().recipe(rid)['skill_type'];row=new['craft']['skills'].get(str(typ))
                if row is None:raise ValueError('Recipe granted before original craft skill')
                if rid not in row['recipes']:row['recipes'].append(rid);row['recipes'].sort()
            elif kind=='ITE_ADD_ITEM':
                if not effect['param1'] or not effect['param2']:continue
                origin=effect.get('origin',command)
                key=':'.join(str(origin[k]) for k in ('identity_id','talent_id','talent_level'))+':'+str(effect['param1'])
                ledger=new['activities'].setdefault('entitlements',{})
                if key not in ledger:
                    grants.append({'template_id':effect['param1'],'amount':effect['param2'],'flags':int(effect['bind'])})
                    ledger[key]={'template_id':effect['param1'],'count':effect['param2']}
            elif kind=='ITE_ADD_TITLE' and live_identity:
                tid=effect['param1']
                if 1<=tid<1120 and tid not in title_grants:title_grants.append(tid)
            elif kind=='ITE_LEARN_MUSIC' or kind in performance.SUPPORTED_ACTIVITY_ATTRS:
                continue # Owned original song records and C63 free-play gate.
            elif kind in activity_effects.SUPPORTED_ACTIVITY_ATTRS:
                activity_effects.require_supported(effect,catalog=self.catalog)
            elif live_identity and kind.startswith(('ITAE_','ITDE_','ITDT_','ITDC_')):
                continue # 实时离线模式：允许学习全部原表身份天赋；ITAE属性已随0xC63同步。
            else:
                # UI attributes alone do not prove an activity's authoritative
                # cost/drop/trigger implementation. Do not charge for an effect
                # whose owning gameplay adapter has not been connected yet.
                raise ValueError('Identity activity effect not yet integrated: '+kind)
        music=performance.owned_music(new['core'],new['activities'].get('music',[]))
        new['activities']['music']=music['rows']
        import identity_reset as reset
        ledger=self.state['activities'].get('identity_credits')
        if command['action']in('learn','one_click_upgrade'):
            ledger=reset.append_learning(ledger,self.state['core'],new['core'],command,actual_talent_exp=cost['talent_exp'],
                receipt=self.tx.token('core_'+command['action'],inner),history=self.state['history'],catalog=self.catalog)
        else:ledger=reset.rebind_unchanged(ledger,self.state['core'],new['core'],history=self.state['history'],catalog=self.catalog)
        new['activities']['identity_credits']=ledger
        extra_plan={'title_grants':title_grants} if title_grants else {}
        plan=self._plan(new,costs={'silver_total':cost['money'],'xiuwei':cost['cultivation_exp']},template_costs=cost['items'],grants=grants,response=[*q['packets'],*music['packets']],**extra_plan)
        return self._commit('core_'+command['action'],command,inner,plan)
    def _reset(self,command,inner):
        import identity_reset as reset
        if (self.performance['scope']or self.fishing.state['session'].get('phase')in('casting','waiting','bitten','pulling')or
            self.contracts.state['arrest']['active']or self.contracts.state['escort']['active']or self.contracts.pending or
            self.treasure.state['active']or self.treasure.pending or self.assassination.state['active']or self.assassination.pending or
            self.atlas.state['pending']or self.atlas.waiting or self.capture.state['traps']or self.hunting.state['pending']):
            raise ValueError('请先结束当前身份玩法，再重置身份')
        q=reset.quote_reset(self.state['core'],self.state['activities'].get('identity_credits'),command,int(self.clock()),
            history=self.state['history'],catalog=self.catalog,cooldown_policy=reset.COOLDOWN_POLICY,
            stalled=bool(getattr(self.c,'identity_stalled',False)))
        new=copy.deepcopy(self.state);new['core']=q['progress'];new['activities']['identity_credits']=q['ledger']
        new['craft']=reset.reconcile_crafting(new['craft'],new['core'],self.catalog)
        from identity_craft_unlocks import authorize as authorize_craft
        new['craft']=authorize_craft(new['craft'])
        music=performance.owned_music(new['core'],new['activities'].get('music',[]));new['activities']['music']=music['rows']
        packets=self._commit('core_cancel',command,inner,self._plan(new,costs=q['costs'],template_costs=q['template_costs'],response=[*q['packets'],*music['packets']]))
        self.emit('identity_reset',refund_exp=q['refund_exp'],transfers=q['transfers'],policy=q['metadata'])
        return [*packets,*self.craft_packets()]
    def _cook(self,command,inner):
        previous=self.tx.previous('cook',command,inner)
        if previous is not None:return [*previous,self.cooking_packet(),*self.core_packets(),
            practice_wire.initial(self.state['activities']['practice']['rows']),*self.mall.snapshot_packets(),self.mall.money(),self.vitality_packet()]
        self._ready();inventory=self._inventory()
        if command['not_bound'] and any(i['flags']&1 for i in inventory if any(m['container']==i['container'] and m['slot']==i['slot'] for m in command['materials'])):
            raise ValueError('Bound ingredients cannot produce unbound food')
        chef=next((r for r in self.state['core']['identities'] if r['identity_id']==11 and r['identity_state']==2),None)
        talents={str(n['talent_id']):n['talent_level'] for n in chef['talents']} if chef else {}
        practice_state=self.state['activities']['practice']
        vital=advance(self.state['vitality'],int(self.clock()),self.schedule)
        q=cooking.quote_cook(self.state['cooking'],command,inventory,practice_level=practice_state['rows'][practice.COOK]['practice_level'],talents=talents,
                            vitality_current=vital['current'],money_current=self.mall.store.state.wallets.get('bound_silver',0))
        q=cooking.offline_award(q,self.state['cooking'])
        new=copy.deepcopy(self.state);new['cooking']=q['cooking_after']
        gongli=getattr(self.c,'profile',{}).get('_ratings',{}).get('gongli',0)
        progress=practice.quote_play(practice_state,new['core'],practice.COOK,q['vitality_cost'],int(self.clock()),gongli)
        if progress['metadata']['practice_gain']!=q['practice_gain']:raise ValueError('Cooking/practice original ratio mismatch')
        new['activities']['practice']=progress['practice_after'];new['core']=progress['core_after']
        replies=[response(cook_wire.COOK_RSP,cook_wire.cook_response(0,q['recipe_id'],q['recipe_prof_after'],products=[(r['template_id'],r['amount']) for r in q['grants']])),
                 response(cook_wire.PROF_SYNC,cook_wire.proficiency_sync(q['recipe_id'],q['recipe_prof_after'])),*progress['packets']]
        grants=[dict(r,flags=0 if command['not_bound'] else 1) for r in q['grants']]
        plan=self._plan(new,costs={'bound_silver':q['money_cost']},vitality_cost=q['vitality_cost'],consumes=q['consumes'],grants=grants,response=replies)
        return [*self._commit('cook',command,inner,plan),self.cooking_packet()]
    def _craft(self,command,inner):
        operation='craft_'+command['action']
        previous=self.tx.previous(operation,command,inner)
        if previous is not None:return [*previous,*self.craft_packets(),*self.mall.snapshot_packets(),self.mall.money()]
        self._ready()
        if command['action']=='vitality_exchange':raise ValueError('Original vitality/create-point rate not yet established')
        from identity_craft_catalog import catalog
        original=catalog();products=original.products(command['recipe_id'])
        total=sum(row['weight'] for row in products)
        # Manufacturing nMoneyType uses the original money array domain, not
        # shop COST_* aliases (native Mall.money publishes slots0/1).
        money_type=int(original.raw_recipe(command['recipe_id'])['nMoneyType'])
        currency={0:'silver',1:'bound_silver'}.get(money_type)
        if currency is None:raise ValueError('Original craft money domain not implemented')
        product_ticket=self.rng.randrange(total);chosen=None;end=0
        for product in products:
            end+=product['weight']
            if product_ticket<end:chosen=product;break
        if chosen is None:raise ValueError('Invalid original craft product ticket')
        import identity_craft_affixes as craft_affixes
        affix_tickets=None;luck_bonus=0
        recipe=original.recipe(command['recipe_id'])
        if recipe['raw'].get('bAffix')=='TRUE' and craft_affixes.is_equipment(chosen['template_id']):
            from pet_passive import max_effect
            effect=max_effect(self.mall.store.state,'PST_DOUBLE_AFFIX_PRODUCE')
            luck_bonus=craft_affixes.luck_bonus_percentage_points(effect)
            affix_tickets=craft_affixes.random_tickets(recipe['skill_type'],recipe['required_skill_level'],
                                                        chosen['template_id'],self.rng)
        q=crafting.quote_craft(self.state['craft'],command,self._inventory(equipment=True),ticket=product_ticket,
                              currencies={money_type:self.mall.store.state.wallets.get(currency,0)},
                              affix_tickets=affix_tickets,luck_bonus_percentage_points=luck_bonus)
        new=copy.deepcopy(self.state);new['craft']=crafting.apply_quote(new['craft'],q)
        grants=[]
        for product in q['grants']:
            grant={'template_id':product['template_id'],'amount':product['amount'],'flags':int(product['bound_required'])}
            for field in ('affixes','affix_additions','affix_reset_id'):
                if field in product:grant[field]=product[field]
            grants.append(grant)
        ack=craft_wire.craft_result(q['recipe_id'],grants[0]['template_id']) if command['action']=='craft' else craft_wire.manufacture_result(q['recipe_id'])
        plan=self._plan(new,costs={currency:sum(r['amount'] for r in q['money_costs'])},
                        consumes=q['consumes'],grants=grants,response=[ack])
        return [*self._commit(operation,command,inner,plan),*self.craft_packets()]
    def _tool_move(self,command,inner):
        import identity_tools as tools
        from native_items import build_update
        previous=self.tx.previous('tool_move',command,inner)
        if previous is not None:
            worn=[i for i in self.mall.store.state.equipped if i.container==7];occupied={i.position for i in worn}
            return [*[p for p in previous if int.from_bytes(p[4:8],'big')==0x3e81],*self.mall.snapshot_packets(),
                    build_update(worn,clear=[(7,i) for i in range(7) if i not in occupied])]
        self._ready()
        q=tools.quote(dict(self.role,core=self.state['core']),self.mall.store.state.items,self.mall.store.state.equipped,command,
                      bag_slots=self.mall.store.state.bag_slots,now=self.mall.store.wall_clock())
        return [*self._commit('tool_move',command,inner,self._plan(copy.deepcopy(self.state),**q)),*self._music_reconcile()]
    def _vitality_item(self,mid,inner):
        if mid!=0x3e80 or len(inner)<29 or inner[28]not in (3,7,8):return None
        from native_items import decode_use,build_result,build_used
        from cooldown_protocol import build_cooldown_instance,CooldownRow
        request=decode_use(inner)
        if int.from_bytes(inner[16:24],'big')!=self.mall.actor:return []
        command=dict(request,target=request['target'].hex())
        if self.tx.token('vitality_item',inner)in self.state['history']:
            try:previous=self.tx.previous('vitality_item',command,inner)
            except PurchaseError as error:
                self.emit('identity_vitality_item_rejected',reason=str(error));return []
            return [*previous,*self.mall.snapshot_packets(),self.vitality_packet()]
        item=next((i for i in self.mall.store.state.items if (i.container,i.position)==(request['container'],request['position'])),None)
        cat=vitality_items.Catalog()
        if type(item)is not NormalItem or str(item.template_id)not in cat.data['items']:return None
        try:
            previous=self.tx.previous('vitality_item',command,inner)
            if previous is not None:return [*previous,*self.mall.snapshot_packets(),self.vitality_packet()]
            self._ready()
            if request['action']!=3 or request['slots'] or request['amounts']:raise ValueError('活力药只支持单次自身使用')
            now=int(self.clock());vital=advance(self.state['vitality'],now,self.schedule)
            row=cat.row(item.template_id);lid=row['count_limit_id']
            limits={str(lid):cat.data['count_limits'][str(lid)]} if lid else {}
            periods={k:vitality_items.period_keys(now,r) for k,r in limits.items()}
            old=self.state['activities'].get('vitality_items',{})
            q=vitality_items.quote_use(old,self.role,dict(template_id=item.template_id,container=item.container,slot=item.position,count=item.count,uid=item.guid,flags=item.flags),
                    dict(amount=request['batch']or 1,target_type=request['target_type'],reward=request['reward']),
                    now_ms=int(self.clock()*1000),vitality_current=vital['current'],vitality_max=vital['maximum'],limits=limits,periods=periods,cd_unit_ms=1,catalog=cat)
            new=copy.deepcopy(self.state);new['activities']['vitality_items']=q['after']
            replies=[build_used(item.template_id,1,item.flags&1),build_result(3,0,item.template_id,request['callback']),
                     build_cooldown_instance([CooldownRow(2,item.template_id,q['cooldown_ms'],q['cooldown_ms'])])]
            plan=self._plan(new,vitality_restore=q['vitality_restore'],consumes=q['consumes'],response=replies)
            return [*self._commit('vitality_item',command,inner,plan),self.cook_boxes.counter_packet()]
        except ValueError as error:
            self.emit('identity_vitality_item_rejected',template_id=item.template_id,reason=str(error))
            return [build_result(request['action'],-120008,item.template_id,request['callback'])]
    def handle_request(self,mid,inner):
        # An owned set of treasure enemies shares the audited combat scheduler
        # with contracts; do not open two independent area-hit registries.
        from identity_contract_protocol import ESCORT_START
        cstate=self.contracts.state
        contract_busy=bool(cstate['arrest']['active'] or cstate['escort']['active'] or self.contracts.pending)
        treasure_busy=bool(self.treasure.state['active'] or self.treasure.pending)
        assassin_busy=bool(self.assassination.state['active'] or self.assassination.pending)
        if mid in ESCORT_START|{0x515f} and (treasure_busy or assassin_busy):
            from native_identity_contracts import wire
            command=wire.decode_request(mid,inner,self.mall.actor)
            self.emit('identity_contract_rejected',reason='finish_owned_treasure_first')
            return [wire.escort_result(0x4903,-1)] if mid in ESCORT_START else [wire.arrest_scalar(0x5160,-1)]
        if mid==0x4807 and (contract_busy or assassin_busy):
            from identity_treasure_protocol import single_result
            return [single_result(-120008)]
        if mid==0x4848 and (contract_busy or treasure_busy):
            import identity_assassination_protocol as asn_wire
            return [asn_wire.failure(asn_wire.decode_request(mid,inner,self.mall.actor),-120008)]
        if mid==0x3e80:
            for operation,adapter in (('capture_place',self.capture),('pet_adopt',self.pets)):
                if self.tx.token(operation,inner) in self.state['history']:
                    return adapter.handle_request(mid,inner)
            if self.tx.token('vitality_item',inner)in self.state['history']:
                return self._vitality_item(mid,inner)
        for adapter in(self.atlas,self.pets,self.capture,self.cook_boxes,self.contracts,self.treasure,self.assassination,self.hunting,self.city,self.merchant):
            result=adapter.handle_request(mid,inner)
            if result is not None:return result
        result=self._vitality_item(mid,inner)
        if result is not None:return result
        result=self.fishing.handle_request(mid,inner)
        if result is not None:return result
        if mid in music_wire.REQUESTS:return self.music.handle_request(mid,inner)
        if mid==0x3e80:
            import identity_tools as tools
            from native_items import build_result
            command=None
            try:
                command=tools.decode_request(mid,inner,self.mall.actor)
                if command is not None:return self._tool_move(command,inner)
            except ValueError as error:
                self.emit('identity_rejected',mid=mid,reason=str(error))
                return [build_result(1,-120008,0,command['callback'])] if command else []
        if mid==0x172:
            from skill_protocol import decode_cast_request
            from skill_support import build_cast_failure
            request=decode_cast_request(inner)
            if request['spell_id']==2123001:
                if int.from_bytes(inner[16:24],'big')!=self.mall.actor:return []
                try:return self._music(dict(action='music_mode',pattern=1))
                except ValueError as error:
                    self.emit('identity_skill_rejected',skill=2123001,reason=str(error))
                    return [build_cast_failure(2123001,request['request_flow'])]
            active={r['skill_id'] for r in getattr(self.c,'profile',{}).get('_identity_active_skills',())}
            if request['spell_id'] not in active:return None
            if int.from_bytes(inner[16:24],'big')!=self.mall.actor:return []
            from world_mob_combat import request_target,WorldCombatRejected
            try:target=request_target(request)
            except WorldCombatRejected:target=0
            if self.assassination.allows_activity_skill(request['spell_id'],target):return None
            self.emit('identity_skill_rejected',skill=request['spell_id'],reason='original_activity_context_handler_required')
            return [build_cast_failure(request['spell_id'],request['request_flow'])]
        if mid in core_wire.REQUESTS:
            command=None
            try:
                command=core_wire.decode_request(mid,inner,self.mall.actor);self._ready();return self._core_action(command,inner)
            except ValueError as error:
                self.emit('identity_rejected',mid=mid,reason=str(error))
                return [core_wire.failure(command,-120008)] if command else []
        if mid in craft_wire.REQUESTS:
            command=None
            try:
                command=craft_wire.decode_request(mid,inner,self.mall.actor);return self._craft(command,inner)
            except ValueError as error:
                self.emit('identity_rejected',mid=mid,reason=str(error))
                return [craft_wire.failure(command,-120008)] if command else []
        if mid not in (cook_wire.INFO_REQ,cook_wire.COOK_REQ,cook_wire.OPEN_BOX_REQ):return None
        try:
            body=self._body(mid,inner)
            if mid==cook_wire.INFO_REQ:
                cook_wire.parse_info_request(body);self.mall.store.assert_current_save()
                return [self.cooking_packet()]
            if mid==cook_wire.COOK_REQ:
                command=cook_wire.parse_cook_request(body);return self._cook(command,inner)
            command=cook_wire.parse_open_box_request(body)
            raise ValueError('Original Mingyu box selection/reward transaction not yet integrated')
        except ValueError as error:
            self.emit('identity_rejected',mid=mid,reason=str(error))
            if mid==cook_wire.COOK_REQ:return [response(cook_wire.COOK_RSP,cook_wire.cook_response(-120008))]
            if mid==cook_wire.OPEN_BOX_REQ:return [response(cook_wire.OPEN_BOX_RSP,cook_wire.open_box_response(-120008))]
            return []
