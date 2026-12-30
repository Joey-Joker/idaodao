"""Exact original Lingshi catalogs and deterministic, weighted pool draws.

Seed is an internal transaction input, not a client-selected pool result.
OFFLINE policy: original template pools and default entry weights are preserved;
entry groups are drawn without replacement, extra-symbol parameters use a local
percentage denominator100. These are explicit offline reconstruction choices,
not claims about the unavailable original server algorithm.
"""
import hashlib,json
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'static/ling_jingwei'
@lru_cache(maxsize=1)
def tables():return json.loads((ROOT/'catalog.json').read_text(encoding='utf-8'))['tables']
def original_pool(pool_id):
    row=next((r for r in tables()['RandomPoolTable'] if int(r['iPoolId'])==pool_id),None)
    if row is None or row['eGenType']!='E_RPG_TYPE_WEIGHT':raise ValueError('unsupported original pool')
    values=[int(v) for v in row['iPoolElem'].split(';')];weights=[int(v) for v in row['iWeight'].split(';')]
    if len(values)!=len(weights) or not values or any(v<0 for v in weights) or sum(weights)<=0:raise ValueError('pool weights invalid')
    return tuple(zip(values,weights))
def weighted_index(weights,roll):
    if type(roll) is not int or roll<0 or roll>=sum(weights):raise ValueError('weighted roll bounds')
    for i,weight in enumerate(weights):
        if roll<weight:return i
        roll-=weight
    raise ValueError('empty weighted pool')
class RandomStream:
    def __init__(self,seed):
        if not isinstance(seed,bytes) or not seed:raise ValueError('internal seed required')
        self.seed=seed;self.counter=0
    def below(self,n):
        if type(n) is not int or not 0<n<2**256:raise ValueError('random range')
        cap=2**256-(2**256%n)
        while True:
            value=int.from_bytes(hashlib.sha256(self.seed+self.counter.to_bytes(8,'big')).digest(),'big');self.counter+=1
            if value<cap:return value%n
def draw(pool_id,stream):
    pairs=original_pool(pool_id);weights=[w for _,w in pairs]
    return pairs[weighted_index(weights,stream.below(sum(weights)))][0]
# Native enum values verified in4B7D5D8..4B7DA2C; table order is not used.
QUALITY_NAMES=('GREEN','BLUE','PURPLE','GOLD')
ENTRY_QUALITY_NAMES=(*QUALITY_NAMES,'ORANGE')
SLOT_NAMES=tuple(f'{group}_{n}' for group in ('SUNRISE','SUNSET','NIGHT') for n in range(1,5))
def enum_quality(name,entry=False):
    prefix='E_LINGSHI_QUALITY_ENTRY_TYPE_' if entry else 'E_LINGSHI_QUALITY_TYPE_'
    names=ENTRY_QUALITY_NAMES if entry else QUALITY_NAMES
    if type(name) is not str or not name.startswith(prefix) or name[len(prefix):] not in names:raise ValueError('unknown original Lingshi quality')
    return names.index(name[len(prefix):])+1

def enum_slot(name):
    prefix='E_LINGSHI_SLOT_TYPE_'
    if type(name) is not str or not name.startswith(prefix) or name[len(prefix):] not in SLOT_NAMES:raise ValueError('unknown original Lingshi slot')
    return SLOT_NAMES.index(name[len(prefix):])

def validate_template_item(template_id,row):
    """Cross-check persisted extension against original template and entry domains.

    Main attribute wire field is an original skill ID; subentries use entry IDs.
    Pending unidentified entries require a separately audited transition.
    """
    from lingshi_protocol import validate_item
    validate_item(row)
    template=next((r for r in tables()['LingshiTable'] if int(r['iItemId'])==template_id),None)
    if template is None:raise ValueError('not an original Lingshi equipment template')
    if row['main_attr']!=int(template['iMainAttrId']):raise ValueError('Lingshi main attribute does not match template')
    if row['identified'] not in (0,1):raise ValueError('unsupported Lingshi identified state')
    allowed={int(v) for v in template['iSubEntryGroupAllow'].split(';')}
    for sub in row['entries']:
        entry=next((r for r in tables()['LingshiEntryTable'] if int(r['iEntryId'])==sub['id']),None)
        if entry is None or int(entry['iEntryGroupId']) not in allowed:raise ValueError('Lingshi subentry not in template domain')
    return row


OFFLINE_POLICY={
 'version':1,
 'entry_selection':'original iDefaultWeight; allowed groups; without replacement by group',
 'bonus_denominator':100,
 'bonus_note':'local reconstruction; original iForgeXushizhifuProb retained as numerator',
 'quality_scope':'identified GREEN/BLUE; unidentified PURPLE',
 'entry_order':'higher fixed quality selected before lower quality',
}

def _template(template_id):
    row=next((r for r in tables()['LingshiTable'] if int(r['iItemId'])==template_id),None)
    if row is None:raise ValueError('unknown original Lingshi template')
    return row

