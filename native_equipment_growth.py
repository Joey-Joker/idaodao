"""共享部位精工、琢磨：原材料/分段经验/费用/疲劳时间，纯事务计划。"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json
import equipment_growth_protocol as protocol

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/equipment_growth/1575b50dc9d74bc58c643d8c85062be8_growth_resources.json'
SOURCE_SHA256='2593ed87692e2972bd6d5524b1239df19a92d1b708d809e436a0dabd54403bc0'
REQUESTS=protocol.REQUESTS

@lru_cache(maxsize=1)
def resources():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('装备成长原资源已改变')
    source=json.loads(raw)
    if not source['capture_complete']or not source['conditions']['capture_complete']:raise ValueError('装备成长原资源不完整')
    return {name:table['rows']for name,table in source['conditions']['tables'].items()}

def gain(material,level,action):
    if action=='jinggong':base,full,levels,rates='nEnhanceExp','nFullEnhanceLevel','nEnhanceLevelArray','nEnhanceRateArray'
    elif action=='zhuomo':base,full,levels,rates='nJiangXinExp','nFullJiangxinLevel','nJiangXinLevelArray','nJiangXinRateArray'
    else:raise ValueError('未知装备成长操作')
    # 原2904E85..2904FF1：小于全效等级用1000，否则取首个严格大于当前等级的段。
    if level<material[full]:rate=1000
    else:rate=next((rate for ceiling,rate in zip(material[levels],material[rates])if level<ceiling),0)
    return material[base]*rate//1000

def _rows(action):
    prefix='EquipEnhance'if action=='jinggong'else'EquipJiangXin'
    data=resources()
    return {row['nLevel']:row for row in data[prefix+'ExpTable']},data[prefix+'LevelTable']

def quote(role,progress,command,now):
    action=command['action'];slot=command['slot'];actor_level=role['level']
    if action not in ('jinggong','zhuomo'):raise ValueError('未知装备成长操作')
    params=resources()['EquipEnhanceParam'][0]
    positions=params['nEnhancePosArray'if action=='jinggong'else'nJiangXinPosArray']
    if slot not in positions:raise ValueError('该部位不支持精工或琢磨')
    if command['material_container']!=2:raise ValueError('成长材料须在普通背包')
    item=next((row for row in role['inventory']if row['container']==2 and row['position']==command['material_position']),None)
    count=command['count']
    if item is None or type(item.get('count'))is not int or item['count']<count or item.get('subtype',0)!=0:
        raise ValueError('成长材料数量不足或物品类型错误')
    material=next((row for row in resources()['EquipMaterialTable']if row['nItemID']==item['template_id']),None)
    if material is None or slot not in material['nPosArray']:raise ValueError('该材料不能用于此部位')
    out=copy.deepcopy(progress);row=out['slots'][slot]
    level_key,exp_key=action+'_level',action+'_exp'
    level=row.get(level_key,0);exp=row.get(exp_key,0)
    exp_rows,attribute_rows=_rows(action)
    level_field='nEnhanceLevel'if action=='jinggong'else'nJiangXinLevel'
    defined={r[level_field]for r in attribute_rows if r['nPosition']==slot}
    maximum=max(r['nLevel']for r in exp_rows.values()if r['nRequireActorLevel']<=actor_level and r['nLevel']in defined)
    if level>=maximum:raise ValueError('已达到当前角色等级的部位成长上限')
    config=next(r for r in resources()['EquipCdCfgTable']if r['eType']==(0 if action=='jinggong'else 1))
    cd_key=action+'_cd';before_cd=out[cd_key]
    if before_cd>now+config['iLimitOPTime']:raise ValueError('成长疲劳时间已达到本次操作上限')
    used=money=cd_exp=0
    while used<count and level<maximum:
        amount=gain(material,level,action)
        if amount<=0:break
        used+=1
        # 输入材料可能跨多级。每段按原下一等级的每经验单价计费；原UI保留末件溢出经验。
        while amount:
            target=exp_rows[level+1]
            needed=target['nExp']-exp
            if needed<=0:raise ValueError('保存的装备成长经验与原等级表不符')
            add=min(amount,needed)if level<maximum else amount
            money+=add*target['nMoney']
            if target['nCdActorLevel']>actor_level:cd_exp+=add
            exp+=add;amount-=add
            if level<maximum and exp>=target['nExp']:level+=1;exp-=target['nExp']
    if not used:raise ValueError('该等级使用此材料不能获得经验')
    added_cd=cd_exp//config['iExp']*config['iIncCD']
    after_cd=max(int(now),before_cd)+added_cd if added_cd else before_cd
    if after_cd>now+config['iCDUplimit']:raise ValueError('本次材料超过原成长疲劳上限')
    row[level_key]=level;row[exp_key]=exp;out[cd_key]=after_cd
    return dict(progress=out,costs={'silver_total':money},consumes=[dict(guid=item['guid'],count=used)],
        response=protocol.upgrade_response(action,slot),growth_result=dict(action=action,slot=slot,used=used,
        level=level,exp=exp,money=money,cooldown_added=added_cd,source_sha256=SOURCE_SHA256))

def jinggong_sources(progress):
    from additional_attributes import definitions
    from native_attribute_units import wire_precision
    mapping={'nATKWaigongMin':'WAIGONG_ATK_MIN','nATKWaigongMax':'WAIGONG_ATK_MAX',
        'nATKNeigongMin':'NEIGONG_ATK_MIN','nATKNeigongMax':'NEIGONG_ATK_MAX',
        'nDEFWaigong':'WAIGONG_DEF','nHpMax':'MAX_HP','nMpMax':'MAX_MP'}
    index={(r['nPosition'],r['nEnhanceLevel']):r for r in resources()['EquipEnhanceLevelTable']}
    result=[];defs=definitions()
    for slot,state in enumerate(progress['slots']):
        level=state.get('jinggong_level',0)
        if not level:continue
        row=index[(slot,level)];fight=[0]*169
        for name,suffix in mapping.items():
            value=row[name]
            if not value:continue
            definition=defs['E_RES_ATTR_'+suffix];wire_index=int(definition['Id'])-1
            precision=wire_precision(wire_index,definition['m_fPrecision'])
            fight[wire_index]+=int(value/precision)
        result.append(dict(source_key='equipment_jinggong:'+str(slot),source_kind='equipment_jinggong',
            primary=[0]*6,fight=fight,slot=slot,level=level,source_sha256=SOURCE_SHA256))
    return result

def zhuomo_coefficients(progress):
    index={(r['nPosition'],r['nJiangXinLevel']):r for r in resources()['EquipJiangXinLevelTable']}
    return {slot:copy.deepcopy(index[(slot,state['zhuomo_level'])])for slot,state in enumerate(progress['slots'])if state.get('zhuomo_level',0)}

ZHUOMO_CANDIDATE_POLICY={
    'status':'2026-11-05用户明确批准，生产按此离线白字范围生效。',
    'scope':'仅当前生效PVP装备的固定白字，按原fAttrRate增加；不放大五维、装备附加词条、套装、心法、灵势或其它成长。',
    'blacklist':'按原EJE枚举排除内功免伤等级18、伤害加深等级23；枚举外属性不扩大。',
    'rounding':'增量按float32相乘，再按现有属性协议精度截断。',
    'difference':'原客户端只证实倍率、PVP生效和黑名单，缺少服务端适用集合及取整次序；白字集合与增量取整属于明确离线重建。',
}

def zhuomo_white_candidate(progress,equipped,*,active_container=1,catalog=None):
    import struct
    from equipment_attributes import select_equipment,fixed_fields,DIRECT
    from additional_attributes import definitions,f32
    from native_attribute_units import wire_precision
    if catalog is None:
        from native_equipment_catalog import catalog as current_catalog
        catalog=current_catalog()
    raw=(HERE/'static/equipment_growth/zhuomo_blacklist.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='6c37ae8e0da91ef69a7a800d4fa26a8ebdfea8fd622296452363713b80d73ed8':
        raise ValueError('琢磨原黑名单资源已改变')
    original=json.loads(raw);blocked={r['nAttrType']for r in original['rows']}
    allowed={r['name'][len('EJE_ATTR_'):]for r in original['enums']if r['value']not in blocked and r['value']>0}
    fields={r['name']:r for r in fixed_fields()};defs=definitions();result=[];coeffs=zhuomo_coefficients(progress)
    direct=dict(DIRECT,nATKDingli=('FENGMANG_ATK',),nDEFDingli=('FENGMANG_DEF',))
    for item in select_equipment(equipped,active_container):
        slot=item.position
        if slot not in coeffs:continue
        row=catalog.row(item.template_id)
        if row['equip_type']!=2:continue
        raw_item=bytes.fromhex(row['raw_hex']);ratio=coeffs[slot]['fAttrRate'];fight=[0]*169;applied=[]
        for name,suffixes in direct.items():
            if name not in fields:continue
            for suffix in suffixes:
                if suffix not in allowed:continue
                spec=fields[name];value=struct.unpack_from('<f'if name.startswith('f')else'<i',raw_item,spec['offset'])[0]
                if not value:continue
                definition=defs['E_RES_ATTR_'+suffix];index=int(definition['Id'])-1
                precision=wire_precision(index,definition['m_fPrecision'])
                delta=int(f32(f32(value)*f32(ratio))/float(precision))
                fight[index]+=delta
                applied.append(dict(field=name,value=value,rate=ratio,wire_index=index,delta=delta))
        result.append(dict(source_key='equipment_zhuomo:'+str(slot),source_kind='equipment_zhuomo',
            slot=slot,level=progress['slots'][slot]['zhuomo_level'],primary=[0]*6,fight=fight,
            fields=applied,policy=copy.deepcopy(ZHUOMO_CANDIDATE_POLICY),source_sha256=SOURCE_SHA256))
    return result

def failure(command,error):return protocol.upgrade_response(command['action'],command['slot'],-120008)
