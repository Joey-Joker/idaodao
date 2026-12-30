"""Source-bound offline learning compensation; pure profile decoration.

No quest completion, store writes, currency/items, skill casting or hidden-child
grant. Original career/known level/book/identity/dependency gates are retained.
Only a missing-mainquest gate is replaced by an explicit local compensation;
level-only practice is automatic offline training, not recovered trainer costs.
"""
from pathlib import Path
from functools import lru_cache
from dataclasses import asdict
import copy,hashlib,json,re,struct
import xml.etree.ElementTree as ET
from skill_protocol import SkillEntry

HERE=Path(__file__).resolve().parent
POLICY='offline-missing-mainquest-skill-learning-v1'
STARTER_SHARED=frozenset((1101000,1105001,1107002,1107005,1107006,1107007,1107008,
                         2102001,2105001,2106001,2107001,2120001))
QG_CAREERS={'ZW':0,'TB':1,'SW':2,'GB':3,'TM':4,'WD':5,'SL':6,'TX':7,'SD':8,'YH':9,'CL':10,'XY':11,'CS':12}


@lru_cache(maxsize=32)
def _json(relative,stamp,size):
    return json.loads((HERE/relative).read_text(encoding='utf-8-sig'))


def read(relative):
    path=HERE/relative;stat=path.stat()
    return _json(relative,stat.st_mtime_ns,stat.st_size)


def source(relative):
    raw=(HERE/relative).read_bytes()
    return dict(path=relative,sha256=hashlib.sha256(raw).hexdigest())


def _name(row):
    if row.get('name'):return row['name']
    words=row.get('words',[])
    if len(words)<6:return None
    if words[5]&0x80000000:
        candidate=next((s for s in row.get('string_candidates',[])if s['offset']==8),None)
        raw=bytes(candidate['bytes'])if candidate else b''
    else:raw=struct.pack('<64I',*words)[8:24].split(b'\0')[0]if len(words)==64 else b''
    try:return raw.decode('utf8')or None
    except UnicodeDecodeError:return None


def resource_pool(snapshot=None):
    runtime=read('static/careers/career_runtime.json');rows={r['id']:r for r in runtime['rows']};names={r['id']:_name(r)for r in runtime['ui']if'id'in r}
    refs=[source('static/careers/career_runtime.json')]
    if snapshot is None:
        path=HERE/'static/learning/learning_resources.json'
        if path.exists():snapshot=read('static/learning/learning_resources.json');refs.append(source('static/learning/learning_resources.json'))
    if snapshot is not None:
        from static.learning.resource_reader import FIXED_IDS
        if (snapshot.get('schema')!='original-learning-resource-snapshot-v1'or snapshot.get('read_only')is not True or
            snapshot.get('truncated')is not False or snapshot.get('stable')is not True or snapshot.get('requested')!=list(FIXED_IDS)or
            type(snapshot.get('rows'))is not list or len(snapshot['rows'])>256):
            raise ValueError('Complete original learning resource snapshot required')
        captured=set()
        for row in snapshot['rows']:
            sid=row.get('id')
            if type(sid)is not int or not 0<sid<2**31 or row.get('words',[None])[0]!=sid or sid in captured:raise ValueError('Original learning row ID mismatch')
            captured.add(sid)
            raw=bytes.fromhex(row['raw_hex'])
            if (len(raw)!=0x238 or hashlib.sha256(raw).hexdigest()!=row.get('raw_sha256')or
                list(struct.unpack_from('<32I',raw))!=row['words']or
                row.get('group_at8')!=struct.unpack_from('<I',raw,8)[0]or row.get('byte_at28')!=raw[0x28]or
                row.get('behaviorID')!=struct.unpack_from('<I',raw,0x1A0)[0]or
                row.get('learning_fields')!=dict(client_skill=raw[0x3C],need_not_learn=raw[0x3D],show_after_learn=raw[0x46],category_id=struct.unpack_from('<I',raw,0x230)[0])):
                raise ValueError('Original learning raw definition mismatch')
            old=rows.get(sid)
            if old is not None and any(old.get(k)!=row.get(k)for k in('group_at8','byte_at28','behaviorID')):raise ValueError('Conflicting original learning definition')
            rows[sid]=row
        names.update({r['id']:_name(r)for r in snapshot.get('ui',[])if'id'in r})
    return rows,names,refs