def _initial_item(template_id,stream,power_for_skills):
    row=_template(template_id)
    if enum_quality(row['eQualityType']) not in (1,2):raise ValueError('本地基础化灵仅支持已鉴定良品、上品')
    if int(row['iSubEntryInitRandomNum'])!=0:raise ValueError('此模板包含尚未实现的随机词条品质')
    counts=[int(v) for v in row['iSubEntryInitFixedNum'].split(';')]
    if len(counts)!=5 or any(v<0 for v in counts) or not 0<sum(counts)<=5:raise ValueError('invalid original entry counts')
    allowed={int(v) for v in row['iSubEntryGroupAllow'].split(';')};used=set();entries=[];skills=[int(row['iMainAttrId'])]
    # Local policy chooses higher quality first. This prevents a low-quality
    # choice from occupying a group that is the sole valid higher-quality group.
    for quality in range(5,0,-1):
        for _ in range(counts[quality-1]):
            choices=[r for r in tables()['LingshiEntryTable'] if int(r['iEntryGroupId']) in allowed-used and enum_quality(r['eEntryQuality'],True)==quality and int(r['iDefaultWeight'])>0]
            weights=[int(r['iDefaultWeight']) for r in choices]
            if not choices:raise ValueError('original entry pool exhausted')
            chosen=choices[weighted_index(weights,stream.below(sum(weights)))];used.add(int(chosen['iEntryGroupId']))
            entries.append({'id':int(chosen['iEntryId']),'refine':0});skills.append(int(chosen['iAttrId']))
    if not callable(power_for_skills):raise ValueError('灵势原属性功力计算尚未加载')
    power=power_for_skills(skills)
    if type(power) is not int or not 0<=power<2**31:raise ValueError('灵势原属性功力计算失败')
    extension=dict(main_attr=int(row['iMainAttrId']),refine=0,identified=1,lingli=power,refining=0,entries=entries)
    validate_template_item(template_id,extension)
    return extension,skills

def forge_plan(role,forge_id,seed,*,count=1,power_for_skills=None):
    comm=tables()['LingshiCommTable'][0]
    if role['level']<int(comm['iOpenLevel']):raise ValueError('灵势需要角色120级')
    if type(count) is not int or not 1<=count<=30:raise ValueError('化灵单次数量必须为1至30')
    row=next((r for r in tables()['LingshiForgeTable'] if int(r['iId'])==forge_id),None)
    if row is None:raise ValueError('unknown forge choice')
    from native_lingshi_gold import unidentified_reward
    # Preflight every possible template so unsupported outcomes cannot be
    # silently rerolled into a supported one or consume anything on failure.
    for tid,weight in original_pool(int(row['iForgeRandomPoolId'])):
        if weight and enum_quality(_template(tid)['eQualityType']) not in (1,2,3):raise ValueError('化灵产物品质未恢复')
    stream=RandomStream(seed);grants=[];bonus=0
    resolver=power_for_skills or role.get('lingshi_power_for_skills')
    for _ in range(count):
        tid=draw(int(row['iForgeRandomPoolId']),stream)
        if enum_quality(_template(tid)['eQualityType'])==3:
            extension=unidentified_reward(tid)
        else:
            extension,_=_initial_item(tid,stream,resolver)
        grants.append({'template_id':tid,'count':1,'flags':1,'lingshi':extension})
        parameter=int(row['iForgeXushizhifuProb'])
        if not 0<=parameter<=100:raise ValueError('invalid local percent parameter')
        bonus+=int(stream.below(100)<parameter)
    if bonus:grants.append({'template_id':int(comm['iXushizhifuItemId']),'count':bonus,'flags':1})
    return dict(grants=grants,costs={'silver_total':int(row['iForgeCostMoney'])*count},
       materials=[{'template_id':int(row['iForgeCostItemId']),'count':int(row['iForgeCostItemCnt'])*count}],
       response_after_grants={'kind':'lingshi_forge','equipment_count':count,'bonus_count':bonus},offline_policy=OFFLINE_POLICY.copy())

def quote(role,progress,request,wall_now):
    import copy
    if request.get('action')!='forge':raise ValueError('此灵势操作尚未实现')
    forge_id=request['forge_id']
    if type(forge_id) is not int:raise ValueError('invalid forge choice')
    out=copy.deepcopy(progress);serial=out.get('forge_serial',0)
    if type(serial) is not int or not 0<=serial<2**63-1:raise ValueError('invalid forge transaction counter')
    # Trusted server seed, not client-chosen outcomes. Root may pass its own
    # transaction seed; fallback is deterministic from the explicit call inputs.
    seed=role.get('lingshi_seed')
    if seed is None:seed=hashlib.sha256(f"{role.get('actor_id',0)}:{wall_now!r}:{serial}".encode()).digest()
    result=forge_plan(role,forge_id,seed,count=request.get('count',1))
    out['forge_serial']=serial+1
    result.update(progress=out,skills=[],response=[])
    return result


def forge_id_for_enums(quality,slot):
    #2922800 compares nativeForge row[0] and row[4] with the two UI choice
    # integers; the XML row's iId is a lookup identity, not a request field.
    if type(quality) is not int or type(slot) is not int:raise ValueError('invalid forge enum type')
    rows=[r for r in tables()['LingshiForgeTable'] if enum_quality(r['eQualityType'])==quality and enum_slot(r['eSlotType'])==slot]
    if len(rows)!=1:raise ValueError('invalid original forge enum pair')
    return int(rows[0]['iId'])
