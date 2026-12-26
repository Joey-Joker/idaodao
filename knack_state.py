"""Canonical role-owned KNACK pages, separate from meridians and final deco IDs."""
import copy,os
from functools import lru_cache
from native_knack_catalog import KnackCatalog,KnackError,integer

@lru_cache(maxsize=1)
def catalog():return KnackCatalog()

def name(value):
    if type(value) is not str or not value.strip() or len(value.encode('utf8'))>=32 or any(ord(c)<32 for c in value):
        raise KnackError('诀要配置名称须为1至31字节且不能包含控制字符')
    return value

def normalize(progress,career):
    """Validate saved identities without erasing selections after level changes."""
    if type(progress) is not dict:raise KnackError('Invalid Knack progress')
    if not progress:return {'active':0,'pages':[]}
    if set(progress)!={'active','pages'}:raise KnackError('Invalid Knack state fields')
    pages=progress['pages'];active=progress['active']
    if type(pages) is not list or len(pages)>10:raise KnackError('诀要配置最多10页')
    integer(active,0,max(0,len(pages)-1),'active Knack page')
    out=[];names=set();defaults={p['name']:p['knack_ids'] for p in catalog().default_plans(career)}
    for p in pages:
        if type(p) is not dict or set(p)!={'name','is_default','knack_ids'}:raise KnackError('Invalid Knack page fields')
        n=name(p['name']);flag=integer(p['is_default'],0,1,'default Knack page')
        if n in names:raise KnackError('诀要配置名称重复')
        names.add(n);catalog().validate_page_ids(career,255,p['knack_ids'])
        if flag and defaults.get(n)!=p['knack_ids']:raise KnackError('推荐页与原始职业配置不符')
        out.append({'name':n,'is_default':flag,'knack_ids':list(p['knack_ids'])})
    return {'active':active,'pages':out}

def runtime_pages(progress,career,level):
    """Level-locked saved recommendations remain saved but inactive on the wire."""
    state=normalize(progress,career)
    levels={p['iKnackPointPos']:p['iUnlockPosActorLevel'] for p in catalog().slots(career)}
    for page in state['pages']:
        page['knack_ids']=[i if level>=levels[s] else 0 for s,i in enumerate(page['knack_ids'])]
    return state

def active_deco_ids(progress,career,level):
    state=runtime_pages(progress,career,level)
    if not state['pages']:return []
    ids=state['pages'][state['active']]['knack_ids']
    return catalog().page_deco_ids(career,level,catalog().validate_page_ids(career,level,ids))

def new_page(career,n,is_default):
    name(n);integer(is_default,0,1,'default Knack page')
    if is_default:
        choices=[p for p in catalog().default_plans(career) if p['name']==n]
        if len(choices)!=1:raise KnackError('未知的系统推荐诀要配置')
        ids=choices[0]['knack_ids']
    else:ids=[0]*6
    return {'name':n,'is_default':is_default,'knack_ids':list(ids)}

def change(role,progress,request):
    """Pure configuration change; no items, wallets or unspecified costs touched.

    Local configuration management has zero material costs. Original client
    level gates and read-only recommendations are enforced; no paid entitlement
    or server combat callback is synthesized by these page operations.
    """
    career=role['career'];level=role['level'];state=normalize(progress,career)
    action=request['action'];pages=state['pages']
    if action=='info':
        if request['query']!=0:raise KnackError('未知的诀要配置查询')
        return state
    if action in ('create','batch_create'):
        if action=='create':
            if request['is_default']!=0:raise KnackError('自定义诀要页不能标记为系统推荐')
            n=request['name']
            if not n:
                n=next((f'诀要配置{i}' for i in range(1,11) if all(x['name']!=f'诀要配置{i}' for x in pages)),None)
                if n is None:raise KnackError('没有空闲的诀要配置名称')
            incoming=[{'name':n,'is_default':0}]
        else:incoming=request['pages']
        if not incoming:raise KnackError('没有需要创建的诀要配置')
        additions=[]
        for p in incoming:
            new=new_page(career,p['name'],p['is_default'])
            old=next((x for x in [*pages,*additions] if x['name']==new['name']),None)
            if old:
                if action=='batch_create' and old['is_default']==new['is_default']:continue
                raise KnackError('诀要配置名称重复')
            additions.append(new)
        if len(pages)+len(additions)>10:raise KnackError('诀要配置最多10页')
        pages.extend(additions)
    elif action in ('switch','rename','delete'):
        index=integer(request['page'],0,len(pages)-1,'Knack page')
        if action=='switch':state['active']=index
        elif action=='rename':
            if pages[index]['is_default']:raise KnackError('系统推荐配置不可改名')
            n=name(request['name'])
            if any(i!=index and p['name']==n for i,p in enumerate(pages)):raise KnackError('诀要配置名称重复')
            pages[index]['name']=n
        else:
            if pages[index]['is_default']:raise KnackError('系统推荐配置不能删除')
            if len(pages)<=1:raise KnackError('至少保留一页诀要配置')
            del pages[index]
            if state['active']>index:state['active']-=1
            elif state['active']==index:state['active']=min(index,len(pages)-1)
    elif action=='select':
        if not pages:raise KnackError('请先创建诀要配置页')
        slot=integer(request['slot'],0,5,'Knack slot');knack=request['knack_id']
        catalog().selection_deco_ids(career,level,slot,knack)
        page=pages[state['active']]
        if page['is_default']:
            if os.environ.get('TD_FAST_MOVEMENT')!='1':
                raise KnackError('系统推荐配置不可调整诀要，请切换自定义页')
            custom_idx=next((i for i,p in enumerate(pages) if not p['is_default']),None)
            if custom_idx is None:
                if len(pages)>=10:raise KnackError('诀要配置最多10页，请先删除一页自定义配置')
                n=next((f'诀要配置{i}' for i in range(1,11) if all(x['name']!=f'诀要配置{i}' for x in pages)),None)
                if n is None:raise KnackError('没有空闲的诀要配置名称')
                pages.append({'name':n,'is_default':0,'knack_ids':list(page['knack_ids'])})
                custom_idx=len(pages)-1
            elif not any(pages[custom_idx]['knack_ids']):
                pages[custom_idx]['knack_ids']=list(page['knack_ids'])
            state['active']=custom_idx
            page=pages[custom_idx]
        page['knack_ids'][slot]=knack
    else:raise KnackError('未知的诀要操作')
    return normalize(state,career)
