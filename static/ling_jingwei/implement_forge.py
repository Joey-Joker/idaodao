from pathlib import Path
p=Path('analysis/codex_takeover/native_lingshi_catalog.py')
s=p.read_text(encoding='utf8').replace('This module does not infer unknown initial subentry/lingli derivation rules.','''OFFLINE policy: original template pools and default entry weights are preserved;
entry groups are drawn without replacement, extra-symbol parameters use a local
percentage denominator100. These are explicit offline reconstruction choices,
not claims about the unavailable original server algorithm.''')
a=s.index('def forge_plan(');b=s.index('# Native enum values',a)
s=s[:a]+s[b:]
s+='''

OFFLINE_POLICY={
 'version':1,
 'entry_selection':'original iDefaultWeight; allowed groups; without replacement by group',
 'bonus_denominator':100,
 'bonus_note':'local reconstruction; original iForgeXushizhifuProb retained as numerator',
 'quality_scope':'identified GREEN/BLUE only',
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
    # Preflight every possible template so unsupported outcomes cannot be
    # silently rerolled into a supported one or consume anything on failure.
    for tid,weight in original_pool(int(row['iForgeRandomPoolId'])):
        if weight and enum_quality(_template(tid)['eQualityType']) not in (1,2):raise ValueError('本地基础化灵暂不支持该品质选项')
    stream=RandomStream(seed);grants=[];bonus=0
    resolver=power_for_skills or role.get('lingshi_power_for_skills')
    for _ in range(count):
        tid=draw(int(row['iForgeRandomPoolId']),stream)
        extension,skills=_initial_item(tid,stream,resolver)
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
    result.update(progress=out,skills=[],response=b'')
    return result
'''
s=s.replace("    A pending (unidentified) item may carry quality sentinels1..5 instead of real\n    entry IDs, so that state requires its own audited transition before import.\n","    Pending unidentified entries require a separately audited transition.\n")
p.write_text(s,encoding='utf8')
