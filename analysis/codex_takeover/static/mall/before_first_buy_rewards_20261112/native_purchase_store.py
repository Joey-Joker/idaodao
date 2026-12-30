"""Atomic local bag + wallet purchase engine. No native packet assumptions.

Caller supplies audited item policies/offers and a real request identity.
It must use this store for subsequent inventory saves too, preserving receipts.
Unknown item kinds/effects are never guessed from template number ranges.
"""
from dataclasses import asdict,dataclass,replace,field
import copy,json,math,os,re,tempfile,time
from pathlib import Path
from functools import lru_cache
from native_items import NormalItem,EquipmentItem
import native_inventory_store as legacy
from shenbing_state import default_progress,validate_progress,decode_progress,encode_progress,validate_history
import cultivation_state
import travel_state
import identity_state
import skill_book_state
import fitting_lottery_state
import fashion_encore_state
import weekly_calendar_state
import actor_experience_state
import daily_calendar_state
import welfare_state
import membership_state
import monthly_welfare_state
import gift_cooldowns
import world_experience_state
import force_calendar_state
import force_reputation
import actor_activity_state
import force_completion_state
import renown_state
import force_ordinary_state
from original_bag_layout import ORDINARY_SLOTS,MAX_TOTAL_SLOTS,total_slots,valid_item_position,allocation_slots

SCHEMA='tianya-offline-purchases';VERSION=49;MAX_MONEY=2**63-1
MAX_BYTES=2*1024*1024;MAX_RECEIPTS=4096
MAX_LINES=350  # Native cart50 products, original bundles have at most7 item lines.

class PurchaseError(ValueError):pass

@dataclass(frozen=True)
class ItemPolicy:
    kind:str
    stack_limit:int=1
    durability:int=0
    allowed_flags:tuple=(0,)
    use_count:int=0

@dataclass(frozen=True)
class Offer:
    product_id:str
    template_id:int
    pack_count:int
    currency:str
    unit_price:int
    flags:int=0
    purchase_limit:int|None=None

@dataclass
class State:
    items:list
    powers:dict
    ready_at:dict
    wallets:dict
    receipts:dict
    next_guid:int=0x7000000000100000
    equipped:list=field(default_factory=list)
    fashion_owned:dict=field(default_factory=dict)
    fashion_sets:dict=field(default_factory=dict)
    fashion_active:int=0
    gm_history:dict=field(default_factory=dict)
    shenbing:dict=field(default_factory=default_progress)
    shenbing_history:dict=field(default_factory=dict)
    cultivation:dict=field(default_factory=cultivation_state.default_progress)
    cultivation_history:dict=field(default_factory=dict)
    travel:dict=field(default_factory=travel_state.default_progress)
    identity:dict=field(default_factory=identity_state.default_progress)
    bag_slots:int=ORDINARY_SLOTS
    installed_bags:list=field(default_factory=list)
    bag_expansion_history:dict=field(default_factory=dict)
    skill_books:dict=field(default_factory=dict)
    shenbing_runtime:dict=field(default_factory=dict)
    xinfa_fragments:list=field(default_factory=list)
    fitting_lottery:dict=field(default_factory=fitting_lottery_state.initial)
    fashion_encore:dict=field(default_factory=fashion_encore_state.initial)
    weekly_calendar:dict=field(default_factory=weekly_calendar_state.initial)
    actor_experience:dict=field(default_factory=actor_experience_state.initial)
    daily_calendar:dict=field(default_factory=daily_calendar_state.initial)
    welfare:dict=field(default_factory=welfare_state.initial)
    fashion_dyes:dict=field(default_factory=dict)
    membership:dict=field(default_factory=membership_state.initial)
    monthly_welfare:dict=field(default_factory=monthly_welfare_state.initial)
    gift_ready_at:dict=field(default_factory=dict)
    world_experience:dict=field(default_factory=world_experience_state.initial)
    force_calendar:dict=field(default_factory=force_calendar_state.initial)
    actor_activity:dict=field(default_factory=actor_activity_state.initial)
    force_completion:dict=field(default_factory=force_completion_state.initial)
    renown:dict=field(default_factory=renown_state.initial)
    force_ordinary:dict=field(default_factory=force_ordinary_state.initial)

def integer(n,lo,hi,label):
    if type(n) is not int or not lo<=n<=hi:raise PurchaseError('Invalid '+label)
    return n

def token(s,label,limit=128):
    if type(s) is not str or not 1<=len(s)<=limit or not re.fullmatch(r'[A-Za-z0-9_.:-]+',s):raise PurchaseError('Invalid '+label)
    return s

@lru_cache(maxsize=1)
def fish_templates():
    from identity_fishing_catalog import catalog
    return frozenset(int(r['nItemId']) for r in catalog().rows('Data.Table.Fish.FishTable','nFishId').values())

def row(item):
    if type(item) not in (NormalItem,EquipmentItem):raise PurchaseError('Unsupported item kind')
    values=asdict(item)
    if type(item)is NormalItem and not item.fish_weight:values.pop('fish_weight')
    if type(item)is NormalItem and item.pet_pro is None:values.pop('pet_pro')
    if type(item)is NormalItem and item.xinfa_fragment is None:values.pop('xinfa_fragment')
    if type(item)is NormalItem and item.affix_card is None:values.pop('affix_card')
    if not item.use_count:values.pop('use_count')
    if not item.expire_time:values.pop('expire_time')
    if not item.expire_duration:values.pop('expire_duration')
    return dict(kind='normal' if type(item) is NormalItem else 'equipment',**values)

