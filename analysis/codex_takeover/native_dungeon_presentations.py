"""Pure bounded spawn presentation plans, no packets/state/native invocation.

Original camera function/Designer target and original Born skill references
are exact resource links. Spawn scheduling,camera lifetime and declared child
ordering are explicitly offline presentation rules. Original stats stay intact.
"""
from pathlib import Path
import copy,hashlib,math
from native_dungeon_intro_catalog import content as _original,presentation_plan as _safe_plan
from native_birth_visuals import plan as _birth_plan

HERE=Path(__file__).resolve().parent
RULE='offline-boss-presentation-plan-v1'
FALLBACK_TARGET_BASE=0x60000000
MIN_CAMERA_DURATION=3.0
MAX_CAMERA_DURATION=15.0
MAX_HOLD_DURATION=30.0
CLOSE_SPAWN_CAMERA='original_target_without_near_v1'
BLOOD_CLOTH_SOURCE='static/dungeons/event_chain/common_logic/Common_23898199.lua'
BLOOD_CLOTH_SHA256='f869e654ae14f300b55461ef3a493a900d1e917825e98441708279382605ccc2'
_CLOSE_PRESETS={
    1:dict(template_id=20902265,target_id=1099,function_id=645131,dof=[2000,5000,4,.2,.75,5],target=[1099,150,1.5,500,True,True,1],omitted_near=[2600,1]),
    2:dict(template_id=20902269,target_id=1216,function_id=645198,dof=[1000,3000,4,.2,.75,5],target=[1216,100,1,500,True,True,1],omitted_near=[4200,1.5]),
    3:dict(template_id=20902272,target_id=1292,function_id=650471,dof=[1000,3000,4,.2,.75,5],target=[1292,150,1,300,True,True,1],omitted_near=[3000,1]),
}

