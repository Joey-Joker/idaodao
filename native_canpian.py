"""洞见容器与心法批注的纯计划；调用方在同一个 Store 原子提交。

容器9来自原1D422BC→29E3EF0。页为原435F/4370的10个位置。
原概率未恢复；使用用户确认的原合法池均匀抽取，达到解锁等级必出且可重复。
"""
import copy,json,struct
from functools import lru_cache
from native_items import NormalItem,build_update
import xinfa_fragment_item as fragment
import canpian_protocol as wire
import xinfa_catalog
import canpian_random_policy

REQUESTS=wire.REQUESTS
CONTAINER=9
_DEFAULT_DRAW=object()


def decode_request(mid,inner,actor):return wire.decode_request(mid,inner,actor)


def _integer(value,low,high,label):
    if type(value)is not int or not low<=value<=high:raise ValueError(label)
    return value


def state(progress):
    current=progress.get('canpian')
    count=len(progress.get('page_names')or['心法一'])
    if current is None:return dict(pages=[[-1]*10 for _ in range(count)],teji_unlock_fail_times=0)
    if type(current)is not dict or set(current)!={'pages','teji_unlock_fail_times'}:raise ValueError('洞见保存字段无效')
    pages=current['pages']
    if type(pages)is not list or not 1<=len(pages)<=10:raise ValueError('洞见保存页数无效')
    for page in pages:
        if type(page)is not list or len(page)!=10:raise ValueError('洞见保存批注位置无效')
        for pos in page:_integer(pos,-1,65535,'洞见保存容器位置无效')
        occupied=[v for v in page if v>=0]
        if len(occupied)!=len(set(occupied)):raise ValueError('同页不能重复批注同一件洞见')
    _integer(current['teji_unlock_fail_times'],0,2**31-1,'洞见特技解锁计数无效')
    result=copy.deepcopy(current)
    while len(result['pages'])<count:result['pages'].append([-1]*10)
    if len(result['pages'])>10:raise ValueError('洞见页数超过原协议上限')
    return result


def validate_saved(progress,fragments):
    current=state(progress);positions={r.position for r in fragments}
    for page in current['pages']:
        if any(p>=0 and p not in positions for p in page):raise ValueError('洞见批注引用了不存在的容器物品')


def initial(actor,progress):
    current=state(progress)
    return [wire.actor_info(current['pages'],current['teji_unlock_fail_times'])]


def attribute_sources(progress,fragments,jingmai_progress):
    """原主/副属性随心法倍率，特技基础属性不随倍率；特技额外项另列待接。"""
    from xinfa_attributes import slot_weights
    current=state(progress);page=current['pages'][progress.get('page',0)]
    weights=slot_weights(jingmai_progress,progress);by_pos={row['position']:row for row in fragments}
    c=_catalog();sub={int(r['nAttrID']):r for r in c['tables']['XinfaCanpianSubAttrTable']['rows']}
    teji={int(r['nAttrID']):r for r in c['tables']['XinfaCanpianTejiAttrTable']['rows']}
    result=[];pending=[];skipped=[]
    for canpian_pos,cont_pos in enumerate(page):
        if cont_pos<0:continue
        item=_physical(by_pos[cont_pos],CONTAINER);slot=canpian_pos//2
        # 更换或卸下心法后旧批注不能凭空生效；只保留原表允许的实际装备关联。
        page_key=str(progress.get('page',0))
        if (str(slot)not in progress.get('pages',{}).get(page_key,{})and
            str(slot)not in progress.get('pages_new',{}).get(page_key,{})):
            skipped.append(dict(canpian_pos=canpian_pos,reason='no_equipped_xinfa'));continue
        definition,heart=_heart(progress,canpian_pos)
        if str(slot)in progress.get('pages_new',{}).get(page_key,{}):
            # 原301C3F3把心法2的source_position映射回旧心法实体后更新槽位。
            heart=progress['bag'][str(heart['source_position'])]
        if int(definition.get('m_nCanpianGroupID'+str(canpian_pos%2+1),'0'))!=c['groups'][item['template_id']]:
            skipped.append(dict(canpian_pos=canpian_pos,reason='xinfa_group_mismatch'));continue
        value=item['xinfa_fragment']
        def add(row,kind,weight):
            aid=int(row['nEquipAdditAttrID'])
            if aid:result.append(dict(source='canpian_'+kind,slot=slot,canpian_pos=canpian_pos,
                cont_pos=cont_pos,guid=item['guid'],attr_id=aid,weight=weight))
        add(c['prime'][value['prime_attr_id']],'prime',weights[slot])
        # 原29ECD1C读取old Xinfa实体+0xB，即position前缀2B后的bCycle；不是bLevel。
        for attr in value['sub_attr_ids']:
            row=sub[attr]
            if heart.get('cycle',0)>=int(row['nEffectXinfaLevel']):add(row,'sub',weights[slot])
        for attr in value['teji_attr_ids']:
            row=teji[attr];add(row,'teji','1')
            # 原XML省略的可选静态加成是0；技能增强型特技没有这个字段。
            extra=int(row.get('nEffectEquipAdditAttrID','0'))
            if int(row['nEffectXinfaID'])==int(definition['m_nID'])and extra:
                pending.append(dict(slot=slot,canpian_pos=canpian_pos,cont_pos=cont_pos,
                    attr_id=extra,reason='specific_xinfa_extra_weight_not_recovered'))
    return dict(sources=result,pending_effects=pending,skipped=skipped)


