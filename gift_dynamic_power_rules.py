"""原功力门槛与分支公式；统计输入采用获批离线历史峰值与每周基准。"""
import re

HEADER='''local gl
gl = 17861
if LuaGetServerTopAvgRecord(0, 1, 1) < 20000 then
    gl = 17861
elseif LuaGetServerTopAvgRecord(0, 1, 1) < 36000 then
    gl = LuaGetServerTopAvgRecord(0, 1, 1) * 0.893
else
    gl = LuaGetServerTopAvgRecord(0, 1, 1) - 25000
    gl = gl * 0.65
    gl = gl + 25000
end
gl = gl - 1'''
NORMAL_HEADER=' '.join(HEADER.split())
GLLINE_HEADER='''local glline
if LuaGetServerTopAvgRecord(0, 1, 1) < 20000 then
    glline = 18000
elseif LuaGetServerTopAvgRecord(0, 1, 1) < 27181 then
    glline = LuaGetServerTopAvgRecord(0, 1, 1) * 0.9
elseif LuaGetServerTopAvgRecord(0, 1, 1) < 43000 then
    glline = (LuaGetServerTopAvgRecord(0, 1, 1) - 23000) * 0.35 + 23000
elseif LuaGetServerTopAvgRecord(0, 1, 1) < 44100 then
    glline = 30000
elseif LuaGetServerTopAvgRecord(0, 1, 1) < 97295 then
    glline = (LuaGetServerTopAvgRecord(0, 1, 1) + 12300) * 0.75 - 12300
else
    glline = (LuaGetServerTopAvgRecord(0, 1, 1) - 39000) * 0.53 + 39000
end'''
NORMAL_GLLINE_HEADER=' '.join(GLLINE_HEADER.split())
HEADER_VARIABLES={NORMAL_HEADER:'gl',NORMAL_GLLINE_HEADER:'glline'}
NOTICE='历史最高功力没有达到动态动力，无法使用'


def threshold(average,header=HEADER):
    if type(average)is not int or not 0<=average<2**31:
        raise ValueError('Valid approved local weekly power average required')
    normalized=' '.join(header.split())
    if normalized==NORMAL_GLLINE_HEADER:
        if average<20000:return 18000
        if average<27181:return average*0.9
        if average<43000:return (average-23000)*0.35+23000
        if average<44100:return 30000
        if average<97295:return (average+12300)*0.75-12300
        return (average-39000)*0.53+39000
    if normalized!=NORMAL_HEADER:
        raise ValueError('Original dynamic power formula changed')
    if average<20000:line=17861
    elif average<36000:line=average*0.893
    else:
        line=average-25000
        line=line*0.65
        line=line+25000
    return line-1


