"""Canonicalize successful5aa Buff snapshots without changing original evidence."""
from pathlib import Path
import copy,hashlib,json,struct
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
TOKEN='5aa04bf06ca9409c98864b9e1849ac20'
FILES=(TOKEN+'_entry_buff_conditions.json',TOKEN+'_common_buff_recovery_part1.json',TOKEN+'_common_buff_recovery_part2.json')

def build():
    sources={};definitions={};membership=None;identity=None
    def load(path):
        raw=(CORE/path).read_bytes();sources[path]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest());return json.loads(raw)
    for filename in FILES:
        path='static/combat/'+filename;d=load(path);c=d['conditions'];current=dict(game=d['game'],owner=d['owner'],module_base=d['module_base'],exe_sha256=d['exe_sha256'])
        if d.get('read_only')is not True or d.get('capture_complete')is not True or d.get('session')!=TOKEN or c.get('stable')is not True or c.get('membership_complete')is not True or c.get('qs_complete')is not True or c.get('missing_ids')or c.get('expression_errors'):
            raise ValueError('Complete original Buff capture required')
        if identity is not None and current!=identity:raise ValueError('Buff source process identity differs')
        identity=current
        if membership is not None and c['membership_index']!=membership:raise ValueError('Buff membership changed between captures')
        membership=copy.deepcopy(c['membership_index'])
        for row in c['rows']:
            raw=bytes.fromhex(row['raw_hex']);sid=row['id']
            if len(raw)!=0xC0 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']or struct.unpack_from('<I',raw)[0]!=sid or struct.unpack_from('<i',raw,0x70)[0]!=row['group']:
                raise ValueError('Original Buff raw prefix binding mismatch')
            if len(row['functions'])!=9 or any('error'in v or 'unread'in v for v in row['functions'].values()):raise ValueError('All nine original Buff QS slots required')
            canonical={k:copy.deepcopy(v)for k,v in row.items()if k not in('requested_id','requested_group')}
            if str(sid)in definitions:
                old={k:v for k,v in definitions[str(sid)].items()if k!='sources'}
                if old!=canonical:raise ValueError('Overlapping original Buff definitions differ')
            else:definitions[str(sid)]={**canonical,'sources':[]}
            definitions[str(sid)]['sources'].append(dict(path=path,row_id=sid,raw_sha256=row['raw_sha256']))
    calls={}
    for batch in('learning','fusion_motion'):
        path='static/learning/'+TOKEN+'_joint_'+batch+'.json';d=load(path)
        if d.get('capture_complete')is not True or d['conditions'].get('stable')is not True:raise ValueError('Complete original Skill QS required')
        for row in d['conditions']['rows']:
            for fn,expr in row['functions'].items():
                for fr in expr.get('frames',[]):
                    for op in fr['operations']:
                        a=[arg['value']for arg in op['arguments']]
                        if op['operation_name']!='AddBuff'or len(a)<4 or not isinstance(a[2],str)or not a[2].isdigit():continue
                        sid=int(a[2]);calls.setdefault(str(sid),[]).append(dict(source=path,skill_id=row['id'],function=fn,frame=fr['index'],cell_index=op['index'],
                            arguments=a,conditions=copy.deepcopy(fr['conditions']),persist_time_literal=a[3],persist_time_unit_proved=False))
    groups={}
    for r in membership:groups.setdefault(str(r['group']),[]).append(r['id'])
    return dict(schema='original-shared-buff-materials-v1',read_only=True,sources=sources,identity=identity,
        definitions=definitions,membership_index=membership,group_members=groups,addbuff_literals=calls,
        counts=dict(definitions=len(definitions),membership=len(membership),source_rows=[81,64,78]),
        duration=dict(default_whole_time=None,default_whole_time_proved=False,restore_interval=None,restore_interval_proved=False,
            zero_persist_time_semantics='unknown_original_server_semantics',negative_persist_time_semantics='unknown_original_server_semantics'),
        differences=['Raw C0 prefixes and all nine QS slots are original snapshots; this file evaluates no callback.',
            'Group membership is from the actual complete23697-row table,not group-to-ID arithmetic.',
            'No default whole-time,restore interval,or zero/negative lifetime semantics were proved. Scene lease is an explicit owner policy.',
            'A group member can exist in the index without its complete definition being captured; that definition stays unavailable.'])

if __name__=='__main__':
    d=build();p=HERE/'shared_buff_resources.json';p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8');print(d['counts'])
