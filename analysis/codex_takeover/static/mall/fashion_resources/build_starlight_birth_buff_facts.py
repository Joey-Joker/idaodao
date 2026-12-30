from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent

def main():
    capture=HERE/'2830d32db78b4424b14c180a16ee95bb_starlight_birth_buff400866_v2.json'
    d=json.loads(capture.read_bytes());c=d['conditions']
    if not d['capture_complete']or c['behaviors']['unknown_event_layouts']:raise ValueError('Complete400866 capture required')
    rows=[r for part in c['definitions']['parts']for r in part['rows']]
    if len(rows)!=1 or rows[0]['id']!=400866:raise ValueError('Fixed400866 only')
    row=rows[0]
    if any(fn['frames']for fn in row['functions'].values()):raise ValueError('Original400866 null function contract changed')
    paths=[capture,HERE/'starlight_npc_birth_20261112.json',HERE/'starlight_npc_20186049.original.xml',
        HERE/'starlight_sound_mood_layout_20261112_v2.json',HERE/'starlight_sound_mood_layout_20261112_v2.asm.txt']
    result=dict(schema='original-starlight-birth-buff400866-facts-20261112-v1',capture_complete=True,read_only=True,
        session=d['session'],game=d['game'],owner=d['owner'],exe_sha256=d['exe_sha256'],
        metrics={k:d[k]for k in('bytes_read','rpm_calls','rpm_elapsed_seconds','max_rpm_bytes','max_rpm_seconds')},
        sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in paths},definition=row,
        categories=c['categories']['rows'],behaviors=c['behaviors']['rows'],function_references=c['function_references'],
        conclusions=[
            'Original NPC20186049 Born adds400866 to itself, persistTime0/stack1/byLevel0/reset1/dynamicNone.',
            'Buff400866 group400866/behavior400866/param0/level1/maxStack1;show/debuff/removable/highlight flags0.',
            'All9original QS functions are null with no frames. No new skill/Buff/template ID is referenced by any function.',
            'Fixed categories[0,0,0,0],extra category vector empty;allCategories[0].',
            'Behavior has one sex0/all-size case: first/third empty, second exactly Effect13+Sound11+Sound11+SoundMood12.',
            'Effect13 original584bytes has fxName wz_stare_01, fxRelativeName None, leftTime0, enabled1. No m_fTime duration field exists.',
            'Sound11 original80bytes has loop1/useKeyOff0/duration0/leftTime0;paths PC/suit/LiuXingYu_SFX and PC/suit/LiuXingYu_Music.',
            'SoundMood12 original28bytes has mSoundMoodID11,mSoundMoodEnable1. Exact original reflection registers11 as SM_DISABLE_MUSIC.',
            'The original storm/music presentation is on the spawned NPC400866, separate from root20200741 DEFAULT animation.'],
        boundaries=[
            'This is static resource capture, not visual/audio playback acceptance; the user was testing another fashion during this passive read.',
            'No native calls, process writes, resource loading, client restart, input or production edits performed.',
            'Zero source persistTime/behavior duration is retained literally. It does not prove entity TTL or Respawn21arg4=38 units.',
            'Respawn21parameter naming/position/lifetime contract remains unresolved;do not collapse spawned-NPC presentation onto the player.'])
    p=HERE/'starlight_birth_buff400866_facts_20261112.json'
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with p.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('流星初许NPC出生Buff400866原资源\n\n'+'\n'.join(result['conclusions'])+'\n\n边界\n'+'\n'.join(result['boundaries']))
    print(json.dumps(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()),ensure_ascii=False))

if __name__=='__main__':main()
