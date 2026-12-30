"""Create an uninstalled source-bound JS candidate;never attach/evaluate it."""
from pathlib import Path
import hashlib,json
CORE=Path(__file__).resolve().parents[2]
SOURCE=CORE/'static/npc/terrain_bridge.js'
BASE_SHA='caf08eace115c5d1843c8455906bea35f848cf51e385d180247c14052d6708a6'


def build():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=BASE_SHA:raise ValueError('Terrain bridge source changed; review before rebuilding')
    text=raw.decode('utf8')
    at=' if(typeof module!==\'undefined\'&&module.exports){module.exports={validContext,makePlayerSample};return;}'
    helper=''' function freshRollOrigin(job,c){
  return validContext(c)&&job&&['scene','actor','map_id'].every(k=>job[k]===c[k])&&
   Array.isArray(job.points)&&job.points.length>0&&job.points.length<=64&&
   job.points.every(p=>p&&typeof p.key==='string'&&/^entry-motion:[0-9]+:[0-9]+:[0-9]+$/.test(p.key));
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={validContext,makePlayerSample,freshRollOrigin};return;}'''
    edits=[(at,helper),('function samplePlayer(){','function samplePlayer(force=false){'),
        ('const now=Date.now();if(now>=lastSampleTime&&now-lastSampleTime<200)return;lastSampleTime=now;',
         'const now=Date.now();if(!force&&now>=lastSampleTime&&now-lastSampleTime<200)return;lastSampleTime=now;'),
        ("   if(job.index===job.points.length){\n    send({kind:'npc_height_result'",
         "   if(job.index===job.points.length){\n    // Refresh the already guarded local sample before this owned path answer.\n    if(freshRollOrigin(job,context))samplePlayer(true);\n    send({kind:'npc_height_result'")]
    for old,new in edits:
        if text.count(old)!=1:raise ValueError('Exact bridge edit missing or ambiguous')
        text=text.replace(old,new)
    out=CORE/'static/movement/terrain_fresh_origin_candidate.js';out.write_text(text,encoding='utf8')
    return dict(source=str(SOURCE.relative_to(CORE)),source_sha256=BASE_SHA,
                candidate=str(out.relative_to(CORE)),candidate_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
                live_install=False,game_process_read=False,new_native_calls=False)


if __name__=='__main__':print(json.dumps(build()))
