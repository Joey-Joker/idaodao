"""Pure offline manufacturing transactions from original recipe costs/products.

No transport, live process or save writes. Missing material definitions, unknown
items, unlearned recipes, constructions, catalysts and unvalidated NPC services
fail closed. Equipment affixes use a local, table-backed policy; the original
server's candidate filtering and luck consumer have not been recovered.
"""
from collections import Counter
from copy import deepcopy
import identity_craft_catalog as resources
import identity_craft_affixes as craft_affixes

POLICY='offline-original-cost-weighted-base-craft-v1'
I32_MAX=2**31-1
class CraftRuleError(ValueError):
    def __init__(self,reason):self.reason=reason;super().__init__(reason)

def _i(v,name,lo=0,hi=I32_MAX):
    if type(v)is not int or not lo<=v<=hi:raise CraftRuleError('invalid_'+name)
    return v

def _key(k,name):
    if type(k)is not str or not k.isascii()or not k.isdecimal()or str(int(k))!=k:raise CraftRuleError('invalid_'+name+'_key')
    return int(k)

def validate_crafting(value,*,catalog_data=None):
    c=catalog_data or resources.catalog()
    if not isinstance(value,dict)or set(value)-{'skills','proficiency','completed','affix_types'}:raise CraftRuleError('invalid_crafting_state')
    out={'skills':{},'proficiency':{},'completed':{}}
    for section in out:
        obj=value.get(section,{})
        if not isinstance(obj,dict):raise CraftRuleError('invalid_'+section)
        for k,row in obj.items():
            n=_key(k,section)
            if section=='completed':
                c.recipe_skill_type(n);out[section][k]=_i(row,'completed');continue
            if not isinstance(row,dict):raise CraftRuleError('invalid_'+section+'_row')
            fields={'level','exp','recipes'}if section=='skills'else{'level','exp'}
            if set(row)-fields or 'level'not in row or 'exp'not in row:raise CraftRuleError('invalid_'+section+'_row')
            level=_i(row['level'],'level',1);exp=_i(row['exp'],'exp')
            if section=='skills':
                c.skill(n,level);ids=row.get('recipes',[])
                if not isinstance(ids,list)or len(ids)>1600:raise CraftRuleError('invalid_learned_recipes')
                for rid in ids:
                    _i(rid,'learned_recipe',1,65535)
                    if c.recipe_skill_type(rid)!=n:raise CraftRuleError('learned_recipe_skill_mismatch')
                if len(set(ids))!=len(ids):raise CraftRuleError('duplicate_learned_recipe')
                out[section][k]={'level':level,'exp':exp,'recipes':sorted(ids)}
            else:
                r=c.proficiency(n,level);threshold=int(r['iUpgradeExp'])
                if (threshold>0 and exp>=threshold)or(threshold==0 and exp!=0):raise CraftRuleError('invalid_proficiency_exp_for_level')
                out[section][k]={'level':level,'exp':exp}
    affix_types = value.get('affix_types', [])
    if (type(affix_types) is not list or any(type(name) is not str for name in affix_types)
            or len(affix_types) != len(set(affix_types))):
        raise CraftRuleError('invalid_crafted_affix_types')
    if affix_types:
        if not set(affix_types) <= craft_affixes.affix_type_names():
            raise CraftRuleError('invalid_crafted_affix_types')
        out['affix_types'] = sorted(affix_types)
    return out

def initial_state(*,catalog_data=None):
    """Explicit local initial level1 policy; never grant manual recipe books.

CraftSkill original zero identity/talent gates are checked. Levels2..4 are not
silently granted, and modern ManufactureLevel proficiency is a separate field.
"""
    c=catalog_data or resources.catalog();state={'skills':{},'proficiency':{},'completed':{}}
    for (typ,level),r in sorted(c.skills.items()):
        if level!=1 or any(int(r[k])!=0 for k in ('nIdentityType','iTalentID','iTalentLevel')):continue
        state['skills'][str(typ)]={'level':1,'exp':0,'recipes':[]}
        if (typ,1)in c.levels:state['proficiency'][str(typ)]={'level':1,'exp':0}
    return validate_crafting(state,catalog_data=c)

