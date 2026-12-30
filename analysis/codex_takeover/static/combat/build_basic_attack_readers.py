"""Generate independent fixed-scope basic readers from reviewed pure templates.

Does not modify frozen joint/tiger readers or open a process.
"""
from pathlib import Path
import hashlib
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]

def main():
    manifest=HERE/'basic_attack_condition_manifest.json';sha=hashlib.sha256(manifest.read_bytes()).hexdigest()
    template=(CORE/'static/learning/joint_condition_reader.py').read_text('utf8')
    out=template.replace("MANIFEST_SHA256='6cc648c22c3f20693ff0d59358dc1e7170f8dbbc06fa59f9a91b1de9511c4925'",f"MANIFEST_SHA256='{sha}'")
    out=out.replace("BATCHES=('learning','fusion_motion')","BATCHES=('legacy_basics','wudu_precast')\nLEGACY_IDS=(18101001,18101101,18101301,18101401,16105001,16105101,16105201,16105301,15306001,15306101,15306201,13118001,13118101,13118201,13118401,13118301,13118501,14119001)")
    out=out.replace('joint_condition_manifest.json','basic_attack_condition_manifest.json').replace('read_joint_conditions','read_basic_conditions')
    out=out.replace('fixed-original-joint-learning-fusion-motion-v1','fixed-original-basic-attack-conditions-v1')
    out=out.replace("[61,22]or len(m['definitions'])!=83","[18,1]or len(m['definitions'])!=19")
    out=out.replace("Exact61+22 original joint scope required","Exact18+1 original basic scope required")
    out=out.replace("    for source in m['sources']:","    if m['batches'][0]['skill_ids']!=list(LEGACY_IDS)or m['batches'][1]['skill_ids']!=[17100001]:raise ValueError('Fixed basic skill IDs required')\n    for source in m['sources']:")
    out=out.replace("        rows=[];errors=[]", "        rows=[];errors=[]")
    marker="    rows=[];errors=[]"
    if marker not in out:raise ValueError('Reviewed reader shape changed')
    out=out.replace(marker,"    for sid,row in got.items():\n        expected=manifest['definitions'][str(sid)]\n        if row['words'][30]!=expected['cast_group_type']or (row['logicFunction']=='0x0')is not expected['original_logic_function_null']:\n            raise ValueError('Original basic cast-group/LogicFunc changed:'+str(sid))\n"+marker)
    out=out.replace('original-joint-learning-fusion-motion-conditions-v1','original-basic-attack-conditions-v1')
    out=out.replace('Joint','Basic').replace('joint','basic').replace('Gaibang','Basic')
    out=out.replace('Fixed two source-bound batches;','Fixed18+1 source-bound basic batches;')
    out=out.replace('            functions[name]=expression(p)',"            try:functions[name]=expression(p)\n            except (ValueError,UnicodeDecodeError)as exc:raise ValueError('Basic expression '+str(sid)+':'+name+':'+str(exc))from exc")
    (HERE/'basic_attack_condition_reader.py').write_text(out,encoding='utf8')
    wrapper=(CORE/'read_joint_skill_conditions.py').read_text('utf8')
    wrapper=wrapper.replace('static.learning.joint_condition_reader import load_manifest,read_joint_conditions,BATCHES',
        'static.combat.basic_attack_condition_reader import load_manifest,read_basic_conditions,BATCHES')
    wrapper=wrapper.replace("static/learning/joint_condition_manifest.json","static/combat/basic_attack_condition_manifest.json")
    wrapper=wrapper.replace("static/learning/joint_condition_reader.py","static/combat/basic_attack_condition_reader.py")
    wrapper=wrapper.replace('read_joint_conditions','read_basic_conditions').replace('Fixed joint batch','Fixed basic batch').replace('joint condition scope','basic condition scope')
    wrapper=wrapper.replace('owned-joint-static-skill-conditions-v1','owned-basic-static-skill-conditions-v1')
    wrapper=wrapper.replace("        raise ValueError('Exact complete immutable basic condition scope required')", "        raise ValueError('Exact complete immutable basic condition scope required:'+json.dumps(dict(batch=batch,missing=data.get('missing'),expression_errors=data.get('expression_errors'))))")
    wrapper=wrapper.replace("HERE/'static/learning'/(token+'_joint_'+batch+'.json')","HERE/'static/combat'/(token+'_basic_'+batch+'.json')")
    wrapper=wrapper.replace('One of two fixed joint-QS owned static-resource RPM batches','One of two fixed18+1 basic-QS owned static-resource RPM batches')
    # A persistent exclusive claim also prevents two simultaneous invocations
    # producing success+error artifacts for one session/batch.
    needle="    if out.exists()or error.exists():raise FileExistsError('This session resource capture already exists;refusing overwrite')"
    wrapper=wrapper.replace(needle,needle+"\n    claim=out.with_suffix('.claim.json')\n    with claim.open('x',encoding='utf8')as stream:json.dump(dict(session=args.session,batch=args.batch,read_only=True),stream)")
    (CORE/'read_basic_attack_conditions.py').write_text(wrapper,encoding='utf8')
    print(sha)

if __name__=='__main__':main()