class PurchaseStore:
    def __init__(self,path,actor,policies,*,initial_items=(),initial_equipped=(),initial_powers=None,initial_ready_at=None,
                 initial_wallets=None,wall_clock=time.time,mono_clock=time.monotonic):
        self.path=Path(path);self.actor=integer(actor,1,2**64-1,'actor');self.policies=dict(policies)
        self.wall_clock=wall_clock;self.mono_clock=mono_clock
        self.initial_equipped=list(initial_equipped)
        for tid,p in self.policies.items():
            integer(tid,1,2**32-1,'template');self._policy(p)
        raw=None
        try:
            with self.path.open('rb') as f:raw=f.read(MAX_BYTES+1)
        except FileNotFoundError:pass
        if raw is None:
            self.state=State(list(initial_items),copy.deepcopy(initial_powers or {0:(280,280),1:(500,500)}),
                dict(initial_ready_at or {}),dict(initial_wallets or {}),{},equipped=list(self.initial_equipped))
        else:
            if len(raw)>MAX_BYTES:raise PurchaseError('Purchase save exceeds size bound')
            try:doc=json.loads(raw.decode('utf-8'),object_pairs_hook=legacy.no_duplicate_keys)
            except (ValueError,UnicodeError) as e:raise PurchaseError('Malformed purchase save') from e
            if type(doc) is not dict:raise PurchaseError('Purchase save must be an object')
            if doc.get('schema')==legacy.SCHEMA:
                previous=legacy.decode(doc,self.actor,self.wall_clock(),self.mono_clock())
                self.state=State(previous.items,previous.powers,previous.ready_at,dict(initial_wallets or {}),{},equipped=list(self.initial_equipped))
            else:self.state=self._decode(doc)
        self._validate(self.state)

    def _policy(self,p):
        if type(p) is not ItemPolicy or p.kind not in ('normal','equipment'):raise PurchaseError('Unsupported policy')
        integer(p.stack_limit,1,65535,'stack limit');integer(p.durability,0,2**32-1,'durability')
        if p.kind=='equipment' and p.stack_limit!=1:raise PurchaseError('Equipment cannot stack')
        if type(p.allowed_flags) is not tuple or not p.allowed_flags:raise PurchaseError('Invalid flags policy')
        for f in p.allowed_flags:integer(f,0,255,'allowed flag')
        integer(p.use_count,0,32767,'initial use count')

    def _items(self,rows,*,equipped=False,legacy_bag=False,fragments=False,allow_fish_weight=True,allow_use_count=True,allow_pet_pro=True,allow_xinfa_fragment=True,allow_affix_card=True,allow_lifetime=True):
        if type(rows) is not list or len(rows)>(65536 if fragments else 128 if equipped else ORDINARY_SLOTS if legacy_bag else MAX_TOTAL_SLOTS):raise PurchaseError('Invalid equipment/bag size')
        result=[]
        for r in rows:
            if type(r) is not dict:raise PurchaseError('Invalid item row')
            values=dict(r);kind=values.pop('kind',None)
            if not allow_lifetime and ('expire_time'in values or 'expire_duration'in values):raise PurchaseError('Item lifetime requires purchase schema39')
            if not allow_affix_card and 'affix_card' in values:raise PurchaseError('Affix card extension requires purchase schema37')
            if not allow_xinfa_fragment and 'xinfa_fragment' in values:raise PurchaseError('Xinfa fragment extension requires purchase schema23')
            if not allow_pet_pro and 'pet_pro' in values:raise PurchaseError('Pet cage extension requires purchase schema18')
            if not allow_fish_weight and 'fish_weight' in values:raise PurchaseError('Fish weight requires current purchase schema')
            if not allow_use_count:
                if 'use_count' in values:raise PurchaseError('Use counters require purchase schema16')
                # Older schemas had no way to shoot/use these finite tools:
                # their common native counter was unconditionally encoded0.
                # Seed only original IdentityEquip tool templates once during
                # migration; version16 zero counters always remain depleted.
                from identity_tools import rows as original_tools
                tid=values.get('template_id');policy=self.policies.get(tid)
                if kind=='equipment' and tid in original_tools() and policy and policy.use_count:
                    values['use_count']=policy.use_count
            try:result.append({'normal':NormalItem,'equipment':EquipmentItem}[kind](**values))
            except (TypeError,KeyError) as e:raise PurchaseError('Malformed item row') from e
        if legacy_bag and any(type(i.position) is not int or not 0<=i.position<ORDINARY_SLOTS for i in result):raise PurchaseError('Invalid legacy ordinary bag position')
        return result

    def _validate(self,s):
        if not isinstance(s,State) or type(s.items) is not list or type(s.equipped) is not list or len(s.equipped)>128:raise PurchaseError('Invalid state')
        if type(s.xinfa_fragments)is not list or len(s.xinfa_fragments)>65536:raise PurchaseError('Invalid Dongjian container9 size')
        from native_bag_expansion import installed_capacity,validate_history as validate_bag_history
        try:
            if type(s.bag_slots) is not int or s.bag_slots!=installed_capacity(s.installed_bags):raise ValueError('Bag capacity does not match installed original bags')
            validate_bag_history(s.bag_expansion_history)
        except ValueError as error:raise PurchaseError(str(error)) from error
        if len(s.items)>total_slots(s.bag_slots):raise PurchaseError('Invalid expanded bag size')
        slots=set();guids=set()
        for item,is_equipped,is_installed,is_fragment in ([(i,False,False,False) for i in s.items]+
                [(i,True,False,False) for i in s.equipped]+[(i,False,True,False) for i in s.installed_bags]+
                [(i,False,False,True)for i in s.xinfa_fragments]):
            if is_equipped and type(item) is not EquipmentItem:raise PurchaseError('Only equipment may occupy equipment container')
            if is_fragment and (type(item)is not NormalItem or item.subtype!=13):raise PurchaseError('Only original Xinfa fragments may occupy container9')
            r=row(item);p=self.policies.get(item.template_id)
            integer(item.template_id,1,2**32-1,'template')
            if p is None or r['kind']!=p.kind:raise PurchaseError('Unknown item template or kind')
            integer(item.guid,1,2**64-1,'GUID');integer(item.position,0,65535 if is_fragment else 7 if is_installed else 255 if is_equipped else total_slots(s.bag_slots)-1,'position')
            if not is_equipped and not is_installed and not is_fragment and not valid_item_position(item,item.position,s.bag_slots):raise PurchaseError('Invalid original ordinary/special bag position')
            integer(item.flags,0,255,'flag')
            integer(item.use_count,0,p.use_count,'remaining item uses')
            integer(item.expire_time,0,2**32-1,'item expire time')
            integer(item.expire_duration,0,2**32-1,'item expire duration')
            containers=(9,) if is_fragment else (3,) if is_installed else (1,7,8,52) if is_equipped else (2,)
            if type(item.container) is not int or item.container not in containers or item.flags not in p.allowed_flags:raise PurchaseError('Container or binding policy')
            if item.container in (1,8):
                if item.lingshi is not None:raise PurchaseError('Invalid ordinary equipment slot/extension')
                if item.position>=16:
                    from native_equipment_catalog import catalog as equipment_catalog
                    try:appearance=equipment_catalog().row(item.template_id)
                    except ValueError as error:raise PurchaseError('Unknown physical appearance')from error
                    if (not appearance.get('legacy_appearance')or item.position not in appearance['allowed_slots']or item.container not in appearance['allowed_containers']or
                        not item.expire_time or item.expire_duration or not(item.flags&1)):raise PurchaseError('Invalid original physical appearance/clock')
            if item.container==7:
                from identity_tools import row as tool_row
                try:
                    resource=tool_row(item.template_id)
                    if item.lingshi is not None or item.position not in resource['equipment']['positions']:raise ValueError('Identity tool slot mismatch')
                except ValueError as error:raise PurchaseError('Invalid original identity equipment') from error
            if item.container==52:
                if item.lingshi is None or item.position>=12:raise PurchaseError('Invalid Lingshi equipment slot')
                from native_lingshi_catalog import tables,enum_slot,validate_template_item
                try:
                    validate_template_item(item.template_id,item.lingshi)
                    template=next(r for r in tables()['LingshiTable'] if int(r['iItemId'])==item.template_id)
                    if enum_slot(template['eSlotType'])!=item.position:raise ValueError('Lingshi slot mismatch')
                except (ValueError,StopIteration) as error:raise PurchaseError('Invalid original Lingshi slot/template') from error
            slot=(item.container,item.position)
            if slot in slots or item.guid in guids:raise PurchaseError('Duplicate GUID/slot')
            slots.add(slot);guids.add(item.guid)
            if p.kind=='normal':
                integer(item.count,1,p.stack_limit,'stack count')
                if item.subtype not in (0,1,13,15,17) or type(item.subtype) is not int:raise PurchaseError('Unsupported normal extension')
                if item.subtype==15:
                    from affix_card_item import validate_item
                    try:validate_item(item.template_id,item.affix_card)
                    except ValueError as error:raise PurchaseError(str(error))from error
                elif item.affix_card is not None:raise PurchaseError('Affix card data on unrelated normal extension')
                if item.subtype==13:
                    from xinfa_fragment_item import validate_item
                    try:
                        validate_item(item.template_id,item.xinfa_fragment)
                        if item.count!=1 or item.fish_weight or item.use_count:raise ValueError('Xinfa fragment must be an independent original extended item')
                    except ValueError as error:raise PurchaseError(str(error))from error
                elif item.xinfa_fragment is not None:raise PurchaseError('Xinfa fragment data on unrelated normal extension')
                if item.subtype==17:
                    from identity_pet_cage_extension import validate_item
                    try:
                        validate_item(item.template_id,item.pet_pro)
                        if item.count!=1 or item.fish_weight or item.use_count:raise ValueError('Pet cage must be an independent original extended item')
                        if any(item.pet_pro[k]!=self.actor for k in ('invitor_actor','acceptor_actor')):raise ValueError('Foreign local pet cage owner')
                    except ValueError as error:raise PurchaseError(str(error)) from error
                elif item.pet_pro is not None:raise PurchaseError('Pet data on non-pet normal extension')
                integer(item.fish_weight,0,2**31-1,'fish weight')
                if item.fish_weight:
                    if item.template_id not in fish_templates():raise PurchaseError('Weight on nonfish template')
            else:
                integer(item.durability,0,p.durability,'item durability')
                if item.lingshi is not None:
                    from lingshi_protocol import validate_item
                    try:validate_item(item.lingshi)
                    except ValueError as error:raise PurchaseError(str(error)) from error
        if type(s.wallets) is not dict:raise PurchaseError('Invalid wallets')
        for k,v in s.wallets.items():token(k,'currency',64);integer(v,0,MAX_MONEY,'balance')
        if type(s.receipts) is not dict or len(s.receipts)>MAX_RECEIPTS:raise PurchaseError('Receipt bound')
        for k,r in s.receipts.items():
            token(k,'request token')
            for line in self._receipt_lines(r):
                self._offer(Offer(**{a:line[a] for a in ('product_id','template_id','pack_count','currency','unit_price','flags','purchase_limit')}))
                integer(line['quantity'],1,65535,'receipt quantity')
        if type(s.fashion_owned) is not dict or len(s.fashion_owned)>20000:raise PurchaseError('Invalid owned fashion count')
        for fashion,expiry in s.fashion_owned.items():
            integer(fashion,1,2**31-1,'fashion ID');integer(expiry,0,2**31-1,'fashion expiry')
        if type(s.fashion_sets) is not dict or len(s.fashion_sets)>30:raise PurchaseError('Invalid fashion set count')
        from fashion_protocol import validate_set_wire
        for index,encoded in s.fashion_sets.items():
            integer(index,1,30,'fashion set index')
            # Native names are variable-length C strings on the wire. Only a
            # broad allocation guard belongs here; the audited codec owns all
            # precise size/name/adjustment bounds.
            if type(encoded) is not str or not 1<=len(encoded)<=8192 or len(encoded)%2 or not re.fullmatch('[0-9a-f]+',encoded):
                raise PurchaseError('Fashion set must be canonical lowercase hex')
            try:validate_set_wire(bytes.fromhex(encoded))
            except ValueError as error:raise PurchaseError('Invalid native fashion set wire') from error
        integer(s.fashion_active,0,30,'active fashion set')
        if s.fashion_active and s.fashion_active not in s.fashion_sets:raise PurchaseError('Active fashion set is not saved')
        from fashion_dye_state import validate as validate_dyes
        try:validate_dyes(s.fashion_dyes)
        except ValueError as error:raise PurchaseError('Invalid wardrobe dyes: '+str(error))from error
        integer(s.next_guid,1,2**64-1,'next GUID')
        if type(s.gm_history) is not dict or len(s.gm_history)>4096:raise PurchaseError('GM history capacity exceeded')
        for key,entry in s.gm_history.items():
            token(key,'GM request')
            if type(entry) is not dict or set(entry)!={'command','result'}:raise PurchaseError('Invalid GM history')
            if type(entry['command']) is not dict or type(entry['result']) is not dict:raise PurchaseError('Invalid GM record')
            if len(json.dumps(entry,allow_nan=False))>8192:raise PurchaseError('Oversized GM record')
        # 机制闭场与角色HP同事务校验；先验证实际资源结构。
        self._legacy_shell(s)
        try:
            validate_progress(s.shenbing);validate_history(s.shenbing_history)
            if type(s.shenbing_runtime)is not dict:raise ValueError('Invalid ShenBing combat runtime')
            if s.shenbing_runtime:
                from native_shenbing_combat_runtime import validate_runtime
                validate_runtime(s.shenbing_runtime,actor=self.actor)
            cultivation_state.validate_progress(s.cultivation);cultivation_state.validate_history(s.cultivation_history)
            from native_canpian import validate_saved as validate_canpian
            validate_canpian(s.cultivation['xinfa'],s.xinfa_fragments)
            travel_state.validate(s.travel,actor=self.actor,player_hp=s.powers[0][0])
            identity_state.validate_progress(s.identity)
            skill_book_state.validate(s.skill_books)
            fitting_lottery_state.validate(s.fitting_lottery)
            fashion_encore_state.validate(s.fashion_encore)
            weekly_calendar_state.validate(s.weekly_calendar)
            actor_experience_state.validate(s.actor_experience)
            daily_calendar_state.validate(s.daily_calendar)
            welfare_state.validate(s.welfare)
            world_experience_state.validate(s.world_experience)
            force_calendar_state.validate(s.force_calendar)
            force_reputation.validate_wallets(s.wallets)
            actor_activity_state.validate(s.actor_activity)
            force_completion_state.validate(s.force_completion)
            renown_state.validate(s.renown)
            force_ordinary_state.validate(s.force_ordinary)
            from actor_experience_rewards import validate_journals
            validate_journals(s,self.actor)
            membership_state.validate(s.membership)
            monthly_welfare_state.validate(s.monthly_welfare)
            gift_cooldowns.validate(s.gift_ready_at,self.mono_clock())
            if 'music_local_gain' in s.identity['activities']:
                from identity_music_local_gain import validate_state as validate_music_gain
                validate_music_gain(s.identity['activities']['music_local_gain'],actor=self.actor)
            if 'pet_propagation' in s.identity['activities']:
                from native_identity_pet_propagation import validate_state as validate_pet_propagation
                validate_pet_propagation(s.identity['activities']['pet_propagation'],actor=self.actor)
            if 'escort_local_supply' in s.identity['activities']:
                from identity_escort_local_supply import validate_state as validate_escort_supply
                validate_escort_supply(s.identity['activities']['escort_local_supply'],actor=self.actor)
        except ValueError as error:raise PurchaseError(str(error)) from error

    def _legacy_shell(self,s):
        wall=self.wall_clock();mono=self.mono_clock()
        if type(s.powers) is not dict or set(s.powers)not in({0,1},{0,1,4}) or any(type(k) is not int for k in s.powers):raise PurchaseError('Expected HP/MP with optional XP4 powers')
        if not math.isfinite(wall) or not math.isfinite(mono) or min(wall,mono)<0:raise PurchaseError('Invalid clock')
        cooldowns={}
        for tid,deadline in s.ready_at.items():
            if type(tid) is not int or tid not in legacy.COOLDOWNS or type(deadline) not in (int,float) or not math.isfinite(deadline) or deadline<0:raise PurchaseError('Invalid cooldown')
            remaining=max(0,deadline-mono)
            if remaining>legacy.COOLDOWNS[tid]+.001:raise PurchaseError('Cooldown bound')
            if remaining:cooldowns[str(tid)]=wall+remaining
        shell=dict(schema=legacy.SCHEMA,version=1,actor_id=self.actor,bag_slots=ORDINARY_SLOTS,saved_at=wall,
            items=[],powers={str(k):list(s.powers[k]) for k in (0,1)},cooldowns=cooldowns)
        legacy.decode(shell,self.actor,wall,mono)
        if 4 in s.powers:
            from native_power4 import validated_pair
            try:shell['powers']['4']=list(validated_pair(s.powers[4]))
            except ValueError as error:raise PurchaseError(str(error))from error
        return shell

    def _decode(self,d):
        expected={'schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns','wallets','receipts','next_guid'}
        if type(d) is not dict or d.get('schema')!=SCHEMA or type(d.get('version')) is not int or not 2<=d['version']<=VERSION:
            raise PurchaseError('Unsupported purchase schema')
        if d['version']>=3:expected.add('equipped')
        if d['version']>=4:expected.add('fashion_owned')
        if d['version']>=5:expected.update(('fashion_sets','fashion_active'))
        if d['version']>=6:expected.add('gm_history')
        if d['version']>=7:expected.update(('shenbing','shenbing_history'))
        if d['version']>=8:expected.update(('cultivation','cultivation_history'))
        if d['version']>=9:expected.add('travel')
        if d['version']>=15:expected.add('identity')
        if d['version']>=17:expected.update(('installed_bags','bag_expansion_history'))
        if d['version']>=20:expected.add('skill_books')
        if d['version']>=21:expected.add('shenbing_runtime')
        if d['version']>=23:expected.add('xinfa_fragments')
        if d['version']>=26:expected.add('fitting_lottery')
        if d['version']>=27:expected.add('fashion_encore')
        if d['version']>=28:expected.add('weekly_calendar')
        if d['version']>=29:expected.add('actor_experience')
        if d['version']>=30:expected.add('daily_calendar')
        if d['version']>=31:expected.add('welfare')
        if d['version']>=32:expected.add('fashion_dyes')
        if d['version']>=33:expected.add('membership')
        if d['version']>=34:expected.add('monthly_welfare')
        if d['version']>=41:expected.add('gift_cooldowns')
        if d['version']>=42:expected.add('world_experience')
        if d['version']>=43:expected.add('force_calendar')
        if d['version']>=44:expected.add('actor_activity')
        if d['version']>=45:expected.add('force_completion')
        if d['version']>=46:expected.add('renown')
        if d['version']>=47:expected.add('force_ordinary')
        if set(d)!=expected:raise PurchaseError('Invalid purchase schema fields')
        if d['actor_id']!=self.actor or type(d['actor_id']) is not int:raise PurchaseError('Foreign actor save')
        shell={k:d[k] for k in ('actor_id','bag_slots','saved_at','powers','cooldowns')}
        if type(shell['powers'])is not dict or set(shell['powers'])not in({'0','1'},{'0','1','4'}):raise PurchaseError('Expected HP/MP with optional XP4 powers')
        has_xp4='4'in shell['powers'];xp4=shell['powers'].get('4');shell['powers']={k:shell['powers'][k]for k in('0','1')}
        if d['version']>=17:shell['bag_slots']=ORDINARY_SLOTS
        shell.update(schema=legacy.SCHEMA,version=1,items=[])
        previous=legacy.decode(shell,self.actor,self.wall_clock(),self.mono_clock())
        if has_xp4:
            from native_power4 import validated_pair
            if type(xp4)is not list:raise PurchaseError('Invalid saved XP4 pair')
            try:previous.powers[4]=validated_pair(xp4)
            except ValueError as error:raise PurchaseError(str(error))from error
        equipped=self._items(d['equipped'],equipped=True,allow_fish_weight=d['version']>=15,allow_use_count=d['version']>=16,allow_pet_pro=d['version']>=18,allow_xinfa_fragment=d['version']>=23,allow_affix_card=d['version']>=37,allow_lifetime=d['version']>=39) if d['version']>=3 else list(self.initial_equipped)
        if d['version']<40 and (len(equipped)>64 or any(item.container in(1,8)and item.position>=16 for item in equipped)):raise PurchaseError('Physical appearance equipment requires purchase schema40')
        if d['version']<15 and any(i.container==7 for i in equipped):raise PurchaseError('Identity tools require current purchase schema')
        owned=self._integer_map(d['fashion_owned'],'owned fashion') if d['version']>=4 else {}
        sets=self._integer_map(d['fashion_sets'],'fashion sets') if d['version']>=5 else {}
        active=d['fashion_active'] if d['version']>=5 else 0
        try:
            shenbing=decode_progress(d['shenbing']) if d['version']>=7 else default_progress()
            membership=membership_state.decode(d['membership'],d['version'])if d['version']>=33 else membership_state.initial()
            travel=travel_state.migrate_progress(d.get('travel',travel_state.default_progress()),d['version'],
                actor=self.actor,player_hp=previous.powers[0][0])
            gift_ready=gift_cooldowns.decode(d['gift_cooldowns'],d['saved_at'],self.wall_clock(),self.mono_clock())if d['version']>=41 else{}
            ordinary=force_ordinary_state.migrate(d['force_ordinary'],d['version'])if d['version']>=47 else force_ordinary_state.initial()
        except ValueError as error:raise PurchaseError(str(error)) from error
        return State(self._items(d['items'],legacy_bag=d['version']<14,allow_fish_weight=d['version']>=15,allow_use_count=d['version']>=16,allow_pet_pro=d['version']>=18,allow_xinfa_fragment=d['version']>=23,allow_affix_card=d['version']>=37,allow_lifetime=d['version']>=39),previous.powers,previous.ready_at,d['wallets'],d['receipts'],d['next_guid'],equipped,owned,sets,active,d.get('gm_history',{}),shenbing,d.get('shenbing_history',{}),
                     cultivation_state.migrate_progress(d['cultivation'],d['version'])if d['version']>=8 else cultivation_state.default_progress(),d.get('cultivation_history',{}),
                     travel,
                     d.get('identity',identity_state.default_progress()),
                     d['bag_slots'] if d['version']>=17 else ORDINARY_SLOTS,
                     self._items(d['installed_bags'],allow_pet_pro=d['version']>=18,allow_xinfa_fragment=d['version']>=23,allow_affix_card=d['version']>=37,allow_lifetime=d['version']>=39) if d['version']>=17 else [],
                     d.get('bag_expansion_history',{}),d.get('skill_books',{}),d.get('shenbing_runtime',{}),
                     self._items(d['xinfa_fragments'],fragments=True,allow_affix_card=d['version']>=37,allow_lifetime=d['version']>=39)if d['version']>=23 else [],
                     d['fitting_lottery']if d['version']>=26 else fitting_lottery_state.initial(),
                     d['fashion_encore']if d['version']>=27 else fashion_encore_state.initial(),
                     d['weekly_calendar']if d['version']>=28 else weekly_calendar_state.initial(),
                     d['actor_experience']if d['version']>=29 else actor_experience_state.initial(),
                     d['daily_calendar']if d['version']>=30 else daily_calendar_state.initial(),
                     d['welfare']if d['version']>=31 else welfare_state.initial(),
                     self._integer_map(d['fashion_dyes'],'fashion dyes')if d['version']>=32 else {},
                     membership,
                     d['monthly_welfare']if d['version']>=34 else monthly_welfare_state.initial(),gift_ready,
                     d['world_experience']if d['version']>=42 else world_experience_state.initial(),
                     d['force_calendar']if d['version']>=43 else force_calendar_state.initial(),
                     d['actor_activity']if d['version']>=44 else actor_activity_state.initial(),
                     d['force_completion']if d['version']>=45 else force_completion_state.initial(),
                     d['renown']if d['version']>=46 else renown_state.initial(),
                     ordinary)

    def _integer_map(self,value,label):
        if type(value) is not dict:raise PurchaseError('Invalid '+label+' map')
        result={}
        for key,v in value.items():
            if type(key) is not str or not 1<=len(key)<=10 or not key.isascii() or not key.isdecimal():raise PurchaseError('Invalid '+label+' key')
            k=int(key)
            if str(k)!=key:raise PurchaseError('Noncanonical '+label+' key')
            result[k]=v
        return result

    def _commit(self,s):
        self._validate(s);doc=self._legacy_shell(s)
        doc.update(schema=SCHEMA,version=VERSION,items=sorted(map(row,s.items),key=lambda r:r['position']),
                   equipped=sorted(map(row,s.equipped),key=lambda r:r['position']),
                   fashion_owned={str(k):v for k,v in sorted(s.fashion_owned.items())},
                   fashion_sets={str(k):v for k,v in sorted(s.fashion_sets.items())},fashion_active=s.fashion_active,
                   wallets=s.wallets,receipts=s.receipts,next_guid=s.next_guid,gm_history=s.gm_history,
                   shenbing=encode_progress(s.shenbing),shenbing_history=s.shenbing_history,
                   cultivation=s.cultivation,cultivation_history=s.cultivation_history,travel=s.travel,identity=s.identity,
                   bag_slots=s.bag_slots,installed_bags=sorted(map(row,s.installed_bags),key=lambda r:r['position']),
                   bag_expansion_history=s.bag_expansion_history,skill_books=s.skill_books,shenbing_runtime=s.shenbing_runtime,
                   xinfa_fragments=sorted(map(row,s.xinfa_fragments),key=lambda r:r['position']),
                   fitting_lottery=s.fitting_lottery,fashion_encore=s.fashion_encore,weekly_calendar=s.weekly_calendar,
                   actor_experience=s.actor_experience,daily_calendar=s.daily_calendar,welfare=s.welfare,
                   fashion_dyes={str(k):v for k,v in sorted(s.fashion_dyes.items())},membership=s.membership,monthly_welfare=s.monthly_welfare,
                   gift_cooldowns=gift_cooldowns.encode(s.gift_ready_at,doc['saved_at'],self.mono_clock()),world_experience=s.world_experience,
                   force_calendar=s.force_calendar,actor_activity=s.actor_activity,force_completion=s.force_completion,
                   renown=s.renown,force_ordinary=s.force_ordinary)
        data=(json.dumps(doc,ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode('utf-8')
        if len(data)>MAX_BYTES:raise PurchaseError('Purchase save exceeds size bound')
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent,prefix=self.path.name+'.',suffix='.tmp',delete=False) as f:
                temp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
            legacy.atomic_replace(temp,self.path);temp=None
        finally:
            if temp is not None:
                try:temp.unlink()
                except OSError:pass
        self.state=s

    def inventory_proposal(self,items,powers,ready_at,*,equipped=None,fashion_owned=None,fashion_sets=None,fashion_active=None,
                         fashion_dyes=None,shenbing=None,shenbing_history=None):
        proposed=copy.deepcopy(self.state);proposed.items=list(items)
        if equipped is not None:proposed.equipped=list(equipped)
        if fashion_owned is not None:
            if type(fashion_owned) is not dict:raise PurchaseError('Owned fashion must be a dict')
            proposed.fashion_owned=dict(fashion_owned)
        if fashion_sets is not None:
            if type(fashion_sets) is not dict:raise PurchaseError('Fashion sets must be a dict')
            proposed.fashion_sets=dict(fashion_sets)
        if fashion_active is not None:proposed.fashion_active=fashion_active
        if fashion_dyes is not None:proposed.fashion_dyes=copy.deepcopy(fashion_dyes)
        if shenbing is not None:proposed.shenbing=copy.deepcopy(shenbing)
        if shenbing_history is not None:proposed.shenbing_history=copy.deepcopy(shenbing_history)
        if type(powers)is not dict:raise PurchaseError('Expected inventory powers map')
        proposed.powers=copy.deepcopy(powers)
        if 4 not in proposed.powers and 4 in self.state.powers:proposed.powers[4]=copy.deepcopy(self.state.powers[4])
        proposed.ready_at=dict(ready_at)
        return proposed

    def commit_inventory(self,items,powers,ready_at,**changes):
        self._commit(self.inventory_proposal(items,powers,ready_at,**changes))

    def _offer(self,o):
        if type(o) is not Offer:raise PurchaseError('Invalid offer')
        token(o.product_id,'product',64);token(o.currency,'currency',64)
        integer(o.template_id,1,2**32-1,'template');integer(o.pack_count,1,65535,'pack count')
        integer(o.unit_price,0,MAX_MONEY,'unit price');integer(o.flags,0,255,'binding flag')
        if o.purchase_limit is not None:integer(o.purchase_limit,1,2**31-1,'purchase limit')
        p=self.policies.get(o.template_id)
        if p is None or o.flags not in p.allowed_flags:raise PurchaseError('Offer item is unsupported')

    def purchase(self,offer,quantity,request_token):
        """Single-line compatibility wrapper; the cart has one commit boundary."""
        return self.purchase_cart([(offer,quantity)],request_token)

    def _receipt_lines(self,receipt):
        if type(receipt) is not dict:raise PurchaseError('Invalid receipt')
        # Read old v2 single-line receipts without rewriting their identifiers.
        lines=receipt['lines'] if set(receipt)=={'lines'} else [receipt]
        if type(lines) is not list or not 1<=len(lines)<=MAX_LINES:raise PurchaseError('Invalid cart receipt')
        for line in lines:
            if type(line) is not dict or set(line)!={'product_id','template_id','quantity','pack_count','currency','unit_price','flags','purchase_limit'}:raise PurchaseError('Invalid receipt line')
        return lines

    def purchase_cart(self,entries,request_token,*,weekly_level=None):
        """Return True for a new committed order; False for exact committed retry.

        Caller regenerates current bag/wallet sync for a duplicate. Never replay
        old item deltas: those slots may have changed since the original order.
        """
        entries=list(entries)
        if not 1<=len(entries)<=MAX_LINES:raise PurchaseError('Cart item-line bound exceeded')
        token(request_token,'request token')
        lines=[];quotes={};quantities={};costs={}
        for entry in entries:
            if not isinstance(entry,(list,tuple)) or len(entry)!=2:raise PurchaseError('Invalid cart row')
            offer,quantity=entry;self._offer(offer);integer(quantity,1,65535,'quantity')
            if offer.product_id in quotes and quotes[offer.product_id]!=offer:raise PurchaseError('Inconsistent offer for duplicate cart product')
            quotes[offer.product_id]=offer
            quantities[offer.product_id]=quantities.get(offer.product_id,0)+quantity
            costs[offer.currency]=costs.get(offer.currency,0)+offer.unit_price*quantity
            lines.append(dict(asdict(offer),quantity=quantity))
        receipt={'lines':lines}
        previous=self.state.receipts.get(request_token)
        if previous is not None:
            if self._receipt_lines(previous)!=lines:raise PurchaseError('Request token reused for another order')
            return False
        if len(self.state.receipts)>=MAX_RECEIPTS:raise PurchaseError('Receipt capacity reached; cannot discard deduplication history')
        for currency,spent in costs.items():
            item_id=self._item_currency(currency)
            if item_id is not None:
                available=sum(i.count for i in self.state.items if type(i) is NormalItem and i.template_id==item_id and i.subtype==0)
                if spent>MAX_MONEY or spent>available:raise PurchaseError('Insufficient exchange items')
            else:
                if currency not in self.state.wallets:raise PurchaseError('Currency is not initialized')
                if spent>MAX_MONEY or spent>self.state.wallets[currency]:raise PurchaseError('Insufficient balance')
        history=[line for old in self.state.receipts.values() for line in self._receipt_lines(old)]
        for product,offer in quotes.items():
            if offer.purchase_limit is not None:
                purchased=sum(r['quantity'] for r in history if r['product_id']==product)
                if purchased+quantities[product]>offer.purchase_limit:raise PurchaseError('Purchase limit exceeded')
        proposed=copy.deepcopy(self.state)
        # Deduct barter before delivery, so a consumed material stack may free
        # the slot for the purchased item. The entire proposed state commits once.
        for currency,spent in costs.items():
            item_id=self._item_currency(currency)
            if item_id is None:proposed.wallets[currency]-=spent
            else:self._consume_exchange_items(proposed,item_id,spent)
        for offer,quantity in entries:self._deliver(proposed,offer,quantity)
        proposed.receipts[request_token]=receipt
        if costs.get('points',0):
            previous=sum(line['unit_price']*line['quantity']for line in history if line['currency']=='points')
            membership_state.record_purchase(proposed.membership,previous,costs['points'],self.wall_clock())
        if weekly_level is not None:
            from weekly_calendar_events import record
            record(proposed,7094,1,weekly_level,self.wall_clock())
        self._commit(proposed)
        return True

    def _item_currency(self,currency):
        if not currency.startswith('item.'):return None
        suffix=currency[5:]
        if not suffix.isascii() or not suffix.isdecimal() or str(int(suffix))!=suffix:
            raise PurchaseError('Invalid item exchange currency')
        tid=integer(int(suffix),1,2**32-1,'exchange template')
        policy=self.policies.get(tid)
        if policy is None or policy.kind!='normal':raise PurchaseError('Unsupported exchange material')
        return tid

    def _consume_exchange_items(self,state,template_id,count):
        remaining=count
        # Bound material first, then bag order. Both verified ordinary binding
        # flags are accepted; equipment/extended items are never consumed.
        candidates=sorted((i for i in state.items if type(i) is NormalItem and i.template_id==template_id and i.subtype==0),
                          key=lambda i:(not bool(i.flags&1),i.position))
        for item in candidates:
            take=min(remaining,item.count);state.items.remove(item)
            if take<item.count:state.items.append(replace(item,count=item.count-take))
            remaining-=take
            if not remaining:break
        if remaining:raise PurchaseError('Insufficient exchange items')

    def _deliver(self,proposed,offer,quantity,*,fish_weight=0):
        p=self.policies[offer.template_id]
        from native_item_lifetime import initial_fields
        try:expire_time,expire_duration=initial_fields(offer.template_id,self.wall_clock())
        except ValueError as error:raise PurchaseError(str(error))from error
        from xinfa_fragment_item import _catalog as fragment_catalog,initial as initial_fragment
        fragment=initial_fragment(offer.template_id)if offer.template_id in fragment_catalog()['first']else None
        if fragment is not None and (p.kind!='normal' or p.stack_limit!=1):raise PurchaseError('Xinfa fragment template policy mismatch')
        integer(fish_weight,0,2**31-1,'fish reward weight')
        if fish_weight and p.kind!='normal':raise PurchaseError('Fish weight on nonnormal reward')
        remaining=offer.pack_count*quantity
        if p.kind=='normal':
            for i,item in enumerate(proposed.items):
                if type(item) is NormalItem and (item.template_id,item.flags,item.subtype,item.fish_weight,item.use_count,item.expire_time,item.expire_duration)==(offer.template_id,offer.flags,0,fish_weight,p.use_count,expire_time,expire_duration):
                    add=min(remaining,p.stack_limit-item.count)
                    if add:proposed.items[i]=replace(item,count=item.count+add);remaining-=add
                    if not remaining:break
        guids={i.guid for i in [*proposed.items,*proposed.equipped,*proposed.installed_bags,*proposed.xinfa_fragments]};slots={i.position for i in proposed.items}
        layout_item=(NormalItem(offer.template_id,1,1,0) if p.kind=='normal' else EquipmentItem(offer.template_id,1,0,p.durability))
        domain=allocation_slots(layout_item,proposed.bag_slots)
        while remaining:
            free=next((i for i in domain if i not in slots),None)
            if free is None:raise PurchaseError('Bag is full')
            while proposed.next_guid in guids:proposed.next_guid+=1
            guid=integer(proposed.next_guid,1,2**64-1,'new GUID');proposed.next_guid+=1
            amount=min(remaining,p.stack_limit)
            item=(NormalItem(offer.template_id,guid,amount,free,flags=offer.flags,fish_weight=fish_weight,use_count=p.use_count,
                             subtype=13 if fragment is not None else 0,xinfa_fragment=copy.deepcopy(fragment),expire_time=expire_time,expire_duration=expire_duration) if p.kind=='normal' else
                  EquipmentItem(offer.template_id,guid,free,p.durability,flags=offer.flags,use_count=p.use_count,expire_time=expire_time,expire_duration=expire_duration))
            proposed.items.append(item);slots.add(free);guids.add(guid);remaining-=amount