def book_rows(state,*,catalog_data=None):
    c=catalog_data or resources.catalog();s=validate_crafting(state,catalog_data=c);result=[]
    for k,v in sorted(s['skills'].items(),key=lambda q:int(q[0])):
        ids=set(v['recipes'])
        for rid in c.data['recipes']:
            r=c.recipe(int(rid));raw=r['raw']
            if r['skill_type']==int(k)and raw.get('bEnable')=='TRUE'and raw.get('bNeedLearn')=='FALSE'and r['required_skill_level']<=v['level']:ids.add(int(rid))
        result.append({'skill_type':int(k),'level':v['level'],'exp':v['exp'],'recipes':sorted(ids)})
    return result

def proficiency_rows(state,*,catalog_data=None):
    c=catalog_data or resources.catalog();s=validate_crafting(state,catalog_data=c)
    return [{'skill_type':int(k),'level':v['level'],'exp':v['exp'],'next_exp':int(c.proficiency(int(k),v['level'])['iUpgradeExp'])}for k,v in sorted(s['proficiency'].items(),key=lambda q:int(q[0]))]

def _progress(state,skill,gain,c):
    result=deepcopy(state);key=str(skill)
    if key not in result['proficiency']:
        if gain:raise CraftRuleError('original_proficiency_table_missing')
        return result
    row=result['proficiency'][key];exp=row['exp']+gain;level=row['level']
    while True:
        threshold=int(c.proficiency(skill,level)['iUpgradeExp'])
        if threshold==0:exp=0;break
        if exp<threshold:break
        if (skill,level+1)not in c.levels:raise CraftRuleError('original_next_proficiency_level_missing')
        exp-=threshold;level+=1
    row.update(level=level,exp=exp)
    return result

