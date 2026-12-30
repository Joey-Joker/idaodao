"""Read-only original NPC-assassination ingredients; no award/combat policy.

Publication IDs are resource IDs, not actor levels. Final NPC coefficient merge,
offline roster/quota/expiry and reward delivery are intentionally separate.
"""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import hashlib,json,struct,re,xml.etree.ElementTree as E

HERE=Path(__file__).resolve().parent/'static/identity'

class AssassinationResourceError(ValueError):pass

class AssassinationCatalog:
    def __init__(self,path=None,template_path=None):
        self.path=Path(path or HERE/'assassination_sources.json')
        self.data=json.loads(self.path.read_text(encoding='utf-8'))
        if self.data.get('schema')!='original-npc-assassination-source-catalog-v1':raise AssassinationResourceError('assassination source schema')
        self.tasks={r['task_id']:r for r in self.data['tasks']}
        if len(self.tasks)!=342 or self.data['targets']!=1027:raise AssassinationResourceError('original assassination task/point count')
        self.npcs=self.data['npcs']
        for key,row in self.npcs.items():
            raw=bytes.fromhex(row['raw'])
            if len(raw)!=row['bytes']or hashlib.sha256(raw).hexdigest()!=row['sha256']:
                raise AssassinationResourceError('original assassination NPC source SHA')
            attrs=dict(E.fromstring(raw if raw.endswith(b'/>')else raw[:-1]+b'/>').attrib)
            if attrs!=row['attributes']or key!=str(row['id'])or int(attrs['dwNpcID'])!=row['id']:
                raise AssassinationResourceError('original assassination NPC decoded source mismatch')
        self.template_path=Path(template_path or HERE/'assassination_templates.json')
        doc=json.loads(self.template_path.read_text(encoding='utf-8'));self.template_data=doc
        if doc.get('schema')!='original-assassin-npc-template-levels-v1':raise AssassinationResourceError('assassin original template schema')
        blob=(self.template_path.parent/doc['source']['file']).read_bytes();source=doc['source']
        if len(blob)!=source['bytes']or hashlib.sha256(blob).hexdigest()!=source['sha256']:raise AssassinationResourceError('assassin original template source SHA')
        fs=doc['fields']
        if len(fs)!=77 or any(f['offset']!=i*4 or f['type']not in('int32','float32')for i,f in enumerate(fs)):
            raise AssassinationResourceError('assassin original field layout')
        if len(doc['rows'])!=1005 or source['retail_byte_identical_rows']!=1005:raise AssassinationResourceError('assassin final Retail coverage')
        for key,row in doc['rows'].items():
            offset=row['source_offset']-source['source_stream_offset'];raw=blob[offset:offset+310]
            if len(raw)!=310 or struct.unpack_from('<H',raw)[0]!=77 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:
                raise AssassinationResourceError('assassin original row source')
            attrs={f['name']:struct.unpack_from('<f'if f['type']=='float32'else'<i',raw,2+f['offset'])[0]for f in fs}
            if attrs!=row['attributes']or key!=f'{attrs["iTmplID"]}:{attrs["iLevel"]}'or attrs['nMAX_HP']<=0:
                raise AssassinationResourceError('assassin decoded row mismatch')
        for task in self.tasks.values():
            if task['task_id']!=int(task['original']['ID'])or not task['targets']:raise AssassinationResourceError('original task identity')
            for target in task['targets']:
                p=target['point'];npc=self.npcs.get(str(target['template_id']))
                if (not npc or target['map_id']!=int(task['original']['Map_id'])or int(p['InstanceID'])!=target['instance_id']
                    or int(p['TypeId'])!=target['template_id']):raise AssassinationResourceError('original target/point/NPC identity')
        self.template_rows=doc['rows']
    def task(self,task_id):
        if type(task_id)is not int or task_id not in self.tasks:raise AssassinationResourceError('unknown original NPC assassination task')
        return deepcopy(self.tasks[task_id])
    def level_row(self,task_id,actor_level):
        if type(actor_level)is not int:raise AssassinationResourceError('original actor level integer')
        matches=[r for r in self.task(task_id)['levels']if int(r['Min_level'])<=actor_level<=int(r['Max_level'])]
        if len(matches)!=1:raise AssassinationResourceError('original task level segment missing/ambiguous')
        return deepcopy(matches[0])
    def eligible(self,actor_level,*,map_id=None):
        if map_id is not None and type(map_id)is not int:raise AssassinationResourceError('original task map integer')
        rows=[]
        for task_id,row in sorted(self.tasks.items()):
            if map_id is not None and int(row['original']['Map_id'])!=map_id:continue
            try:level=self.level_row(task_id,actor_level)
            except AssassinationResourceError:continue
            rows.append(dict(task=self.task(task_id),level_segment=level))
        return rows
    def original_npc(self,template_id):
        if type(template_id)is not int or str(template_id)not in self.npcs:raise AssassinationResourceError('not an original assassination NPC')
        return deepcopy(self.npcs[str(template_id)])
    def base(self,template_id,level):
        if type(template_id)is not int or type(level)is not int:raise AssassinationResourceError('original NPC level key')
        try:return deepcopy(self.template_rows[f'{template_id}:{level}'])
        except KeyError:raise AssassinationResourceError('original assassin template level missing')from None
    def ingredients(self,task_id,target_index,actor_level):
        task=self.task(task_id);self.level_row(task_id,actor_level)
        if type(target_index)is not int or not 0<=target_index<len(task['targets']):raise AssassinationResourceError('original target index')
        target=task['targets'][target_index];npc=self.original_npc(target['template_id']);a=npc['attributes']
        return dict(task=task,target=target,npc=npc,template_id=int(a.get('nTmplID',0)),
            source_npc_level=int(a.get('nLevel',0)),composition_resolved=False,
            level_selection_resolved=False,original_template_levels=sorted(r['level']for r in self.template_rows.values()if r['template_id']==int(a.get('nTmplID',0))))

@lru_cache(maxsize=1)
def catalog():return AssassinationCatalog()

def publications():
    """Literal publication groups; no fake actor-level lookup or daily timing."""
    path=HERE/'resource_tables/Anonymous.PveAssassinationPublishTable_1140307040.xml'
    raw=path.read_bytes();root=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw));rows=[]
    for node in root.iter('Publish'):
        if'ID'not in node.attrib:continue
        packs=[]
        for pack in node.iter('TaskPacks'):
            if'Chance'not in pack.attrib:continue
            packs.append(dict(original=dict(pack.attrib),task_ids=[int(t.attrib['Id'])for t in pack.iter('TaskInfos')if'Id'in t.attrib]))
        rows.append(dict(original=dict(node.attrib),packs=packs))
    return dict(rows=rows,source_sha256=hashlib.sha256(raw).hexdigest(),
        original_publication_trigger_mapping_resolved=False,resource_id_is_actor_level=False)
