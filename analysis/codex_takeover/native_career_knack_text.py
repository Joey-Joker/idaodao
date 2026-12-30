"""Source-qualified original descriptions for human-approved malformed rows.

Returns render-only copies or an explicit Lua installer chunk. No native
table writes,client process access,INFO mutation or gameplay claim occurs.
"""
from pathlib import Path
from functools import lru_cache
import copy,json,hashlib
HERE=Path(__file__).resolve().parent
PATH=HERE/'static/skill_semantics/original_knack_text_contracts.json'
POLICY='human-authorized-original21-knack-render-v1'
def _sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
@lru_cache(maxsize=1)
def _json():
 raw=PATH.read_bytes();data=json.loads(raw)
 if data.get('schema')!='authorized-original-knack-text-and-gameplay-v1'or data.get('human_authorized')is not True or len(data['rows'])!=21:raise ValueError('Exact authorized original form contract required')
 from native_knack_semantics import resources
 from native_knack_catalog import KnackCatalog
 source=resources();knack=KnackCatalog()
 for r in data['rows']:
  did=str(r['group']);d=source['catalog']['definitions'][did];t=source['tails'][did];k=knack.row(r['knack_id'])
  if(d['id']!=r['group']or _sha(d)!=r['canonical_definition_sha256']or _sha(t)!=r['canonical_tail_sha256']
     or t['tips']!=r['text']or k['eCareer']!=r['career']or k['szKnackName']!=r['name']or k['szKnackTips']!=r['old_current_text']):raise ValueError('Original canonical form text/identity changed')
  ref=r['render_source']
  if hashlib.sha256((HERE/ref['path']).read_bytes()).hexdigest()!=ref['sha256']:raise ValueError('Original Knack render consumer source changed')
 return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def rows():return json.loads(_json())['rows']
def contract(knack_id,career):
 return next((r for r in rows()if r['knack_id']==knack_id and r['career']==career),None)
def render(data):
 """Exact original Name+oldTips match only;caller object remains canonical."""
 if type(data)is not dict:return data
 r=next((r for r in rows()if data.get('Name')==r['name']and data.get('Tips')==r['old_current_text']),None)
 if r is None:return copy.deepcopy(data)
 out=copy.deepcopy(data);out['Tips']=r['text'];return out
def selected_contracts(profile):
 if profile.get('_description_semantics_enabled')is not True:return []
 return [r for r in rows()if r['career']==profile['id']and r['group']in profile.get('_knack_deco_groups',())]
def lua_install():
 """Candidate installer;no arbitrary Lua evaluation path is assumed.

 Source shows SetKnackTips reads only data.Name/data.Tips. Other functions,
 unknown entries,original callbacks,selection and protocol state stay intact.
 Module unavailable returns false;this function does not schedule execution.
 """
 quote=lambda text:json.dumps(text,ensure_ascii=False)
 entries=',\n'.join('['+quote(r['name'])+']={old='+quote(r['old_current_text'])+',text='+quote(r['text'])+'}'for r in rows())
 return '''-- '''+POLICY+'''
local q=rawget(_G,"QSConfig")
local m=type(q)=="table" and q.AcupointTips or nil
if type(m)~="table" or type(m.SetKnackTips)~="function" then return false,"original-tooltip-unavailable" end
local previous=m.__career_original_knack_text_v1
if type(previous)=="table" and m.SetKnackTips==previous.wrapper then return true,"already-installed" end
local original=m.SetKnackTips
local replacements={
'''+entries+'''
}
local function wrapper(data,...)
  local kind=type(data)
  if kind=="table" or kind=="userdata" then
    local ok,name,tips=pcall(function() return data.Name,data.Tips end)
    local row=ok and type(name)=="string" and replacements[name] or nil
    if row and tips==row.old then
      local view={Name=name,Tips=row.text}
      if kind=="table" then for k,v in pairs(data) do if k~="Tips" then view[k]=v end end end
      return original(view,...)
    end
  end
  return original(data,...)
end
m.__career_original_knack_text_v1={original=original,wrapper=wrapper,policy="'''+POLICY+'''"}
m.SetKnackTips=wrapper
return true,"installed"
'''
