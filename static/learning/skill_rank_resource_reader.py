"""Prepared supplied-rd SkillLearn capture. Never opens a process or calls native code.

This is resource evidence, NOT an upgrade permission/quote. Unknown predicates,
both Xiuwei fields, callbacks and all original raw bytes remain explicit.
No startup hook, file writer, resource loading or real Store is provided.
"""
from pathlib import Path
import copy
import hashlib
import json
import struct
import time

CORE = Path(__file__).resolve().parents[2]
EXE_SHA256 = 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
SOURCE_PATHS = ('career_profiles.py','static/careers/career_runtime_profiles.json',
    'static/careers/career_skill_profiles.json','static/feature_resources/runtime_20261029_082307/skills.json',
    'static/learning/resource_reader.py','static/learning/skill_rank_resource_reader.py')
MAX_ROWS = 32768
MAX_IDS = 2048
MAX_BYTES = 24*1024*1024
MAX_SECONDS = 10
GUARDS = {
    'original_world': (0x265D798, '488b1db9788804'),
    'learn_table_world_offset': (0x1CB45F5, '4881c1a8010000'),
    'learn_table_world_name': (0x1CB4609, '488d15e8718403'),
    'learn_table_items_offset': (0x309045E, '41b918000000458d4160'),
    'row_actor_level': (0x30906AB, 'ba38000000'),
    'row_money': (0x30906E5, 'ba3c000000'),
    'row_experience': (0x309071F, 'ba40000000'),
    'row_need_xiuwei': (0x3090759, 'ba44000000'),
    'row_self': (0x3090793, 'ba48000000'),
    'row_probability': (0x30907CD, 'ba4c000000'),
    'row_banggong': (0x3090BF4, 'ba9c00000041b804000000'),
    'row_second_xiuwei_i64': (0x3090C60, 'baa000000041b808000000'),
    'fullskill_lookup_hash': (0x49E7232, '480590000000'),
}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')).hexdigest()


def manifest():
    from career_profiles import load_profiles
    profiles = load_profiles(130)
    groups = {}; meta = {}
    for career,p in profiles.items():
        for row in p['resources']['rows']:
            if row['id'] in p['skills']:
                group=row['group_at8'];groups.setdefault(group,set()).add(career)
                meta[row['id']] = (group,row['words'][10])
    raw=json.loads((CORE/SOURCE_PATHS[3]).read_bytes())
    for row in raw['rows']:
        if row['group_at8'] in groups:
            item=(row['group_at8'],row['words'][10])
            if row['id'] in meta and meta[row['id']]!=item:raise ValueError('Original rank source disagreement')
            meta[row['id']]=item
    if not 1<=len(meta)<=MAX_IDS:raise ValueError('Exact rank manifest bound')
    rows=[dict(id=sid,level_group=group,rank=rank,careers=sorted(groups[group])) for sid,(group,rank)in sorted(meta.items())]
    return dict(schema='original-martial-rank-resource-request-v1',read_only=True,enabled=False,
        exe_sha256=EXE_SHA256,ids=rows,
        sources={p:hashlib.sha256((CORE/p).read_bytes()).hexdigest() for p in SOURCE_PATHS},
        scope='Only original captured rank rows sharing currently declared learned groups; no guessed IDs/levels or upgrade grant')


def validate_manifest(request):
    expected=manifest()
    if request!=expected:raise ValueError('Exact current source/version-bound rank manifest required')
    return expected


def _address(p,n):
    if type(p)is not int or type(n)is not int or not 0x10000<=p<0x7fffffffffff or n<1 or n>65536 or p+n>0x7fffffffffff:
        raise ValueError('Bounded static read address required')


