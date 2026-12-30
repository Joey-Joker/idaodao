"""Recover original NPC entry/tree/condition resources and strict menu candidates.

Only all-zero condition nodes and zero quest references are eligible. Unknown
requirements remain explicit exclusions. No list is truncated to a wire limit.
"""
from pathlib import Path
import hashlib,json,mmap,re,xml.etree.ElementTree as ET
from extract_npc_functions import SOURCE,HERE

def extract(mm,name):
 tag=('<'+name+'>').encode();close=('</'+name+'>').encode();start=mm.find(tag)
 if start<0:raise ValueError('missing '+name)
 end=mm.find(close,start)+len(close)
 if end<len(close):raise ValueError('incomplete '+name)
 raw=mm[start:end]
 # The source's proprietary XML dump allows '<...>' inside quoted values.
 xml=re.sub(rb'="[^"]*"',lambda m:m[0].replace(b'<',b'&lt;'),raw)
 xml=re.sub(rb'&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)',b'&amp;',xml)
 root=ET.fromstring(xml.replace(b'[XlsProp]',b'XlsProp'));container=root.find('m_NPCFunctionVector');rows=[]
 for element in container:
  if 'iId' not in element.attrib:continue
  row={'id':int(element.attrib['iId']),'attributes':dict(element.attrib),'arrays':{}}
  for array in element:
   children=list(array)
   if children and all(set(child.attrib)=={'v'} for child in children):
    values=[child.attrib['v'] for child in children]
    row['arrays'][array.tag]=[int(value) if re.fullmatch(r'-?\d+',value) else value for value in values]
   else:
    row['arrays'][array.tag]=[{'attributes':dict(child.attrib),'arrays':{part.tag:[dict(value.attrib) for value in part] for part in child}} for child in children]
  rows.append(row)
 if len(rows)!=int(container.attrib['ArrayCount']):raise ValueError(name+' row count')
 if len({row['id'] for row in rows})!=len(rows):raise ValueError(name+' duplicate IDs')
 result={'source':str(SOURCE),'class':name,'source_offset':start,'source_bytes':len(raw),'source_sha256':hashlib.sha256(raw).hexdigest(),'count':len(rows),'rows':rows}
 (HERE/(name+'.xml')).write_bytes(raw)
 (HERE/(name+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 return result

def number(attrs,key):
 value=attrs.get(key)
 if value is None or not re.fullmatch(r'-?\d+',value):raise ValueError('invalid resource field '+key)
 return int(value)

def build(templates,entries,configs,trees,conditions,functions):
 def byid(table):return {row['id']:row for row in table['rows']}
 entry_map,config_map,tree_map,condition_map,function_map=map(byid,(entries,configs,trees,conditions,functions))
 result={}
 for template in sorted(set(templates)):
  entry=entry_map.get(template);config=config_map.get(template)
  roots=[] if entry is None else [v for v in entry['arrays'].get('func',[]) if v]
  row={'template_id':template,'entry':entry,'config':config,'root_ids':roots,'nodes':{},'conditions':{},'unconditional_roots':[],
       'unconditional_leaves':[],'excluded':[],'protocol_limit':3}
  if entry is None:row['excluded'].append({'id':template,'reasons':['missing_entry']})
  def visit(node_id,path,ancestor_reasons):
   if node_id in path:
    row['excluded'].append({'id':node_id,'path':path,'reasons':['cycle']});return
   node=tree_map.get(node_id)
   if node is None:
    row['excluded'].append({'id':node_id,'path':path,'reasons':['missing_tree_node']});return
   attrs,arrays=node['attributes'],node['arrays'];reasons=list(ancestor_reasons)
   # Every ancestor's requirements are retained; a leaf never bypasses them.
   cond_ids=arrays.get('cond_idx_lst')
   if cond_ids is None:reasons.append('missing_condition_array')
   for condition_id in cond_ids or []:
    if not condition_id:continue
    condition=condition_map.get(condition_id);row['conditions'][str(condition_id)]=condition
    if condition is None:reasons.append('missing_condition:'+str(condition_id))
    elif number(condition['attributes'],'iType')!=0:reasons.append('unknown_condition_type:'+str(number(condition['attributes'],'iType')))
   quests=arrays.get('questCond_lst')
   if quests is None:reasons.append('missing_quest_conditions')
   elif any(number(value['attributes'],'iId')!=0 or number(value['attributes'],'eIdType')!=0 for value in quests):reasons.append('unknown_quest_requirement')
   children=[v for v in arrays.get('child_idx',[]) if v]
   function=function_map.get(node_id)
   row['nodes'][str(node_id)]={'tree':node,'legacy_function':function,'path':path+[node_id],'reasons':sorted(set(reasons))}
   if not reasons and not path:row['unconditional_roots'].append(node_id)
   if not children:
    if number(attrs,'iFunc_type')==0:reasons.append('no_leaf_action')
    if reasons:row['excluded'].append({'id':node_id,'path':path+[node_id],'reasons':sorted(set(reasons))})
    else:row['unconditional_leaves'].append(node_id)
   for child in children:visit(child,path+[node_id],reasons)
  for root in roots:visit(root,[],[])
  row['over_protocol_function_limit']=len(row['unconditional_roots'])>3
  result[str(template)]=row
 return result

def main():
 names=['NpcFuncEntryTable','NpcFuncConfigTable','NpcFuncTreeCfgTable','NpcFuncCondTable','NpcFuncListTable','NpcFuncEventGroupTable']
 with SOURCE.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as mm:
  tables={name:extract(mm,name) for name in names}
 manifest=json.loads((HERE/'jiuhua_world_npcs.json').read_text('utf8'))
 result={'schema':'tianya-original-npc-service-functions','version':1,'map_id':10001,
         'sources':[{k:v for k,v in table.items() if k!='rows'} for table in tables.values()],
         'eligibility':'Only condition iType0 and zero quest references; every ancestor requirement is carried. Unknown requirements rejected. No function list truncated.',
         'npcs':build([r['template_id'] for r in manifest['npcs']],*[tables[name] for name in names[:5]])}
 (HERE/'npc_service_functions.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 print('TABLES',[(name,table['count']) for name,table in tables.items()])
 for row in result['npcs'].values():print(row['template_id'],'roots',row['unconditional_roots'],'leaves',row['unconditional_leaves'],'excluded',len(row['excluded']),'over_limit',row['over_protocol_function_limit'])

if __name__=='__main__':main()
