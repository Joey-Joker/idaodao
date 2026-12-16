"""洞见心法残篇的原生物品载荷；模板资格与随机属性由制造者负责。

原 normal selector13 → stXinfa_canpian，392A110 编码 / 392A210 解码。
这里保留原 I32 字段和两组有界数组，不生成经验、主属性或随机词条。
"""
import hashlib,json,struct
from functools import lru_cache
from pathlib import Path

SUBTYPE=13
FIELDS=frozenset(('exp','prime_attr_id','sub_attr_ids','teji_attr_ids'))
ROOT=Path(__file__).resolve().parent
RESOURCE_PATH=ROOT/'static/equipment_growth/xinfa_fragment_tables.json'
RESOURCE_SHA256='dae8926a5d77e362b96ca313413ae4592cfb03cafff8e5df62977db36f1600bd'
TEMPLATE_PATH=ROOT/'static/equipment_growth/1575b50dc9d74bc58c643d8c85062be8_craft_fragment_resources.json'
TEMPLATE_SHA256='6007ab6ef9bca1e5d2d8fddd5ab083aeb466a108b4af3bf43a09a2a660b3189a'
INITIAL_POLICY='offline-original-level1-zero-exp-fragment-v1'


@lru_cache(maxsize=1)
def resources():
    raw=RESOURCE_PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=RESOURCE_SHA256:
        raise ValueError('洞见残篇原资源索引校验失败')
    data=json.loads(raw)
    if data['schema']!='original-xinfa-fragment-source-tables-v1':
        raise ValueError('洞见残篇原资源结构无效')
    for table in data['tables'].values():
        source=table['source'];path=(ROOT/source['path']).resolve()
        if not path.is_relative_to(ROOT/'static/equipment_growth') or hashlib.sha256(path.read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('洞见残篇原表字节校验失败')
    return data


@lru_cache(maxsize=1)
def _catalog():
    tables=resources()['tables']
    prime={int(r['nAttrID']):r for r in tables['XinfaCanpianPrimeAttrTable']['rows']}
    subs={int(r['nAttrID']):r for r in tables['XinfaCanpianSubAttrTable']['rows']}
    teji={int(r['nAttrID']):r for r in tables['XinfaCanpianTejiAttrTable']['rows']}
    common,=tables['XinfaCanpianCommonTable']['rows']
    first={}
    for row in prime.values():
        if int(row['nLevel'])==1:
            tid=int(row['nItemID'])
            if tid in first:raise ValueError('洞见残篇原一级主属性重复')
            first[tid]=int(row['nAttrID'])
    raw=TEMPLATE_PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=TEMPLATE_SHA256:
        raise ValueError('洞见残篇原模板采集校验失败')
    capture=json.loads(raw)
    if capture['capture_complete']is not True or capture['conditions']['capture_complete']is not True:
        raise ValueError('洞见残篇原模板采集不完整')
    templates=capture['conditions']['rows']
    if set(map(int,templates))!=set(first):raise ValueError('洞见残篇原模板范围不匹配')
    limits={(r['eItemQuality'],int(r['nLevel'])):int(r['nExpLimit'])
            for r in tables['XinfaCanpianExpLevelTable']['rows']}
    max_exp={}
    for tid,attr in first.items():
        template=templates[str(tid)]
        if (template['template_id']!=tid or template['ext_param_type']!=27 or
            template['stack_limit']!=1 or template['CanpianPrimeAttrID']!=attr):
            raise ValueError('洞见残篇原模板与一级主属性不匹配')
        quality='ITEM_QUALITY_'+str(struct.unpack_from('<I',bytes.fromhex(template['raw_hex']),0x10)[0]+1)
        levels=[int(r['nLevel'])for r in prime.values()if int(r['nItemID'])==tid]
        maximum=max(levels)
        for level in levels:
            max_exp[(tid,level)]=limits[(quality,level)]-1 if level<maximum else 0
    return dict(prime=prime,subs=subs,teji=teji,common=common,first=first,max_exp=max_exp)


def source_files():
    """供统一冻结器绑定索引及每份原 XML，不触及游戏或角色档。"""
    result={RESOURCE_PATH.relative_to(ROOT).as_posix():RESOURCE_SHA256}
    result[TEMPLATE_PATH.relative_to(ROOT).as_posix()]=TEMPLATE_SHA256
    result.update((t['source']['path'],t['source']['sha256'])for t in resources()['tables'].values())
    return result


def initial(template_id):
    """离线新造规则：原一级主属性、经验0；未解锁副属性和特技。

    初始等级/经验是明确的本地规则，不声称恢复缺失的服务端工厂。
    原 Common 表规定副属性始于5级、特技始于15级。
    """
    first=_catalog()['first']
    if type(template_id)is not int or template_id not in first:
        raise ValueError('洞见残篇模板未恢复')
    return dict(exp=0,prime_attr_id=first[template_id],sub_attr_ids=[],teji_attr_ids=[])


def validate_item(template_id,value):
    """校验已保存实例的模板、等级经验和属性位置。"""
    row=validate(value);c=_catalog()
    if type(template_id)is not int or template_id not in c['first']:
        raise ValueError('洞见残篇模板未恢复')
    prime=c['prime'].get(row['prime_attr_id'])
    if prime is None or int(prime['nItemID'])!=template_id or row['exp']<0:
        raise ValueError('洞见残篇主属性或经验与模板不匹配')
    level=int(prime['nLevel']);common=c['common']
    if row['exp']>c['max_exp'][(template_id,level)]:
        raise ValueError('洞见残篇本级经验超过原等级上限')
    for position,attr in enumerate(row['sub_attr_ids']):
        definition=c['subs'].get(attr)
        if (definition is None or int(definition['nAttrPos'])!=position or
            template_id not in [int(v['v'])for v in definition['arrays']['nItemIDArray']] or
            level<int(common['nSubAttr'+str(position+1)+'UnlockLevel'])):
            raise ValueError('洞见残篇副属性与模板、位置或等级不匹配')
    for position,attr in enumerate(row['teji_attr_ids']):
        definition=c['teji'].get(attr)
        if (definition is None or int(definition['nAttrPos'])!=position or
            template_id not in [int(v['v'])for v in definition['arrays']['nItemIDArray']] or
            level<int(common['nTejiAttrUnlockLevel'])):
            raise ValueError('洞见残篇特技与模板、位置或等级不匹配')
    return row


def validate(value):
    if type(value)is not dict or set(value)!=FIELDS:
        raise ValueError('心法残篇载荷字段无效')
    result={}
    for key in ('exp','prime_attr_id'):
        item=value[key]
        if type(item)is not int or not -2**31<=item<2**31:
            raise ValueError('心法残篇原生整数字段越界')
        result[key]=item
    for key,limit in (('sub_attr_ids',4),('teji_attr_ids',2)):
        items=value[key]
        if type(items)is not list or len(items)>limit or any(type(v)is not int or not -2**31<=v<2**31 for v in items):
            raise ValueError('心法残篇原生属性数组越界')
        result[key]=list(items)
    return result


def encode(value):
    row=validate(value)
    subs=row['sub_attr_ids'];teji=row['teji_attr_ids']
    return (struct.pack('>iiB',row['exp'],row['prime_attr_id'],len(subs))+
            struct.pack('>'+str(len(subs))+'i',*subs)+bytes((len(teji),))+
            struct.pack('>'+str(len(teji))+'i',*teji))


def decode(raw):
    if type(raw)is not bytes or len(raw)<10:
        raise ValueError('心法残篇载荷长度无效')
    exp,prime,n=struct.unpack_from('>iiB',raw)
    if n>4 or len(raw)<10+4*n:
        raise ValueError('心法残篇副属性长度无效')
    subs=list(struct.unpack_from('>'+str(n)+'i',raw,9))
    offset=9+4*n;m=raw[offset]
    if m>2 or len(raw)!=offset+1+4*m:
        raise ValueError('心法残篇特技属性长度无效')
    return dict(exp=exp,prime_attr_id=prime,sub_attr_ids=subs,
                teji_attr_ids=list(struct.unpack_from('>'+str(m)+'i',raw,offset+1)))