def _ref(path):
    path=HERE/path
    raw=path.read_bytes()
    return dict(path=str(path.relative_to(HERE)).replace('\\','/'),sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
def _duration(value):
    if type(value)not in(int,float) or not math.isfinite(value) or value<0:raise ValueError('Finite original presentation time required')
    return float(value)

def plan(map_id,boss_id,*,close_spawn_camera=False):
    """Detached235-map/Boss plan. Caller owns prepared handshake and cleanup.

    mode identifies the camera source:even a fallback camera may accompany an
    exact original Born visual. duration is the <=15s camera lifetime;the
    separate <=30s hold_duration retains every scheduled birth visual tail.
    """
    if type(close_spawn_camera)is not bool:raise ValueError('Explicit boolean close-spawn camera option required')
    safe=_safe_plan(map_id,boss_id);original=_original(map_id)
    if safe['template_id']!=next(b['template_id'] for b in original['bosses'] if b['boss_id']==boss_id):raise ValueError('Presentation identity mismatch')
    functions={(f['source'],f['function_id']):f for f in original['functions']}
    camera=None
    for candidate in safe['camera_starts']:
        if not candidate['proof']['allowed']:continue
        function=functions.get((candidate['source'],candidate['function_id']))
        if function is None:continue
        targets=function['camera_targets'];ids={t['instance_id'] for t in targets}
        if len(ids)!=1 or len(candidate['event_ids'])!=1:continue
        if not all(t['exact_scene_point'] and len(t['points'])==1 and int(t['points'][0].get('NPCID',-1))==safe['template_id'] for t in targets):continue
        target=next(iter(ids))
        if type(target)is not int or not 0<target<2**31:continue
        camera=(candidate,function,target);break
    steps=[];birth_sources=[];end=0.;differences=[]
    for action in safe['born_visual_candidates']:
        skill=action['skill_id'];visual=_birth_plan(skill)
        delay=_duration(action['delay_ms'])/1000
        if not visual['steps']:continue
        duration=_duration(visual['max_duration'])
        birth_sources.append(copy.deepcopy(action['source']))
        for index,step in enumerate(visual['steps']):
            at=delay+_duration(step['offset']);tail=at+_duration(step['max_duration'])
            steps.append(dict(at=at,root_skill=skill,index=index))
            end=max(end,tail)
        end=max(end,delay+duration)
        if visual.get('original_server_child_order_proven') is False:
            differences.append('Original birth root/children retained;declared child order and wait guards are explicit offline visual rules;server Logic is suppressed.')
    steps.sort(key=lambda s:(s['at'],s['root_skill'],s['index']))
    if end>MAX_HOLD_DURATION:raise ValueError('Complete original birth visual exceeds30s bounded presentation;no steps truncated')
    camera_duration=min(MAX_CAMERA_DURATION,max(MIN_CAMERA_DURATION,end))
    hold_duration=max(camera_duration,end)
    if camera:
        candidate,function,target=camera;mode='original';logic=candidate['event_ids'][0];fid=candidate['function_id']
        refs=[_ref(candidate['source']),_ref(original['asset']['source'])]
        raw_camera=dict(function=function['function'],line=function['line'],targets=copy.deepcopy(function['camera_targets']),proof=copy.deepcopy(candidate['proof']))
        differences.append('Exact original camera body/target selected;trigger at offline Boss spawn and bounded camera lifetime are reconstructed rules.')
        if len(safe['camera_starts'])>1:differences.append('First source-ordered safe exact camera candidate selected by explicit offline policy;original trigger ordering is unrecovered.')
    else:
        mode='fallback';target=FALLBACK_TARGET_BASE+boss_id;logic=original['event_ids'][0] if len(original['event_ids'])==1 else None;fid=None;refs=[];raw_camera=None
        if not 0<target<2**31:raise ValueError('Reserved offline target outside positive i32')
        differences.append('No certified exact original Boss camera;use bounded offline Boss-focus/name presentation with reserved Designer target;not an original cutscene.')
    if steps:refs.extend([_ref('static/dungeons/intro/birth_visual_plans.json'),_ref('native_birth_visuals.py')])
    differences.append('No emotion is selected by species/name;no birthBuff/status/damage/MP/CD or NPC-stat changes.')
    result=dict(cue_id=f'{RULE}:{map_id}:{boss_id}:{safe["template_id"]}',rule=RULE,
        map_id=map_id,boss_id=boss_id,template_id=safe['template_id'],name=safe['name'],
        mode=mode,target_id=target,logic_id=logic,function_id=fid,duration=camera_duration,
        camera_duration=camera_duration,hold_duration=hold_duration,born_steps=steps,
        differences=list(dict.fromkeys(differences)),
        rawsrc=dict(camera=raw_camera,sources=refs,birth_sources=birth_sources),
        guards=dict(prepared_handshake_required=True,once_per_instance_boss_spawn=True,
            ownership='current scene+actor+instance+Boss token',cancel_on=['skip','death','leave','map_change','actor_change'],
            cleanup='Stop camera/DOF and restore input on every completion/cancellation/timeout;hold does not prolong camera beyond15s.'),
        stat_policy='original_hp_attack_defense_unchanged')
    if close_spawn_camera and map_id==10298 and boss_id in _CLOSE_PRESETS:
        preset=_CLOSE_PRESETS[boss_id]
        if mode!='original' or logic!=13202 or any(result[k]!=preset[k]for k in('template_id','target_id','function_id')):
            raise ValueError('Close-spawn camera exact original identity mismatch')
        source=next((r for r in refs if r['path']==BLOOD_CLOTH_SOURCE),None)
        if source is None or source['sha256']!=BLOOD_CLOTH_SHA256:raise ValueError('Close-spawn camera original source changed')
        result['mode']='adapted';result['cue_id']+=':'+CLOSE_SPAWN_CAMERA
        result['guards']['prepared_handshake_required']=False
        result['guards']['native_near_zero_required']=True
        result['rawsrc']['adaptation']=dict(policy=CLOSE_SPAWN_CAMERA,source=copy.deepcopy(source),
            function_id=preset['function_id'],native_dof=list(preset['dof']),native_target=list(preset['target']),
            omitted_native_near=list(preset['omitted_near']),generic_event_dispatched=False,
            implementation='Guarded native original DOF/Target calls only;no Lua body or138D execution.')
        result['differences']=[x for x in result['differences']if not x.startswith('Exact original camera body/target selected;')]
        result['differences'].append('Offline close-spawn framing adaptation:retain exact original DOF/Target values but omit CameraNearOn;not playback of the original Lua body. Original birth steps and timing are unchanged.')
    return result