def split_source(row):
    condition=row['condition'];script=row['other_effect']
    if not condition:
        one_way=re.fullmatch(r'(.*?)(AddGoods\(\s*\d+\s*,\s*\d+\s*(?:,\s*(?:true|false)\s*)?\)\s*;?)\s*if LuaActorGetHighestGongli\(\) >= (gl|glline) then\s*(LuaActorUseRandomBox\(\s*\d+\s*\)\s*;?)\s*end\s*',script,re.S)
        if one_way is not None and HEADER_VARIABLES.get(' '.join(one_way[1].split()))==one_way[3]:
            fixed_reward=one_way[2].strip().rstrip(';')
            return dict(kind='branch_script',header=one_way[1],scripts=[fixed_reward+';'+one_way[4],fixed_reward])
        fixed=re.fullmatch(r'if LuaActorGetHighestZhanli\(\)\s*>\s*(\d+)\s+then\s*(LuaActorUseRandomBox\(\d+\))\s*else\s*if LuaActorGetHighestGongli\(\)\s*>\s*(\d+)\s+then\s*(LuaActorUseRandomBox\(\d+\))\s*else\s*(LuaActorUseRandomBox\(\d+\))\s*end\s*end\s*',script)
        if fixed is not None:
            if fixed[1]!=fixed[3] or fixed[2]!=fixed[4]:
                raise ValueError('Original highest power OR branches changed')
            return dict(kind='branch_script',fixed_threshold=int(fixed[1]),scripts=[fixed[2],fixed[5]])
    text=condition or script
    match=re.fullmatch(r'(.*)if LuaActorGetHighestGongli\(\) >= (gl|glline) then\s*(.*?)\s*else\s*(.*?)\s*end\s*',text,re.S)
    if match is None or HEADER_VARIABLES.get(' '.join(match[1].split()))!=match[2]:
        raise ValueError('Original dynamic power formula changed')
    if condition:
        if match[3]!='return true'or' '.join(match[4].split())!=f'LuaSendNotice("{NOTICE}") return false':
            raise ValueError('Original dynamic power condition changed')
        return dict(kind='condition',header=match[1],notice=NOTICE,scripts=[script])
    scripts=[match[3],match[4]]
    if any(re.fullmatch(r'LuaActorUseRandomBox\(\s*\d+\s*(?:,\s*(?:true|false)\s*)?\)\s*;?',part)is None for part in scripts):
        raise ValueError('Original dynamic power reward branches changed')
    return dict(kind='branch_script',header=match[1],scripts=scripts)


def passes_gate(gate,power):
    if 'average_steps' in gate:
        # 礼盒二有多个相同的上界，按原脚本的先后顺序取首次匹配。
        minimum = next((floor for bound, floor in gate['average_steps']
                        if power['average'] < bound), gate['default_floor'])
        return power['highest_gongli'] >= minimum
    if 'highest_gongli_minimum'in gate:
        return power['highest_gongli']>=gate['highest_gongli_minimum']
    if 'fixed_threshold'in gate:
        return power['highest_zhanli']>gate['fixed_threshold'] or power['highest_gongli']>gate['fixed_threshold']
    if power['highest_gongli']>=threshold(power['average'],gate['header']):
        return True
    return gate.get('use_charm',False) and power['charm']>=max(0,(power['average_charm']-3000)*0.37+3000)


def compile_source(row,items,audit,pools,restored,use_limits,*,allow_random_counts=False,conditional_bindings=None,additional_money_types=(),local_controls=False):
    parsed=split_source(row)
    for script in parsed['scripts']:
        if re.search(r'LuaActorUseRandomBox\(\s*\d+\s*,',script):
            raise ValueError('unrecovered_dynamic_random_box_boolean: '+script)
    from gift_cached_random_rules import compile_cached
    from gift_simple_rules import compile_simple
    branches=[]
    for script in parsed['scripts']:
        part=dict(row,condition='',other_effect=script)
        if parsed['kind']=='branch_script' and 'LuaActorUseRandomBox(' in script:
            if local_controls:
                from gift_offline_controlled_rules import compile_source as compile_controlled
                rule=compile_controlled(part,items,audit,pools,restored,use_limits,conditional_bindings=conditional_bindings)
            else:
                rule=compile_cached(part,items,audit,decoded_pools=pools,restored_lifetimes=restored,restored_use_limits=use_limits,
                    allow_random_counts=allow_random_counts,conditional_bindings=conditional_bindings,additional_money_types=additional_money_types)
        else:
            rule=compile_simple(part,items,{int(k):v['binding']for k,v in audit['item_policies'].items()},money_limits=audit['money_limits'],
                additional_money_types=additional_money_types)
        rule['script']=row['other_effect'];rule['condition']=row['condition'];branches.append(rule)
    if 'fixed_threshold'in parsed:
        gate=dict(fixed_threshold=parsed['fixed_threshold'],comparison='>',kind=parsed['kind'])
    else:gate=dict(header=parsed['header'],comparison='>=',kind=parsed['kind'])
    result=dict(branches[0],power_gate=gate)
    if parsed['kind']=='condition':result['power_gate']['notice']=parsed['notice']
    else:result['power_variants']=branches
    return result
