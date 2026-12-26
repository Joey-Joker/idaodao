"""天心铸原表、学习与保存；随机洗练采用用户批准的离线规则。"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,secrets,struct
import fumo_protocol as p

ROOT=Path(__file__).resolve().parent/'static/equipment_growth'
SOURCE=ROOT/'1575b50dc9d74bc58c643d8c85062be8_fumo_resources.json'
SOURCE_SHA256='53d6c61798269adabacc7ef4ea04d3c0fde59388bb7dacbd264925e626d6eb55'
REQUESTS=p.REQUESTS
CANDIDATE_POLICY={
    'status':'2026-11-05用户明确批准，已启用生产洗练；原服务端未知细节按以下离线规则。',
    'score':'按原nDeltaValueArray/nWeightArray加权，已学阶数的原上限截断。',
    'attribute':'原Set/Attr表筛选功力范围和nWeight，再按fKeepAttrProb保留仍合法的旧属性。',
    'luck':'原文每次保留加1，满nLuckCredit后下次仅在正增量中抽取，提升后清零。',
    'unverified':'原服务端随机调用次序、零增量/放弃提升时积分清理次序尚无原代码；属性预览已恢复原逆预算算法，候选仍不写入人物面板。',
}

@lru_cache(maxsize=1)
def resources():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('天心铸原资源已改变')
    doc=json.loads(raw)
    if not doc['capture_complete']or not doc['conditions']['capture_complete']:raise ValueError('天心铸原资源不完整')
    return {name:table['rows']for name,table in doc['conditions']['tables'].items()}

def state(progress):
    rows=copy.deepcopy(progress.get('fumo_learned',[]))
    p.full_info(rows,progress['cur_fumo_plan'])
    original=resources()['EquipFumoLearnTable']
    for slot,equip_type,level in rows:
        if not any(slot in r['nEquipPosArray']and r['eEquipType']==equip_type and r['nLearnLevel']==level for r in original):
            raise ValueError('保存的天心铸学习行不存在原配置')
    return rows

def auto_learning_candidates(actor_level):
    # 三阶原行均写105。只返回证据供调用者判定，不臆定自动学哪一阶。
    return [copy.deepcopy(r)for r in resources()['EquipFumoLearnTable']if r['nAutoLearnLevel']>0 and actor_level>=r['nAutoLearnLevel']]

def initial(actor,progress):return [p.full_info(state(progress),progress['cur_fumo_plan'])]

def _target(role,command):
    container=command['container'];position=command['position']
    rows=role['equipped']if container in (1,8)else role['inventory']
    matches=[r for r in rows if r['container']==container and r['position']==position]
    if len(matches)!=1:raise ValueError('未找到天心铸目标装备')
    from native_equipment_catalog import catalog
    resource=catalog().row(matches[0]['template_id']);slots=resource['allowed_slots'];equip_type=resource['equip_type']
    if equip_type not in (1,2):raise ValueError('此装备没有原PVP/PVE天心铸类型')
    if container in (1,8):slot=position
    elif len(slots)==1:slot=slots[0]
    else:raise ValueError('请先将多部位装备穿在目标装备位')
    if slot not in slots or not 0<=slot<13:raise ValueError('此装备位不支持天心铸')
    return slot,equip_type

def _learned_row(progress,slot,equip_type):
    level=next((r[2]for r in state(progress)if r[:2]==[slot,equip_type]),0)
    if not level:raise ValueError('尚未学习此装备位的天心铸')
    return next(r for r in resources()['EquipFumoLearnTable']if slot in r['nEquipPosArray']and r['eEquipType']==equip_type and r['nLearnLevel']==level)

def _sub(progress,slot,equip_type,subposition):
    plans=progress['slots'][slot]['fumo']
    while len(plans)<2:plans.append([])
    for plan in plans:
        while len(plan)<2:plan.append(dict(level=0,sets=[],spares=[]))
    return plans[equip_type-1][subposition]

def _set(sub,plan):
    while len(sub['sets'])<=plan:sub['sets'].append([0,0,0,0,0])
    return sub['sets'][plan]

def quote(role,progress,command,now):
    action=command['action'];out=copy.deepcopy(progress)
    if action=='fumo_learn':
        if command['container']!=2:raise ValueError('天心铸秘谱须在普通背包')
        item=next((r for r in role['inventory']if r['container']==2 and r['position']==command['position']),None)
        if item is None or item['count']<1 or item.get('subtype',0)!=0:raise ValueError('未找到天心铸秘谱')
        learn=next((r for r in resources()['EquipFumoLearnTable']if r['nItemID']==item['template_id']),None)
        if learn is None:raise ValueError('该物品不是原天心铸秘谱')
        rows=state(out);levels={(r[0],r[1]):r[2]for r in rows};changed=[]
        for slot in learn['nEquipPosArray']:
            key=(slot,learn['eEquipType'])
            if levels.get(key,0)<learn['nLearnLevel']:levels[key]=learn['nLearnLevel'];changed.append([*key,learn['nLearnLevel']])
        if not changed:raise ValueError('已学会此阶或更高阶天心铸')
        out['fumo_learned']=[[*key,value]for key,value in sorted(levels.items())]
        return dict(progress=out,consumes=[dict(guid=item['guid'],count=1)],
            response=[p.learned_notification(changed),*initial(role['actor_id'],out)])
    if action=='fumo_reset':return quote_reset_candidate(role,progress,command,now)
    if action=='fumo_txz_pull':return quote_txz_pull(role,progress,command,now)
    if action=='fumo_txz_confirm':return quote_txz_confirm(role,progress,command,now)
    if action!='fumo_confirm':raise ValueError('未知天心铸操作')
    slot,equip_type=_target(role,command);learn=_learned_row(out,slot,equip_type)
    sub=_sub(out,slot,equip_type,command['subposition']);current=_set(sub,out['cur_fumo_plan'])
    if current[3]==0:raise ValueError('没有可保留或替换的天心铸结果')
    random_row=_random_row(slot,equip_type,command['subposition'],current[0])
    if command['operation']==0:
        current[4]=min(current[4]+1,random_row['nLuckCredit'])
    else:
        max_primary=learn['nGongliMaxSubPos1'];max_secondary=learn['nGongliMaxSubPos2']
        primary=_set(_sub(out,slot,equip_type,0),out['cur_fumo_plan'])
        secondary=_set(_sub(out,slot,equip_type,1),out['cur_fumo_plan'])
        full=primary[0]>=max_primary and secondary[0]>=max_secondary
        destinations=[_set(sub,command['plan'])]if full else sub['sets']
        old=current[0]
        for target in destinations:
            target[0:2]=current[2:4]
            if target[0]>old:target[4]=0
    current[2:4]=[0,0]
    return dict(progress=out,response=p.operation_response(command))

def _random_row(slot,equip_type,subposition,score):
    rows=[r for r in resources()['EquipFumoRandomTable']if r['eEquipType']==equip_type and slot in r['nEquipPosArray']and r['eFumoSubPos']==subposition and r['nGongliMin']<=score<=r['nGongliMax']]
    if len(rows)!=1:raise ValueError('天心铸分段随机原配置不唯一')
    return rows[0]

def _weighted(values,weights,randbelow):
    total=sum(weights)
    if total<=0:raise ValueError('天心铸候选权重为空')
    draw=randbelow(total)
    for value,weight in zip(values,weights):
        if draw<weight:return value
        draw-=weight
    raise ValueError('天心铸随机源越界')

def quote_reset_candidate(role,progress,command,now,*,randbelow=secrets.randbelow):
    """已授权离线洗练；纯计划由同一个Store提交后才确认成功。"""
    if command['action']!='fumo_reset':raise ValueError('非天心铸洗练候选')
    out=copy.deepcopy(progress);slot,equip_type=_target(role,command);learn=_learned_row(out,slot,equip_type)
    subposition=command['subposition'];plan=out['cur_fumo_plan']
    primary=_set(_sub(out,slot,equip_type,0),plan)
    if subposition==1 and primary[0]<20:raise ValueError('天心铸壹20级后解锁贰')
    current=_set(_sub(out,slot,equip_type,subposition),plan)
    row=_random_row(slot,equip_type,subposition,current[0]);cap=learn['nGongliMaxSubPos1'if subposition==0 else'nGongliMaxSubPos2']
    pairs=[(d,w)for d,w in zip(row['nDeltaValueArray'],row['nWeightArray'])if w>0 and (current[4]<row['nLuckCredit']or d>0)]
    score=min(cap,current[0]+_weighted([d for d,w in pairs],[w for d,w in pairs],randbelow))
    sets=[r for r in resources()['EquipFumoSetTable']if r['eEquipType']==equip_type and slot in r['nEquipPosArray']and r['eFumoSubPos']==subposition]
    if len(sets)!=1:raise ValueError('天心铸原属性组不唯一')
    attrs=[r for r in resources()['EquipFumoAttrTable']if r['nSetID']==sets[0]['nSetID']and r['nGongliMin']<=score<=r['nGongliMax']and r['nWeight']>0]
    if current[1]in {r['nID']for r in attrs}and randbelow(2**24)<int(row['fKeepAttrProb']*2**24):attribute=current[1]
    else:attribute=_weighted([r['nID']for r in attrs],[r['nWeight']for r in attrs],randbelow)
    current[2:4]=[score,attribute]
    if row['nMoney17Count']or row['nMoney18Count']:raise ValueError('天心铸特殊货币尚无原账本映射')
    if row['nItemIDArray']:raise ValueError('本批原表之外的天心铸材料费用尚未核验')
    return dict(progress=out,costs={'silver_total':row['nMoney2Count']},response=p.operation_response(command),
        fumo_result=dict(slot=slot,equip_type=equip_type,subposition=subposition,score=score,attr_id=attribute,
            random_row=row['nID'],policy=copy.deepcopy(CANDIDATE_POLICY),source_sha256=SOURCE_SHA256))

def _roll_fumo_candidate(slot,equip_type,subposition,current_score,current_attr,luck,row,cap,set_id,randbelow):
    all_pairs=[(d,w)for d,w in zip(row['nDeltaValueArray'],row['nWeightArray'])if w>0]
    pos_pairs=[(d,w)for d,w in all_pairs if d>0]
    pairs=pos_pairs if luck>=row['nLuckCredit'] and pos_pairs else all_pairs
    score=min(cap,current_score+_weighted([d for d,w in pairs],[w for d,w in pairs],randbelow))
    attrs=[r for r in resources()['EquipFumoAttrTable']if r['nSetID']==set_id and r['nGongliMin']<=score<=r['nGongliMax']and r['nWeight']>0]
    if current_attr in {r['nID']for r in attrs}and randbelow(2**24)<int(row['fKeepAttrProb']*2**24):attribute=current_attr
    else:attribute=_weighted([r['nID']for r in attrs],[r['nWeight']for r in attrs],randbelow)
    return score,attribute

def quote_txz_pull(role,progress,command,now,*,randbelow=secrets.randbelow):
    """新版天心铸面板 0x4383 单次/十连铸；结果写入 spares (单次len=1，十连len=10)。"""
    if command['action']!='fumo_txz_pull':raise ValueError('非天心铸铸造命令')
    out=copy.deepcopy(progress)
    slot=command['slot'];equip_type=command['equip_type'];subposition=command['subposition'];plan=command['plan']
    learn=_learned_row(out,slot,equip_type)
    primary=_set(_sub(out,slot,equip_type,0),plan)
    if subposition==1 and primary[0]<20:raise ValueError('天心铸壹20级后解锁贰')
    sub=_sub(out,slot,equip_type,subposition);current=_set(sub,plan)
    row=_random_row(slot,equip_type,subposition,current[0])
    cap=learn['nGongliMaxSubPos1'if subposition==0 else'nGongliMaxSubPos2']
    sets=[r for r in resources()['EquipFumoSetTable']if r['eEquipType']==equip_type and slot in r['nEquipPosArray']and r['eFumoSubPos']==subposition]
    if len(sets)!=1:raise ValueError('天心铸原属性组不唯一')
    if row['nMoney17Count']or row['nMoney18Count']:raise ValueError('天心铸特殊货币尚无原账本映射')
    if row['nItemIDArray']:raise ValueError('本批原表之外的天心铸材料费用尚未核验')
    count=10 if command['is_ten_pull'] else 1
    results=[]
    for i in range(count):
        score,attribute=_roll_fumo_candidate(slot,equip_type,subposition,current[0],current[1],current[4]+i,row,cap,sets[0]['nSetID'],randbelow)
        results.append([score,attribute])
    sub['spares']=results
    current[2:4]=[0,0]
    return dict(progress=out,costs={'silver_total':row['nMoney2Count']*count},
        response=[p.txz_pull_response(command,sub=sub,ret=0)],
        fumo_result=dict(slot=slot,equip_type=equip_type,subposition=subposition,
            is_ten_pull=command['is_ten_pull'],count=count,
            score=results[0][0],attr_id=results[0][1],results=results,
            random_row=row['nID'],policy=copy.deepcopy(CANDIDATE_POLICY),source_sha256=SOURCE_SHA256))

def quote_txz_confirm(role,progress,command,now):
    """新版天心铸面板 0x4385 保留(operation=2)/替换(operation=1)单次或十连候选。"""
    if command['action']!='fumo_txz_confirm':raise ValueError('非天心铸确认命令')
    out=copy.deepcopy(progress)
    slot=command['slot'];equip_type=command['equip_type'];subposition=command['subposition'];plan=command['plan']
    learn=_learned_row(out,slot,equip_type)
    sub=_sub(out,slot,equip_type,subposition);current=_set(sub,plan)
    spares=sub.get('spares',[])
    if not spares:raise ValueError('没有可保留或替换的天心铸结果')
    random_row=_random_row(slot,equip_type,subposition,current[0])
    if command['operation']==2:
        current[4]=min(current[4]+len(spares),random_row['nLuckCredit'])
    else:
        idx=command['spare_index']
        if not 0<=idx<len(spares):raise ValueError('天心铸候选索引越界')
        chosen_score,chosen_attr=spares[idx]
        max_primary=learn['nGongliMaxSubPos1'];max_secondary=learn['nGongliMaxSubPos2']
        primary=_set(_sub(out,slot,equip_type,0),plan)
        secondary=_set(_sub(out,slot,equip_type,1),plan)
        full=primary[0]>=max_primary and secondary[0]>=max_secondary
        destinations=[_set(sub,plan)]if full else sub['sets']
        old=current[0]
        for target in destinations:
            target[0:2]=[chosen_score,chosen_attr]
            if target[0]>old:target[4]=0
    sub['spares']=[]
    current[2:4]=[0,0]
    return dict(progress=out,response=[p.txz_sub_sync(slot,subposition,equip_type,sub),p.txz_confirm_response(command,ret=0)])

def failure(command,error):
    if command['action']=='fumo_learn':return []
    if command['action']=='fumo_txz_pull':return p.txz_pull_response(command,ret=-120008)
    if command['action']=='fumo_txz_confirm':return p.txz_confirm_response(command,ret=-120008)
    return p.operation_response(command,-120008)

@lru_cache(maxsize=1)
def attribute_resources():
    raw=(ROOT/'fumo_attribute_coefficients.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='1ad5bcb923b58a04e5aa12b3a0e757baf8ed8da02dab930259492405a2349f9f':
        raise ValueError('天心铸原属性映射已改变')
    return json.loads(raw)

def attribute_preview(attr_id,score,equip_type,career):
    """复原1E66490的自然数值，保留percent精度，不在此猜515点数换算。"""
    row=next((r for r in resources()['EquipFumoAttrTable']if r['nID']==attr_id),None)
    if row is None or not row['nGongliMin']<=score<=row['nGongliMax']:raise ValueError('天心铸属性或功力区间不存在')
    if not any(r['nSetID']==row['nSetID']and r['eEquipType']==equip_type for r in resources()['EquipFumoSetTable']):
        raise ValueError('天心铸属性与PVE/PVP类型不符')
    original=attribute_resources();coeff=original['coefficients'][str(equip_type)][str(career)]
    def fp(v):return struct.unpack('<f',struct.pack('<f',float(v)))[0]
    remaining=fp(score);primary=[0.0]*6;fight={}
    # 原fixed数组按类型赋值，同时从功力预算扣除每项自然数值*原系数。
    for kind,types,values in (
        ('primary',row['eAddPrimeAttrTypeArray'],row['nAddPrimeAttrValueArray']),
        ('fight',row['eAddAttrTypeArray'],row['nAddAttrValueArray'])):
        for key,value in zip(types,values):
            value=fp(value)
            if kind=='primary':primary[key]=value
            else:fight[key]=value
            remaining=fp(remaining-fp(value*coeff[kind].get(str(key),0.0)))
    total=fp(sum(row['nMultiPrimeAttrWeightArray'])+sum(row['nMultiAttrWeightArray']))
    for kind,types,weights in (
        ('primary',row['eMultiPrimeAttrTypeArray'],row['nMultiPrimeAttrWeightArray']),
        ('fight',row['eMultiAttrTypeArray'],row['nMultiAttrWeightArray'])):
        if kind=='fight':total=fp(sum(weights))
        for key,weight in zip(types,weights):
            if total<=0:raise ValueError('天心铸原多属性权重非法')
            allocation=fp(fp(fp(weight)/total)*remaining)
            total=fp(total-fp(weight));remaining=fp(remaining-allocation)
            coefficient=fp(coeff[kind].get(str(key),0.0))
            raw=0.0 if coefficient==0 else fp(allocation/coefficient)
            precision=1.0 if kind=='primary'else original['attributes'][str(key)]['precision']
            quantized=fp(fp(int(fp(raw/precision)))*precision)
            remaining=fp(remaining+fp(fp(raw-quantized)*coefficient))
            if kind=='primary':primary[key]+=quantized
            else:fight[key]=fp(fight.get(key,0.0)+quantized)
    values=[]
    for key,value in sorted(fight.items()):
        spec=original['attributes'][str(key)]
        values.append(dict(fumo_type=key,name=spec['name'],wire_index=spec['wire_index'],value=value,precision=spec['precision']))
    return dict(attr_id=attr_id,score=score,equip_type=equip_type,career=career,primary=primary,attributes=values,
        unspent_budget=remaining,add_zhuomo_max=row['nAddEnhanceLevelMax'],
        policy='original-client1E66490-float32-inverse-budget-natural-values')

def sources(progress,equipped,career,*,active_container=1,catalog=None):
    """当前生效装备对应天心铸的标准平坦属性；评分修正与fight91/99分开。"""
    from equipment_attributes import select_equipment
    from additional_attributes import definitions,f32
    from native_attribute_units import wire_precision
    if catalog is None:
        from native_equipment_catalog import catalog as current_catalog
        catalog=current_catalog()
    result=[];definitions_by_name=definitions();plan=progress['cur_fumo_plan']
    set_rows=resources()['EquipFumoSetTable']
    for item in select_equipment(equipped,active_container):
        slot=item.position
        if not 0<=slot<13:continue
        equip_type=catalog.row(item.template_id)['equip_type']
        if equip_type not in (1,2):continue
        domains=progress['slots'][slot]['fumo']
        if len(domains)<equip_type:continue
        for subposition,sub in enumerate(domains[equip_type-1]):
            if len(sub['sets'])<=plan:continue
            score,attr_id,*unused=sub['sets'][plan]
            if not attr_id:continue
            attr=next(r for r in resources()['EquipFumoAttrTable']if r['nID']==attr_id)
            if not any(r['nSetID']==attr['nSetID']and r['eEquipType']==equip_type and slot in r['nEquipPosArray']and r['eFumoSubPos']==subposition for r in set_rows):
                raise ValueError('保存天心铸属性不属于当前装备位或条目')
            preview=attribute_preview(attr_id,score,equip_type,career);fight=[0]*169;rating=pve_rating=0
            for field in preview['attributes']:
                if field['name']=='E_RES_ATTR_ZHANLI':rating+=field['value'];continue
                if field['name']=='E_RES_ATTR_JIANXIN':pve_rating+=field['value'];continue
                index=field['wire_index'];definition=definitions_by_name[field['name']]
                precision=float(wire_precision(index,definition['m_fPrecision']))
                fight[index]+=int(f32(f32(field['value'])*f32(1/precision)))
            result.append(dict(source_key=f'equipment_fumo:{slot}:{equip_type}:{subposition}:{plan}:{attr_id}',
                source_kind='equipment_fumo',primary=preview['primary'],fight=fight,
                explicit_rating=int(rating),explicit_pve_rating=int(pve_rating),
                slot=slot,equip_type=equip_type,subposition=subposition,plan=plan,attr_id=attr_id,
                native_budget=score,add_zhuomo_max=preview['add_zhuomo_max'],
                unspent_budget=preview['unspent_budget'],policy=preview['policy'],source_sha256=SOURCE_SHA256))
    return result
