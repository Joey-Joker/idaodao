"""Compile the actual five KongQueLing roots and exact typed cast closure."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
ROOTS={28:202663011,29:202663111,30:202663211,31:202663311,32:202664011}

def arguments(op):return [a['value']for a in op['arguments']]

def build(path):
    path=Path(path).resolve();raw=path.read_bytes();capture=json.loads(raw);data=capture['active']
    if (capture.get('read_only')is not True or capture.get('native_calls')is not False or capture.get('process_writes')is not False or
        not data.get('capture_complete')or not data.get('stable')or data.get('truncated')or data.get('missing')or data.get('expression_errors')):
        raise ValueError('Complete immutable read-only original active capture required')
    rows={r['id']:r for r in data['rows']};plans={};used=set()
    for level,sid in ROOTS.items():
        row=rows[sid];fn=row['functions']['LogicFunc'];frames=fn['frames']
        cooked=lambda cells:[(c['operation_name'],arguments(c))for c in cells]
        if len(frames)!=3 or cooked(frames[0]['conditions'])!=[('None',[])]:raise ValueError('Original active three-frame route changed')
        clear=cooked(frames[0]['operations'])
        if clear!=[('ClearBuff',['10','Self','EventSource','Group','11017']),('ClearBuff',['10','Self','EventSource','Group','12080'])]:
            raise ValueError('Original active clear-group semantics changed')
        routes={}
        for name,index,predicate in(('ground',1,['EventSource','=','0']),('air',2,['EventSource','>','0'])):
            frame=frames[index]
            if cooked(frame['conditions'])!=[('CompareHeight',predicate)]:raise ValueError('Original active exact height predicate changed')
            calls=[]
            for op in frame['operations']:
                values=arguments(op)
                if(op['operation_name']!='CastSkill'or len(values)!=5 or values[0]!='EventSource'or
                    values[1]not in('EventSource','EventTarget')or values[3:]!=['0','0']):raise ValueError('Original active typed cast route changed')
                child=int(values[2]);target_mode='self'if values[1]=='EventSource'else'selected_hostile'
                calls.append(dict(skill=child,target_mode=target_mode,arguments=values));used.add(child)
            if(name=='ground'and(len(calls)!=1 or calls[0]['target_mode']!='selected_hostile'))or(name=='air'and[c['target_mode']for c in calls]!=['self','selected_hostile','selected_hostile']):
                raise ValueError('Original active ground/air target modes changed')
            routes[name]=calls
        if row['costMP']!=0 or row['cdLength']!=300000.:raise ValueError('Original active MP/cooldown changed')
        plans[str(sid)]=dict(shenbing_id=13,level=level,root=sid,clear_groups=[11017,12080],routes=routes)
        used.add(sid)
    selected={str(sid):rows[sid]for sid in sorted(used)}
    for sid,row in selected.items():
        blob=bytes.fromhex(row['raw_hex'])
        if len(blob)!=0x238 or hashlib.sha256(blob).hexdigest()!=row['raw_sha256']or struct.unpack_from('<I',blob)[0]!=int(sid):
            raise ValueError('Original active raw identity mismatch')
        row['logicFunction']=hex(struct.unpack_from('<Q',blob,0x190)[0])
        row['preCastFunction']=hex(struct.unpack_from('<Q',blob,0x188)[0])
    cooldowns={str(row['id']):row for row in capture['cooldowns']['rows']if row['id']in ROOTS.values()}
    if len(cooldowns)!=5:raise ValueError('Five original active cooldown bindings required')
    for sid,row in cooldowns.items():
        if row['native_cd_ms']!=300000 or row['cd_id']<=0:raise ValueError('Original active cooldown binding changed')
    return dict(schema='original-shenbing-active-catalog-v1',version=1,
        source=dict(path=str(path.relative_to(CORE)),sha256=hashlib.sha256(raw).hexdigest()),
        routers=plans,rows=selected,cooldowns=cooldowns,
        target_policy='original-typed-EventSource-EventTarget-preserved',
        motion_required_for_air=[dict(skill=202664036,operations=['InterruptSkill']),
            dict(skill=202664037,operations=['MoveTolerateOnce','Ascend','Slide'])],
        differences=['Ordinary shared Entry stage holds/timings remain explicit offline policy.',
            'Air movement requires a separate owned geometry implementation; no guessed parameter units.',
            'Hidden child IDs are dependencies, never new C2S/187 permissions.'])

if __name__=='__main__':
    data=build(sys.argv[1]);target=HERE/'active_catalog.json'
    target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(path=str(target),roots=len(data['routers']),rows=len(data['rows']))))
