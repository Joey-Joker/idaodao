"""原457A已拥有心法承武、4576原属性组凝心；保持物品与费用不变。"""
from copy import deepcopy
import re

import xinfa_catalog as catalog
from xinfa_tengxin import check_gates
from xinfa_tengxin_protocol import chengwu_response,ningxin_response
from xinfa_protocol import info
from xinfa_skills import metadata


def quote(role,progress,request,now):
    check_gates(role)
    new=deepcopy(progress);position=request['position']
    row=new.get('new_bag',{}).get(str(position))
    if row is None:raise ValueError('该位置没有新心法')
    if request['mid']==0x457a:
        slot=request['slot']
        if not 0<=slot<len(row['cw_ids']):raise ValueError('承武槽位无效')
        source=new.get('bag',{}).get(str(request['source_position']))
        if source is None:raise ValueError('承武须选择已拥有的原心法')
        qualities=[catalog.integer(r,'m_nAllowedSrcQuality')for r in catalog.rows('XinFa2ChengwuPoolTable')
                   if catalog.integer(r,'m_nChengwuQualityGroup')==row['cw_quality_group']]
        quality=int(re.search(r'(\d+)$',catalog.definition(source['id'])['m_nQuality']).group(1))
        if not qualities or quality>max(qualities):raise ValueError('承武技能源超出原品级范围')
        mappings=[r for r in catalog.rows('XinFa2ChengwuSkillMapTable')
                  if catalog.integer(r,'m_nSrcXinfaID')==source['id']
                  and catalog.integer(r,'m_nEfficiencyLevel')==row['cw_efficiency'][slot]]
        if not mappings:raise ValueError('该原心法没有可承武技能')
        mapping,=mappings
        if catalog.integer(mapping,'m_nSkillID')not in metadata():raise ValueError('原承武技能身份缺失')
        # 原302C730/302CE00：原XinFaSkillTable中仍有下一技能级时，候选bActive为假。
        known=metadata();requirements={}
        for original in catalog.rows('XinFaSkillTable'):
            if catalog.integer(original,'m_nXinFaID')==source['id']:
                skill=known[catalog.integer(original,'m_nSkillID')]
                requirements[skill.group_id]=max(requirements.get(skill.group_id,0),skill.level)
        learned=[known[sid]for sid in source.get('skills',[])]
        if any(max((s.level for s in learned if s.group_id==group),default=0)<rank
               for group,rank in requirements.items()):
            raise ValueError('承武技能源须先学满原心法技能')
        row['cw_ids'][slot]=source['id']
        reply=chengwu_response(position,slot,source['id'])
    else:
        chosen=request['attr_ids']
        if not chosen or len(chosen)!=len(row['nx_attrs']):raise ValueError('凝心须为每个原槽位选择一个属性组')
        selected=[]
        for slot,(quality,attr_id)in enumerate(zip(row['nx_qualities'],chosen)):
            options=[r for r in catalog.rows('XinFa2NingxinAttrPoolTable')
                     if catalog.integer(r,'m_nNingxinQualityGroup')==row['nx_quality_group']
                     and catalog.integer(r,'m_nNingxinQuality')==quality
                     and catalog.integer(r,'m_nID')==attr_id]
            if not options:raise ValueError('凝心属性组不属于原品质候选')
            option,=options;add_id=catalog.integer(option,'m_nAddAttrID')
            if add_id not in row['nx_candidates'][slot]:raise ValueError('凝心属性组不在本次衍心候选中')
            selected.append(add_id)
        row['nx_attrs']=selected;reply=ningxin_response(position,row)
    return dict(progress=new,response=reply,notifications=[info(new)],effects=catalog.effect_ids(new))