def capture(rd,base,request,*,exe_sha256,clock=time.monotonic):
    """Caller supplies its existing owned read-only handle/budget, never a native callable.

    Caller must independently verify process identity/executable and serialize a
    successful result. Missing original rows stay missing, not zero-cost rows.
    """
    validate_manifest(request)
    if exe_sha256!=EXE_SHA256:raise ValueError('Exact original executable version required')
    _address(base,1)
    started=clock();used=0;calls=0
    def read(p,n):
        nonlocal used,calls
        _address(p,n)
        if used+n>MAX_BYTES or calls>=100000 or clock()-started>MAX_SECONDS:raise ValueError('Static rank capture budget exceeded')
        value=rd(p,n);calls+=1;used+=n
        if not isinstance(value,(bytes,bytearray)) or len(value)!=n:raise ValueError('Partial static rank read')
        return bytes(value)
    at=lambda va:base+va-0x400000
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    def guards():
        for name,(va,data)in GUARDS.items():
            if read(at(va),len(bytes.fromhex(data))).hex()!=data:raise ValueError('Original byte guard '+name)
    def context():
        world=q(at(0x6EE5058));table=q(world+0x1A8);manager=q(world+0x190)
        if q(table)!=at(0x56E50B8):raise ValueError('Original SkillLearnTable complete vtable required')
        begin,end,capacity=struct.unpack('<QQQ',read(table+0x78,24))
        if not begin or end<begin or capacity<end or (end-begin)%256 or end-begin>MAX_ROWS*256 or capacity-begin>MAX_ROWS*256:
            raise ValueError('Original SkillLearn stSkillLearnInfo256 vector bounds')
        buckets=q(manager+0x98);count=struct.unpack('<I',read(manager+0xA0,4))[0]
        if not buckets or not 1<=count<=1000000:raise ValueError('Original FullSkill hash bound')
        return dict(world=world,table=table,begin=begin,end=end,capacity=capacity,manager=manager,buckets=buckets,count=count)
    def whole_vector(ctx):
        return b''.join(read(p,min(65536,ctx['end']-p)) for p in range(ctx['begin'],ctx['end'],65536))
    guards();before=context();raw_table=whole_vector(before)
    wanted={r['id']:r for r in request['ids']};learn={};definitions={};nodes={};heads={};out=[]
    for offset in range(0,len(raw_table),256):
        raw=raw_table[offset:offset+256];sid=struct.unpack_from('<I',raw)[0]
        if sid not in wanted:continue
        if sid in learn:raise ValueError('Ambiguous duplicate original SkillLearn ID')
        i=lambda off:struct.unpack_from('<i',raw,off)[0]
        learn[sid]=dict(id=sid,raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
            required_actor_level=i(0x38),nNeedMoney=i(0x3c),nNeedExpr=i(0x40),nNeedXiuwei=i(0x44),
            UpBySelf=i(0x48),UpProb=i(0x4c),RandomLearn=i(0x50),nBanggong=i(0x9c),
            nXiuwei=struct.unpack_from('<q',raw,0xa0)[0],
            unknown_prerequisites_preserved=True,eligibility_or_cost_quote_complete=False)
    for sid,meta in sorted(wanted.items()):
        index=sid%before['count'];head=q(before['buckets']+index*8)
        if index in heads and heads[index]!=head:raise ValueError('Native bucket changed')
        heads[index]=head;node=head;seen=set();pointer=0
        while node:
            if node in seen or len(seen)>=128:raise ValueError('Original rank bucket cycle/limit')
            seen.add(node);raw=read(node,24)
            if node in nodes and nodes[node]!=raw:raise ValueError('Original rank node changed')
            nodes[node]=raw;key,p,nxt=struct.unpack('<I4xQQ',raw)
            if key==sid:pointer=p;break
            node=nxt
        definition=None
        if pointer:
            raw=read(pointer,0x238);words=struct.unpack_from('<32I',raw)
            if (words[0],words[2],words[10])!=(sid,meta['level_group'],meta['rank']):raise ValueError('Native exact rank definition differs from original bound source')
            if pointer in definitions and definitions[pointer]!=raw:raise ValueError('Aliased native rank definition')
            definitions[pointer]=raw
            definition=dict(id=sid,level_group=words[2],rank=words[10],raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
                original_callbacks_not_expanded=True)
        out.append(dict(id=sid,level_group=meta['level_group'],rank=meta['rank'],careers=meta['careers'],definition=definition,learn=learn.get(sid)))
    for p,raw in nodes.items():
        if read(p,24)!=raw:raise ValueError('Original rank lookup node changed during capture')
    for index,head in heads.items():
        if q(before['buckets']+index*8)!=head:raise ValueError('Original rank hash head changed during capture')
    for p,raw in definitions.items():
        if read(p,len(raw))!=raw:raise ValueError('Original FullSkill definition changed during capture')
    if whole_vector(before)!=raw_table or context()!=before:raise ValueError('Original SkillLearn context/vector changed during capture')
    guards();validate_manifest(request)
    result=dict(schema='original-martial-rank-resource-snapshot-v1',read_only=True,enabled=False,stable=True,truncated=False,
        exe_sha256=exe_sha256,manifest_sha256=digest(request),rows=out,
        context=before,bytes_read=used,read_calls=calls,missing_definitions=[r['id']for r in out if r['definition']is None],
        missing_learning_rules=[r['id']for r in out if r['learn']is None],
        authority='resource evidence only; not a rank/skill/purchase grant, current UI use or complete eligibility quote')
    result['definition_set_sha256']=digest([(r['id'],r['definition']['raw_sha256']if r['definition']else None,
        r['learn']['raw_sha256']if r['learn']else None)for r in out])
    return result


