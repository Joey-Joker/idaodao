"""天地世相原文与当前本地规则，经现有共享 Lua 源处理器显示。"""
from pathlib import Path
import hashlib,json

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/skills/description_source_Common_138085541.bin'
SOURCE_SHA='e0806357ef938ab03b2648dff14d6489698e50f97c6d81c1cf9c415a8c3873ea'
DESCRIPTIONS=HERE/'static/tiankonghe/skill_descriptions.json'
READ=b'pSkillElement.m_kTipsFunction:c_str()'


def texts():
    from fashion_weather_skills import SPECS,description_rules
    from static.mall.fashion_resources import parse_skill_logical_source as original
    data=json.loads(DESCRIPTIONS.read_bytes())
    if data['schema']!='original-tiankonghe-skill-descriptions-v1':
        raise ValueError('天地世相原技能说明格式不匹配')
    rows={r['id']:r for r in data['rows']}
    if len(rows)!=len(data['rows'])or set(rows)!=set(SPECS):
        raise ValueError('天地世相原六技能说明不完整')
    for ref in data['sources']:
        raw=(HERE/ref['path']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=ref['sha256']:
            raise ValueError('天地世相原技能说明来源已改变：'+ref['path'])
    raw=original.SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=original.SOURCE_SHA:
        raise ValueError('原 SkillLogical Fashion 载体已改变')
    parsed=original.parse(raw)
    captured={r['fields']['m_nSkillID']:r for r in parsed['rows']}
    fields={'name':'m_kSkillName','tips':'m_kTipsFunction','decorative':'m_kTipsDecorative'}
    output={}
    for sid,row in rows.items():
        source=captured[sid]
        if (row['source_record']!=dict(offset=source['offset'],length=source['length'],sha256=source['sha256'])
            or any(row[k]!=source['fields'][field]or row['source_fields'][k]!=dict(field=field,
                offset=source['spans'][field][0],length=source['spans'][field][1]-source['spans'][field][0])
                for k,field in fields.items())):
            raise ValueError('天地世相说明与客户端原文不一致：'+str(sid))
        if not row['name']or not row['tips']or row['tips'].count('###')>1:
            raise ValueError('天地世相原技能名称或正文不完整：'+str(sid))
        extra='\n'+row['decorative']+'\n\n本地使用说明：'+description_rules(sid)
        output[sid]=dict(name=row['name'],original_tips=row['tips'],
            tips='###'.join(part+extra for part in row['tips'].split('###')))
    return output


def configuration():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA or len(raw)!=27370 or raw.count(READ)!=3:
        raise ValueError('原 SkillTips 完整 Lua 源已改变')
    # 原函数继续负责标题、调息、数值格式化及 Alt 简详切换；只替换六个技能的正文输入。
    entries=',\n'.join('[%s]={original_tips=%s,tips=%s}'%(json.dumps(row['name'],ensure_ascii=False),
        json.dumps(row['original_tips'],ensure_ascii=False),
        json.dumps(row['tips'],ensure_ascii=False))for sid,row in sorted(texts().items()))
    suffix='''
do
 local weather_text={
'''+entries+'''
 }
 function WeatherSkillTipsText(skill)
  local row=weather_text[skill.m_kSkillName:c_str()]
  local original_tips=skill.m_kTipsFunction:c_str()
  if row and original_tips==row.original_tips then return row.tips end
  return original_tips
 end
 function WeatherSkillDecorativeText(skill)
  local row=weather_text[skill.m_kSkillName:c_str()]
  if row and skill.m_kTipsFunction:c_str()==row.original_tips then return "" end
  return skill.m_kTipsDecorative:c_str()
 end
end
'''
    # 六技能的完整装饰原文已放入简详正文，原详细栏不再重复同一段。
    new=raw.replace(READ,b'WeatherSkillTipsText(pSkillElement)').replace(
        b'pSkillElement.m_kTipsDecorative:c_str()',b'WeatherSkillDecorativeText(pSkillElement)')+suffix.encode('utf8')
    return dict(id='original-tiankonghe-skill-text-v1',policy='original-six-weather-skill-text-and-local-rules',
        calls=[dict(return_va=0x21082b6,call_va=0x21082b1,expected='e8ea966801'),
               dict(return_va=0x2246b86,call_va=0x2246b81,expected='e81aae5401')],
        original=list(raw),replacement=list(new),source_sha256=SOURCE_SHA,
        replacement_sha256=hashlib.sha256(new).hexdigest())


def processor_source():
    spec=json.dumps(configuration(),separators=(',',':'))
    return ';{const r=globalThis.__offlineLuaSourceProcessors.register('+spec+');if(!r.ok)throw Error("天地世相说明源注册失败:"+JSON.stringify(r));}\n'