@lru_cache(maxsize=1)
def _catalog():
    tables=fragment.resources()['tables']
    groups={}
    for row in tables['XinfaCanpianGroupTable']['rows']:
        for item in row['arrays']['nItemIDArray']:groups[int(item['v'])]=int(row['nGroupID'])
    prime={int(r['nAttrID']):r for r in tables['XinfaCanpianPrimeAttrTable']['rows']}
    levels={(r['eItemQuality'],int(r['nLevel'])):r for r in tables['XinfaCanpianExpLevelTable']['rows']}
    captures=json.loads(fragment.TEMPLATE_PATH.read_bytes())['conditions']['rows']
    return dict(tables=tables,groups=groups,prime=prime,levels=levels,templates=captures)


def _physical(row,container):
    if ('count'not in row or row['container']!=container or row['count']!=1 or
        row['subtype']!=fragment.SUBTYPE or row['xinfa_fragment']is None):raise ValueError('该位置没有独立洞见残篇')
    fragment.validate_item(row['template_id'],row['xinfa_fragment'])
    return row


def _heart(progress,canpian_pos):
    slot=canpian_pos//2;page=str(progress.get('page',0))
    if str(slot)in progress.get('pages_new',{}).get(page,{}):
        pos=progress['pages_new'][page][str(slot)];row=progress['new_bag'][str(pos)];sid=row['source_id']
    else:
        pos=progress.get('pages',{}).get(page,{}).get(str(slot))
        if pos is None:raise ValueError('请先在对应位置装备心法')
        row=progress['bag'][str(pos)];sid=row['id']
    return xinfa_catalog.definition(sid),row