def quote_craft(state,command,inventory,*,ticket,currencies=None,npc_verified=False,catalog_data=None,bag_containers=None,
                affix_tickets=None,luck_bonus_percentage_points=0):
    """Quote exactly one authoritative 45BB/45CF request.

inventory rows: {container,slot,template_id,amount,uid?,flags?}; wire bag_type1
maps to normal inventory container2 per native237441F. Caller can explicitly
supply a separately proven mapping. ticket is a trusted server random integer,
never a client-selected item ID. Caller must persist the quote, state, debits,
grants and request receipt atomically before ACK, and recheck every snapshot.
"""
    c=catalog_data or resources.catalog();s=validate_crafting(state,catalog_data=c)
    if not isinstance(command,dict)or command.get('action')not in ('craft','manufacture'):raise CraftRuleError('invalid_craft_command')
    rid=_i(command.get('recipe_id'),'recipe_id',1,65535);r=c.recipe(rid);raw=r['raw'];skill=r['skill_type']
    if raw.get('bEnable')!='TRUE':raise CraftRuleError('original_recipe_disabled')
    book=s['skills'].get(str(skill))
    if book is None or book['level']<r['required_skill_level']:raise CraftRuleError('craft_skill_level_lacking')
    if raw.get('bNeedLearn')=='TRUE'and rid not in book['recipes']:raise CraftRuleError('original_recipe_not_learned')
    pre=int(raw.get('nPreRecipeId','0'))
    if pre and pre not in book['recipes']and s['completed'].get(str(pre),0)<=0:raise CraftRuleError('original_pre_recipe_lacking')
    if raw.get('enConstructionType')!='CRAFT_CONSTRUCTION_NONE'or int(raw.get('nConstructionLevel','0')):raise CraftRuleError('construction_rule_not_restored')
    if command.get('action')=='craft'and(not npc_verified or _i(command.get('npc',0),'npc',0,2**64-1)==0):raise CraftRuleError('craft_npc_not_verified')
    catalyst=_i(command.get('catalyst_type',0),'catalyst_type')
    if catalyst:raise CraftRuleError('catalyst_luck_rule_not_restored')
    use_bound=_i(command.get('use_bound',0),'use_bound',0,1)
    expected=Counter({v['template_id']:v['amount']for v in c.material_requirements(rid)})
    products=c.products(rid);total=sum(v['weight']for v in products);draw=_i(ticket,'server_weight_ticket',0,total-1)
    chosen=None;end=0
    for p in products:
        end+=p['weight']
        if draw<end:chosen=p;break
    if chosen is None:raise CraftRuleError('invalid_original_weight_selection')
    affix_generation=None
    if raw.get('bAffix')=='TRUE' and craft_affixes.is_equipment(chosen['template_id']):
        if affix_tickets is None:raise CraftRuleError('craft_affix_tickets_required')
        try:
            affix_generation=craft_affixes.roll(skill,r['required_skill_level'],chosen['template_id'],
                                                 luck_bonus_percentage_points,affix_tickets)
        except ValueError as error:
            raise CraftRuleError('invalid_crafting_affix_generation') from error
    mapping={1:2}if bag_containers is None else dict(bag_containers)
    stock={}
    for item in inventory:
        k=(item.get('container'),item.get('slot'))
        if k in stock:raise CraftRuleError('duplicate_inventory_slot')
        stock[k]=item
    requests=command.get('materials')
    if not isinstance(requests,list)or not 1<=len(requests)<=32:raise CraftRuleError('invalid_material_count')
    consumes=[];seen=set();actual=Counter();bound=False
    for mat in requests:
        if not isinstance(mat,dict):raise CraftRuleError('invalid_material_row')
        bag=_i(mat.get('bag_type'),'wire_bag_type');slot=_i(mat.get('bag_slot'),'bag_slot');amount=_i(mat.get('item_num'),'material_amount',1)
        container=mapping.get(bag)
        if container!=2:raise CraftRuleError('unsupported_material_bag_type')
        key=(container,slot)
        if key in seen:raise CraftRuleError('duplicate_material_slot')
        seen.add(key);item=stock.get(key)
        if item is None:raise CraftRuleError('material_slot_empty')
        tid=_i(item.get('template_id'),'material_template',1);available=_i(item.get('amount'),'inventory_amount',1)
        if amount>available:raise CraftRuleError('material_amount_lacking')
        flags=_i(item.get('flags',0),'item_flags',0,1)
        if flags and not use_bound:raise CraftRuleError('bound_material_not_authorized')
        bound=bound or bool(flags);actual[tid]+=amount
        out={'container':container,'slot':slot,'wire_bag_type':bag,'template_id':tid,'amount':amount,'expected_amount':available,'expected_flags':flags}
        if 'uid'in item:out['uid']=deepcopy(item['uid'])
        consumes.append(out)
    if actual!=expected:raise CraftRuleError('original_material_requirements_mismatch')
    money_type=int(raw['nMoneyType']);cost=int(raw['nMoneyCost'])
    if not 0<=money_type<38 or cost<0:raise CraftRuleError('unsupported_original_currency')
    if currencies is not None:
        balance=currencies.get(str(money_type),currencies.get(money_type,0))if isinstance(currencies,dict)else currencies[money_type]
        if _i(balance,'currency_balance',0,2**64-1)<cost:raise CraftRuleError('money_lacking')
    gain=int(raw['nExpAdd'])
    if gain<0:raise CraftRuleError('unsupported_original_experience')
    after=_progress(s,skill,gain,c);after['completed'][str(rid)]=_i(after['completed'].get(str(rid),0)+1,'completed')
    grants=[{'template_id':chosen['template_id'],'amount':chosen['amount'],'bound_required':bound}]
    if affix_generation is not None:
        grants[0].update(affixes=affix_generation['affixes'],
                         affix_additions=affix_generation['additions'],affix_reset_id=0)
        if affix_generation['affix_types']:
            after['affix_types'] = sorted(set(after.get('affix_types', ()))
                                          | set(affix_generation['affix_types']))
    result={'kind':'original_craft_quote','committable':True,'policy_id':POLICY,'recipe_id':rid,'skill_type':skill,
      'recipe_name':raw['szRecipeName'],'consumes':consumes,'money_costs':[{'money_type':money_type,'amount':cost}],
      'vitality_cost':0,'grants':grants,
      'weight_ticket':draw,'weight_total':total,'original_products':products,'proficiency_gain':gain,
      'crafting_before':s,'crafting_after':validate_crafting(after,catalog_data=c),'source':r['source'],
      'limitations':['local table-backed affix generation and additive pet bonus; original consumer/filtering formula is not verified',
        'special traits and creator marks are not reproduced',
        'proficiency adds original nExpAdd using per-level original iUpgradeExp thresholds; original nExpBaseLevel falloff not reconstructed',
        'original vitality/create-point consumption outside recipe money/material fields is not established; no extra debit inferred']}
    if affix_generation is not None:result['affix_generation']=affix_generation
    return result

def apply_quote(state,quote,*,catalog_data=None):
    """Detached state CAS only; bag/wallet/receipt CAS remains caller-owned."""
    if quote.get('kind')!='original_craft_quote'or not quote.get('committable')or quote.get('policy_id')!=POLICY:
        raise CraftRuleError('invalid_craft_quote')
    current=validate_crafting(state,catalog_data=catalog_data)
    if current!=quote.get('crafting_before'):raise CraftRuleError('stale_craft_quote')
    return validate_crafting(quote['crafting_after'],catalog_data=catalog_data)