def catalog(snapshot=None):
    rows,names,refs=resource_pool(snapshot);careers=read('static/careers/career_skill_profiles.json')['careers']
    equipment=read('static/careers/equipment_profiles.json')['profiles'];by_id={};category={int(r['iID']):r for r in read('static/feature_resources/SkillCategory_rows.json')if'iID'in r}
    refs.extend(source(p)for p in('static/careers/career_skill_profiles.json','static/careers/equipment_profiles.json','static/feature_resources/SkillCategory_rows.json'))
    for career in careers:
        for skill in career['principal_skills']:
            by_id[skill['skill_id']]=dict(skill_id=skill['skill_id'],symbol=skill['symbol'],name=skill.get('name'),
                family='career',career_id=career['career_id'],original_min_level=skill['acquisition_level'],
                mainquest=skill['mainquest_auto_learn'],acquisition_text=skill['acquisition_text'],starter_careers=[])
        # Supplementary does not mean an internal child: the shipped UI has
        # 28 selectable Wenxin fusions and36 idle actions. Keep them explicit
        # for the separate fusion state adapter, never blanket-grant them.
        for skill in career['supplementary_skills']:
            fusion='文心交融'in skill['acquisition_text']
            by_id[skill['skill_id']]=dict(skill_id=skill['skill_id'],symbol=skill['symbol'],name=skill.get('name'),
                family='career_fusion'if fusion else'career_idle',career_id=career['career_id'],
                original_min_level=None,mainquest=False,acquisition_text=skill['acquisition_text'],starter_careers=[])
    merges=read('static/learning/WenxinSpellMergeTable_rows.json')
    comm_raw=(HERE/'static/learning/WenxinCommTable.xml').read_bytes()
    comm=next(n.attrib for n in ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',comm_raw)).iter()if n.get('open_actor_level'))
    enums={c['enum']:c['career_id']for c in careers};seen_fusions=set()
    for merge in merges:
        sid=int(merge['target_spell_id']);item=by_id[sid]
        if item['family']!='career_fusion'or item['career_id']!=enums[merge['career']]or sid in seen_fusions:raise ValueError('Original fusion source mismatch')
        seen_fusions.add(sid);item.update(original_min_level=int(comm['open_actor_level']),
            original_prerequisites=[int(x)for x in merge['spell_ids'].split(';')],
            original_fusion_variant=int(merge['id']),original_fusion_group=int(merge['group_id']),
            original_wenxin_quest=int(comm['quest_id']))
    if len(seen_fusions)!=28 or seen_fusions!={sid for sid,item in by_id.items()if item['family']=='career_fusion'}:raise ValueError('Exact28 original fusions required')
    refs.extend(source(p)for p in('static/learning/WenxinSpellMergeTable_rows.json','static/learning/WenxinSpellMergeTable.xml','static/learning/WenxinCommTable.xml'))
    for index in(1,2):
        rel=f'static/feature_resources/SkillExplainCfgClientTable_{index}_rows.json';refs.append(source(rel))
        for skill in read(rel):
            symbol=skill.get('SkillGroupStringID','')
            if not symbol.startswith(('SKILLL_QG_','SKILLL_JH_')):continue
            sid=int(skill['SkillGroupID']);text=skill.get('ContentStr','');plain=re.sub('<[^>]*>','',text)
            level=re.search(r'(?:角色达到\s*|)(\d+)级',plain)
            career=None
            if '_SpecialJump_Learn'in symbol:
                tag=symbol.split('_')[2];career=QG_CAREERS.get(tag)
            by_id[sid]=dict(skill_id=sid,symbol=symbol,name=names.get(sid),family='qinggong'if'_QG_'in symbol else'general',
                career_id=career,original_min_level=int(level[1])if level else None,mainquest='主线任务'in text,
                acquisition_text=text,starter_careers=[])
    if 1109530 not in by_id:
        from native_career_flight import BOOK_CAPTURE,wanxiang_book_row
        rows[1109530]=copy.deepcopy(wanxiang_book_row());refs.append(source(BOOK_CAPTURE))
        by_id[1109530]=dict(skill_id=1109530,symbol='SKILLL_QG_WX_SpecialJump_Learn',name='我意凌云',
            family='qinggong',career_id=13,original_min_level=50,mainquest=False,
            acquisition_text='50级以上使用《我意凌云》技能书后习得。',starter_careers=[])
    for sid in STARTER_SHARED:
        item=by_id.setdefault(sid,dict(skill_id=sid,symbol=None,name=names.get(sid),family='starter_shared',career_id=None,
            original_min_level=None,mainquest=False,acquisition_text='',starter_careers=[]))
        item['starter_careers']=[int(cid)for cid,p in equipment.items()if sid in p['newbie_skills']]
        if not item['starter_careers']:raise ValueError('Original starter skill source changed')
    special={item['career_id']:sid for sid,item in by_id.items()if'_SpecialJump_Learn'in(item['symbol']or'')and item['career_id']is not None}
    for sid,item in by_id.items():
        row=rows.get(sid);words=row.get('words',[])if row else[];text=item['acquisition_text']
        item.update(resource_present=bool(row),rank_one_root=bool(row and row.get('group_at8')==sid and row.get('byte_at28')==1),
            passive=bool(len(words)>15 and(words[15]>>16)&255),intrinsic=bool(len(words)>15 and(words[15]>>8)&255),
            client_skill=bool(len(words)>15 and words[15]&255),behavior_id=row.get('behaviorID')if row else None,
            original_category_id=(row.get('learning_fields')or{}).get('category_id')if row else None)
        item['original_category']=copy.deepcopy(category.get(item['original_category_id']))
        item['external_unlock']=item['family']=='career_fusion'or any(word in text for word in('购买','身份','技能书','习得心法','镇派淬炼','暂无获取','收藏'))
        item['depends_on_special_jump']=sid==1200000
        item['special_jump_by_career']=dict(special)if sid==1200000 else{}
        item['offline_compensation']=bool(item['mainquest']and not item['external_unlock'])
        item['level_practice']=bool(item['original_min_level']is not None and'打坐'in text and not item['external_unlock'])
    return dict(policy=POLICY,rows=by_id,resources=rows,sources=refs,
        differences=['Only a source-listed mainquest learning gate is replaced locally;no quest state is completed.',
                     'Original explicit character levels/career/book/identity/dependencies remain.',
                     'Level-only practice is offline automatic training;original trainer cost/XP consumption is not recovered.',
                     'No source acquisition level is fabricated from skill rank1;unknown non-mainquest/non-starter entries stay blocked.',
                     'Original needNotLearn actions are reported as intrinsic,not added to187. Existing learned passives are retained,not mass granted.'])


def decorate_profile(profile,*,known_unlocks=(),snapshot=None,story_flight=False):
    """Pure idempotent decoration, call after growth/enhancements composition.

    known_unlocks is trusted caller evidence for actual original book/unlock
    ownership, not a request flag. No unlock is manufactured by this module.
    Existing grown skills/metadata/branches and customized shortcut saves survive.
    """
    career=profile.get('id');level=profile.get('level')
    if type(career)is not int or not 0<=career<14 or type(level)is not int or not 1<=level<=200:raise ValueError('Exact original career/character level required')
    unlocked=set(known_unlocks)
    if any(type(v)is not int or not 0<v<2**31 for v in unlocked):raise ValueError('Explicit original unlocked skill IDs required')
    data=catalog(snapshot);result=copy.deepcopy(profile);original=list(profile['skills']);learned=set(original);added=[];blocked=[];intrinsic=[];compensated=[]
    # Preserve previously source-bound growth/passive/identity entries; only
    # known original career level gates tighten an old blanket display grant.
    for sid in original:
        item=data['rows'].get(sid)
        if item and ((item['career_id']is not None and item['career_id']!=career)or
                     (item['original_min_level']is not None and level<item['original_min_level'])):
            learned.discard(sid)
    pending=[i for i in data['rows'].values()if i['family']!='career']
    for item in pending:
        sid=item['skill_id'];reason=None
        if item['career_id']is not None and item['career_id']!=career:reason='other_career'
        elif item['family']=='career_fusion':reason='original_fusion_selection_required'
        elif item['family']=='career_idle':reason='original_idle_not_combat_learning'
        elif not item['resource_present']:reason='original_definition_missing'
        elif not item['rank_one_root']:reason='not_original_rank_one_root'
        elif item['passive']and not(item['external_unlock']and sid in unlocked):reason='passive_not_auto_granted'
        elif item['original_min_level']is not None and level<item['original_min_level']:reason='original_character_level'
        elif item['external_unlock']and sid not in unlocked:reason='original_external_unlock_required'
        elif item['depends_on_special_jump']:
            parent=item['special_jump_by_career'].get(career)
            if parent not in learned and parent not in unlocked:reason='original_special_jump_prerequisite'
            elif level<50:reason='original_parent_character_level'
        elif not(career in item['starter_careers']or item['offline_compensation']or item['level_practice']or sid in unlocked):reason='original_acquisition_unknown'
        if reason is None and item['intrinsic']:
            intrinsic.append(sid);reason='original_need_not_learn'
        if reason:
            blocked.append(dict(skill_id=sid,reason=reason));continue
        if sid not in learned:learned.add(sid);added.append(sid)
        if item['offline_compensation']:compensated.append(sid)
    if story_flight and career in (6,10,11,12,13):
        # 少林、从龙只在本次见闻内试用本门轻功。切换新旧轻功仍走技能书规则。
        from skill_book_state import SPECIAL
        passive = SPECIAL[career]
        result['_story_flight'] = True
        if passive not in learned:
            learned.add(passive)
            added.append(passive)
        blocked = [item for item in blocked if item['skill_id'] != passive]
    result['skills']=[sid for sid in original if sid in learned]+[sid for sid in added if sid not in original]
    # Keep original principal mainquest grants explicit in the audit, rather
    # than pretending their source quests have been completed.
    compensated.extend(sid for sid in result['skills']if data['rows'].get(sid,{}).get('offline_compensation'))
    entries={e['skill_id']:copy.deepcopy(e)for e in profile.get('skill_entries',[])}
    result['skill_entries']=[entries.get(sid,asdict(SkillEntry(sid,1,sid)))for sid in result['skills']]
    result['main_slots']=[sid for sid in profile['main_slots']if sid in learned]
    present={r['id']for r in result['resources']['rows']};todo=[*added,*intrinsic];visited=set()
    while todo:
        sid=todo.pop(0)
        if sid in visited:continue
        visited.add(sid);row=data['resources'].get(sid)
        if row is None:continue
        if sid not in present:result['resources']['rows'].append(copy.deepcopy(row));present.add(sid)
        todo.extend(row.get('subSkills',{}).get('values',[]))
    names=dict(profile.get('skill_names',{}))
    for sid in [*added,*intrinsic]:
        name=data['rows'][sid]['name']
        if name:names[str(sid)]=name
    result['skill_names']=names
    # No main bar insertion, no script_cast/branch widening, no original row
    # overwrite: enhancements can remain the final authority for existing rows.
    prior=profile.get('_offline_learning',{})
    prior_added=set(prior.get('added_ids',[]))if prior.get('policy')==POLICY else set()
    result['_offline_learning']=dict(policy=POLICY,added_ids=sorted((prior_added|(set(result['skills'])-set(original)))&set(result['skills'])),
        mainquest_compensation_ids=sorted(set(compensated)),intrinsic_ids=sorted(set(intrinsic)),
        blocked=blocked,sources=data['sources'],differences=data['differences'],
        quest_state_changed=False,automatic_casts=False)
    return result