class BoundResources:
    """Explicit immutable source-version binding; no discovery, hot reload or authorization."""
    enabled=False
    authorizes_upgrade=False
    def __init__(self,snapshot,request,*,expected_snapshot_sha256):
        validate_manifest(request)
        if digest(snapshot)!=expected_snapshot_sha256:raise ValueError('Trusted exact captured file digest required')
        if (snapshot.get('schema')!='original-martial-rank-resource-snapshot-v1' or snapshot.get('read_only')is not True or snapshot.get('stable')is not True
            or snapshot.get('truncated')is not False or snapshot.get('enabled')is not False
            or snapshot.get('manifest_sha256')!=digest(request) or snapshot.get('exe_sha256')!=EXE_SHA256):
            raise ValueError('Exact complete read-only static rank resource snapshot required')
        if [(r['id'],r['level_group'],r['rank'])for r in snapshot['rows']]!=[(r['id'],r['level_group'],r['rank'])for r in request['ids']]:
            raise ValueError('Original bound rank request order/identity required')
        stamps=[]
        for row in snapshot['rows']:
            for key,size in(('definition',0x238),('learn',256)):
                part=row[key]
                if part is None:continue
                raw=bytes.fromhex(part['raw_hex'])
                if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=part['raw_sha256']:raise ValueError('Captured original raw definition hash changed')
                if struct.unpack_from('<I',raw)[0]!=row['id']:raise ValueError('Captured raw ID mismatch')
                if key=='definition':
                    if (struct.unpack_from('<I',raw,8)[0],struct.unpack_from('<I',raw,0x28)[0])!=(row['level_group'],row['rank']):
                        raise ValueError('Captured raw level-group/rank mismatch')
                else:
                    fields=dict(required_actor_level=0x38,nNeedMoney=0x3c,nNeedExpr=0x40,nNeedXiuwei=0x44,
                        UpBySelf=0x48,UpProb=0x4c,RandomLearn=0x50,nBanggong=0x9c)
                    if any(part.get(name)!=struct.unpack_from('<i',raw,off)[0]for name,off in fields.items())or part.get('nXiuwei')!=struct.unpack_from('<q',raw,0xa0)[0]:
                        raise ValueError('Decoded learning fields differ from original raw definition')
                    if part.get('unknown_prerequisites_preserved')is not True or part.get('eligibility_or_cost_quote_complete')is not False:
                        raise ValueError('Unknown original prerequisites cannot become an upgrade grant')
            stamps.append((row['id'],row['definition']['raw_sha256']if row['definition']else None,row['learn']['raw_sha256']if row['learn']else None))
        if snapshot['missing_definitions']!=[r['id']for r in snapshot['rows']if r['definition']is None]or snapshot['missing_learning_rules']!=[r['id']for r in snapshot['rows']if r['learn']is None]:
            raise ValueError('Missing original rows must remain explicitly missing')
        if digest(stamps)!=snapshot['definition_set_sha256']:raise ValueError('Captured definition-set version mismatch')
        self._rows=copy.deepcopy({r['id']:r for r in snapshot['rows']})
        self._source=dict(snapshot_sha256=expected_snapshot_sha256,manifest_sha256=digest(request),
            definition_set_sha256=snapshot['definition_set_sha256'],exe_sha256=EXE_SHA256)
    def source(self):return copy.deepcopy(self._source)
    def row(self,sid):
        if type(sid)is not int or sid not in self._rows:raise ValueError('Skill outside exact bound original rank request')
        return copy.deepcopy(self._rows[sid])
