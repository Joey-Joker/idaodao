"""Canonical successful observations only; failures/deferred remain explicit."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE))
TOKEN='5aa04bf06ca9409c98864b9e1849ac20'
FILES=(f'static/learning/{TOKEN}_joint_learning.json',f'static/learning/{TOKEN}_joint_fusion_motion.json',
       f'static/learning/{TOKEN}_common_cast_server.json',f'static/learning/{TOKEN}_common_client_roots.json')


def build():
    rows={};refs=[];identity=None;deferred=[]
    for index,path in enumerate(FILES):
        raw=(CORE/path).read_bytes();d=json.loads(raw);c=d['conditions']
        if not d.get('read_only')or not d.get('capture_complete')or not c.get('stable')or c.get('missing')or c.get('truncated')or c.get('expression_errors'):raise ValueError('Complete immutable successful observations required')
        this={k:d[k]for k in('session','game','owner','exe_sha256','module_base','native_before','native_after')}
        if this['session']!=TOKEN or this['native_before']!=this['native_after']or identity is not None and identity!=this:raise ValueError('Same source-owned static context required')
        identity=this
        for row in c['rows']:
            data=bytes.fromhex(row['raw_hex']);sid=row['id']
            if len(data)!=0x238 or hashlib.sha256(data).hexdigest()!=row['raw_sha256']or row['words']!=list(struct.unpack_from('<32I',data))or sid!=row['words'][0]or sid in rows:raise ValueError('Unique original107 row raw integrity required')
            rows[sid]=row
        if index==3:
            if d.get('root_capture_complete')is not True or d.get('dependency_closure_complete')is not False:raise ValueError('Root-only dependency boundary must remain explicit')
            deferred=c['deferred_outgoing']
        refs.append(dict(path=path,sha256=hashlib.sha256(raw).hexdigest(),rows=len(c['rows'])))
    if len(rows)!=107 or len(deferred)!=35:raise ValueError('Exact107 rows/deferred35 required')
    failures=[]
    for path in(f'static/learning/{TOKEN}_common_cast_client_prediction.error.json',f'static/combat/{TOKEN}_common_buff_conditions.error.json'):
        raw=(CORE/path).read_bytes();failures.append(dict(path=path,sha256=hashlib.sha256(raw).hexdigest(),error=json.loads(raw).get('error')))
    return dict(schema='original-common107-conditions-v1',read_only=True,stable=True,identity=identity,sources=refs,rows=list(rows.values()),
        dependency_closure_complete=False,deferred_outgoing=deferred,retained_failures=failures,
        boundaries=['83 exact joint rows;10 complete server dependency rows;14 original producer roots only.',
                    'Client dependency closure stopped by the original128/depth8 guard. Root-only capture does not complete it.',
                    'No clientLua evaluation,source condition bypass or automatic hidden-child learning.'])


if __name__=='__main__':
    out=build();(HERE/'common_conditions.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(rows=len(out['rows']),deferred=len(out['deferred_outgoing']),failures=len(out['retained_failures'])),ensure_ascii=False))