def _mountable(progress,canpian_pos,item):
    definition,_=_heart(progress,canpian_pos)
    key='m_nCanpianGroupID'+str(canpian_pos%2+1)
    if int(definition.get(key,'0'))!=_catalog()['groups'][item['template_id']]:raise ValueError('该洞见类型不能批注此心法位置')
    lock=next(r for r in _catalog()['tables']['XinfaCanpianLockTable']['rows']if int(r['nXinfaSlot'])==canpian_pos//2)
    if lock['bIsUnlock']!='TRUE':raise ValueError('原洞见批注槽尚未开放')


def _f32(value):return struct.unpack('<f',struct.pack('<f',float(value)))[0]


def _quality(item,c):
    raw=bytes.fromhex(c['templates'][str(item['template_id'])]['raw_hex'])
    # 原4B5DE00/27/4E枚举：ITEM_QUALITY_3/4/5=2/3/4。
    return struct.unpack_from('<I',raw,0x10)[0]+1


def _upgrade(item,amount,draw):
    _integer(amount,1,2**31-1,'洞见修为投入数量无效')
    before=fragment.validate_item(item['template_id'],item['xinfa_fragment']);after=copy.deepcopy(before)
    c=_catalog();tid=item['template_id'];prime=c['prime'][before['prime_attr_id']]
    level=int(prime['nLevel']);old_level=level
    maximum=max(int(r['nLevel'])for r in c['prime'].values()if int(r['nItemID'])==tid)
    quality='ITEM_QUALITY_'+str(_quality(item,c))
    exp=before['exp'];remaining=sum(int(c['levels'][(quality,n)]['nExpLimit'])for n in range(level,maximum))-exp
    if level==maximum or amount>remaining:raise ValueError('洞见修为投入超过原主属性等级上限')
    left=amount;money=0
    while left:
        source=c['levels'][(quality,level)];limit=int(source['nExpLimit'])
        if not 0<=exp<limit:raise ValueError('洞见本级经验与原等级不匹配')
        used=min(left,limit-exp)
        money+=int(_f32(_f32(used)*_f32(source['nSuiyinCostPerExp'])))
        exp+=used;left-=used
        if exp==limit:level+=1;exp=0
    after.update(exp=exp,prime_attr_id=int(next(r['nAttrID']for r in c['prime'].values()if int(r['nItemID'])==tid and int(r['nLevel'])==level)))
    common,=c['tables']['XinfaCanpianCommonTable']['rows']
    for kind,table,key in (('sub','XinfaCanpianSubAttrTable','sub_attr_ids'),('teji','XinfaCanpianTejiAttrTable','teji_attr_ids')):
        needed=(sum(level>=int(common['nSubAttr'+str(i)+'UnlockLevel'])for i in range(1,5))if kind=='sub'else int(level>=int(common['nTejiAttrUnlockLevel'])))
        for position in range(len(after[key]),needed):
            pool=sorted(int(r['nAttrID'])for r in c['tables'][table]['rows']if int(r['nAttrPos'])==position and any(int(v['v'])==tid for v in r['arrays']['nItemIDArray']))
            if not pool:continue # 本品质原表没有这个槽，例如蓝品没有第三、第四副属性。
            if draw is None:raise ValueError('洞见随机规则已显式禁用；本次升级未扣费')
            after[key].append(draw(kind,tid,position,pool))
    fragment.validate_item(tid,after)
    return after,dict(xiuwei=amount,bound_silver=money),dict(old_level=old_level,new_level=level,random_slots=(len(after['sub_attr_ids'])-len(before['sub_attr_ids'])+len(after['teji_attr_ids'])-len(before['teji_attr_ids'])))


def quote(role,progress,command,wall_now,*,draw=_DEFAULT_DRAW):
    approved=draw is _DEFAULT_DRAW and command['mid']in(0x4366,0x4368,0x436a)
    if approved:draw=canpian_random_policy.Draw(role['lingshi_seed'])
    new=copy.deepcopy(progress);current=state(new)
    if command['mid']!=0x435e:new['canpian']=current
    inventory=copy.deepcopy(role['inventory']);fragments=copy.deepcopy(role['xinfa_fragments'])
    page_index=_integer(progress.get('page',0),0,len(current['pages'])-1,'洞见当前页无效');page=current['pages'][page_index]
    by_pos={r['position']:r for r in fragments}
    def selected(position):
        _integer(position,0,65535,'洞见容器位置无效')
        if position not in by_pos:raise ValueError('该洞见容器位置为空')
        return _physical(by_pos[position],CONTAINER)
    mid=command['mid'];notifications=[];costs={};grants=[];consumes=[];change=False;source={}
    if mid==0x435e:reply=wire.actor_info(current['pages'],current['teji_unlock_fail_times'])
    elif mid==0x4360:
        slot=_integer(command['bag_pos'],0,65535,'洞见背包位置无效')
        item=next((r for r in inventory if r['container']==2 and r['position']==slot),None)
        if item is None:raise ValueError('指定背包位置为空')
        _physical(item,2);destination=next((p for p in range(65536)if p not in by_pos),None)
        if destination is None:raise ValueError('洞见容器位置已用尽')
        inventory.remove(item);item.update(container=CONTAINER,position=destination);fragments.append(item);change=True
        notifications=[build_update([NormalItem(**item)],clear=[(2,slot)])]
        reply=wire.swap_in_response(slot,destination);source=dict(guid=item['guid'],from_slot=slot,to_slot=destination)
    elif mid in(0x4362,0x4364):
        position=_integer(command['canpian_pos'],0,9,'洞见批注位置无效')
        if mid==0x4362:
            item=selected(command['cont_pos']);_mountable(progress,position,item)
            page[:]=[-1 if p==command['cont_pos']else p for p in page];page[position]=command['cont_pos']
            reply=wire.mount_response(position,command['cont_pos'])
        else:
            page[position]=-1;reply=wire.unmount_response(position)
        notifications=[wire.page_sync(page_index,page)]
    elif mid==0x436e:
        a=_integer(command['source_pos'],0,9,'洞见源批注位置无效');b=_integer(command['destination_pos'],0,9,'洞见目标批注位置无效')
        if page[a]>=0:_mountable(progress,b,selected(page[a]))
        if page[b]>=0:_mountable(progress,a,selected(page[b]))
        page[a],page[b]=page[b],page[a]
        reply=wire.swap_response(a,page[a],b,page[b]);notifications=[wire.page_sync(page_index,page)]
    elif mid==0x4366:
        item=selected(command['cont_pos']);payload,costs,source=_upgrade(item,command['xiuwei'],draw)
        item['xinfa_fragment']=payload;change=True
        notifications=[build_update([NormalItem(**item)])];reply=wire.upgrade_response(command['cont_pos'])
    elif mid in(0x4368,0x436a):
        item=selected(command['cont_pos']);c=_catalog();common,=c['tables']['XinfaCanpianCommonTable']['rows']
        kind='sub'if mid==0x4368 else'teji';key='sub_attr_ids'if kind=='sub'else'teji_attr_ids'
        position=(_integer(command['attr_pos'],0,3,'洞见副属性位置无效')if kind=='sub'else 0)
        if kind=='sub'and position>=len(item['xinfa_fragment'][key]):raise ValueError('该洞见副属性尚未解锁')
        if kind=='teji'and int(c['prime'][item['xinfa_fragment']['prime_attr_id']]['nLevel'])<int(common['nTejiAttrUnlockLevel']):raise ValueError('洞见原特技等级尚未达到')
        table='XinfaCanpianSubAttrTable'if kind=='sub'else'XinfaCanpianTejiAttrTable'
        pool=sorted(int(r['nAttrID'])for r in c['tables'][table]['rows']if int(r['nAttrPos'])==position and any(int(v['v'])==item['template_id']for v in r['arrays']['nItemIDArray']))
        if not pool:raise ValueError('原洞见词条池不存在')
        quality=str(_quality(item,c))
        material=int(common['nSubAttrResetCostItemIDQuality'+quality]if kind=='sub'else common['nTejiAttrResetCostItemID'])
        needed=int(common['nSubAttrResetCostItemNumQuality'+quality]if kind=='sub'else common['nTejiAttrResetCostItemNum'])
        money=int(common['nSubAttrResetCostSuiyinQuality'+quality]if kind=='sub'else common['nTejiAttrResetCostSuiyin'])
        requested=command['cost_items']
        if type(requested)is not list or not 1<=len(requested)<=16:raise ValueError('洞见推敲需要原材料位置')
        seen=set();total=0;bound=0
        for row in requested:
            bag_pos=_integer(row['position'],0,65535,'洞见推敲材料位置无效');count=_integer(row['count'],1,65535,'洞见推敲材料数量无效')
            if bag_pos in seen:raise ValueError('洞见推敲材料位置重复')
            seen.add(bag_pos)
            material_item=next((r for r in inventory if r['container']==2 and r['position']==bag_pos),None)
            if material_item is None or material_item['template_id']!=material or material_item['subtype']!=0 or material_item['count']<count:raise ValueError('指定位置不是足够的原洞见推敲材料')
            total+=count;bound|=material_item['flags']&1;consumes.append(dict(guid=material_item['guid'],count=count))
        if total!=needed:raise ValueError('洞见推敲材料数量不等于原成本')
        if draw is None:raise ValueError('洞见随机规则已显式禁用；本次未扣费')
        old=(item['xinfa_fragment'][key][position]if position<len(item['xinfa_fragment'][key])else None)
        drawn=draw(kind,item['template_id'],position,pool)
        if position==len(item['xinfa_fragment'][key]):item['xinfa_fragment'][key].append(drawn)
        else:item['xinfa_fragment'][key][position]=drawn
        item['flags']|=bound;fragment.validate_item(item['template_id'],item['xinfa_fragment'])
        costs=dict(bound_silver=money);change=True;notifications=[build_update([NormalItem(**item)])]
        reply=(wire.sub_reset_response(command['cont_pos'],position)if kind=='sub'else wire.teji_reset_response(command['cont_pos']))
        source=dict(kind=kind,old_attr_id=old,new_attr_id=drawn,eligible_pool=pool,
            binding_policy='offline-preserve-bound-material-v1',original_binding_recovered=False)
    elif mid==0x436c:
        positions=command['positions']
        if type(positions)is not list or not 1<=len(positions)<=16:raise ValueError('洞见每次回收数量应为1至16件')
        references=[];total_exp=0;flags=0;c=_catalog();common,=c['tables']['XinfaCanpianCommonTable']['rows']
        item_exp={int(r['nItemID']):int(r['nExpEqual'])for r in c['tables']['XinfaCanpianItemExpTable']['rows']}
        seen=set()
        for position in positions:
            container=_integer(position['container'],0,255,'洞见回收容器无效')
            slot=_integer(position['position'],0,65535,'洞见回收位置无效')
            if container not in(2,CONTAINER):raise ValueError('洞见回收仅支持背包及洞见容器')
            if (container,slot)in seen:raise ValueError('洞见回收列表有重复物品')
            seen.add((container,slot))
            item=(selected(slot)if container==CONTAINER else next((r for r in inventory if r['container']==2 and r['position']==slot),None))
            if item is None:raise ValueError('洞见回收位置为空')
            _physical(item,container)
            if container==CONTAINER and slot in page:raise ValueError('请先卸下当前批注的洞见再回收')
            quality=_quality(item,c);prime=c['prime'][item['xinfa_fragment']['prime_attr_id']]
            spent=sum(int(c['levels'][('ITEM_QUALITY_'+str(quality),n)]['nExpLimit'])for n in range(1,int(prime['nLevel'])))+item['xinfa_fragment']['exp']
            # 原29E7102/20/3E与714D：float32(已投经验×品质倍率 + ItemExp基值)，单件截断后合计。
            total_exp+=int(_f32(_f32(_f32(spent)*_f32(common['fExpPayBackRatioQuality'+str(quality)]))+_f32(item_exp[item['template_id']])))
            flags|=item['flags']&1;references.append(item)
        count=total_exp//int(common['nXiuweiPkgRatio'])
        if count<=0:raise ValueError('洞见回收不足一份原修为丹')
        for item in references:
            (inventory if item['container']==2 else fragments).remove(item)
        removed={r['position']for r in references if r['container']==CONTAINER}
        for index,values in enumerate(current['pages']):
            if any(p in removed for p in values):
                values[:]=[-1 if p in removed else p for p in values];notifications.append(wire.page_sync(index,values))
        notifications.insert(0,build_update([],clear=[(r['container'],r['position'])for r in references]))
        remaining=count
        while remaining:
            part=min(remaining,65535);grants.append(dict(template_id=int(common['nXiuweiPkgItemID']),count=part,flags=flags));remaining-=part
        change=True;reply=wire.recycle_response(positions)
        source=dict(recycled_guids=[r['guid']for r in references],returned_exp=total_exp,reward_count=count,
            reward_template=int(common['nXiuweiPkgItemID']),binding_policy='offline-preserve-any-bound-input-v1',original_binding_recovered=False)
    else:raise ValueError('洞见操作尚未恢复')
    plan=dict(progress=new,costs=costs,materials=[],consumes=consumes,grants=grants,skills=[],response=reply,notifications=notifications,source=source)
    if approved:source.update(canpian_random_policy.metadata(draw))
    if change:
        plan['canpian_transfer']=dict(expected_inventory=copy.deepcopy(role['inventory']),inventory=inventory,
            expected_fragments=copy.deepcopy(role['xinfa_fragments']),fragments=fragments)
    return plan
