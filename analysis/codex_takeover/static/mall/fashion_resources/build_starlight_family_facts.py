from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]))
import literal_skill_books as books

def main():
    source=HERE/'2c0ffc0eb77f4df09ddf92e2c8b497b7_starlight_family_behaviors_v2.json'
    d=json.loads(source.read_bytes());c=d['conditions']
    if not d['capture_complete']or c['unknown_event_layouts']:raise ValueError('Complete Starlight inventory required')
    m=books.material();defs=[]
    for r in c['rows']:
        b=bytes.fromhex(r['raw_fullskill_hex']);original=m['rows'][r['skill']]
        cast_type=struct.unpack_from('<i',b,0x54)[0];length=struct.unpack_from('<f',b,0x5c)[0]
        if original['words'][21]!=cast_type or struct.pack('<I',original['words'][23])!=b[0x5c:0x60]:raise ValueError('Original source/current cast fields differ')
        r.update(cast_type=cast_type,cast_length_ms=length)
        defs.append({k:original[k]for k in('id','behaviorID','raw_sha256','functions')})
        for el in r['elements']:
            for gr in el['groups']:
                for st in gr['strikes']:
                    for cs in st['cases']:
                        for e in cs['events']:
                            if e['type']==24:
                                raw=bytes.fromhex(e['raw_hex']);e['mount_flags']={name:raw[off]for name,off in(
                                    ('pause_unit_ready',20),('pause_unit_ready_sync',21),('enable_skeleton',56),('revert',57),
                                    ('listen_interrupt',58),('deco_mesh',59),('set_to_misc_state',60),('idle_state_hide',61),
                                    ('combat_state_hide',62),('transport_state_hide',63),('hide_all_state_hide',64),('misc_state_hide',65),
                                    ('change_to_npc_state_hide',66),('clear_transparent',67),('attach_mount',68),('enable_when_frozen',69),('sync_owner_animation',70),('fur_has_self_shadow',71))}
    files=[source,books.CAPTURE,HERE/'starlight_switch_weapon_layout_20261112.json',HERE/'starlight_switch_weapon_layout_20261112.asm.txt']
    result=dict(schema='original-starlight-four-skill-family-facts-20261112-v1',capture_complete=True,read_only=True,
        session=d['session'],game=d['game'],owner=d['owner'],exe_sha256=d['exe_sha256'],
        metrics={k:d[k]for k in('bytes_read','rpm_calls','rpm_elapsed_seconds')},
        sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in files},skills=c['rows'],definitions=defs,
        conclusions=[
            'Root20200741 CT_INSTANT0/castLength0 has only usage1 EU_DEFAULT; no START/CHANT elements.',
            'Root sex-case animation duration: male18.70000076s, female21s, loli16.94999886s; actual original weapon/effect/Buff/key events retained.',
            'All three children20200790/91/92 explicitly have behaviorID0; no independent authored animation resource.',
            'Children CT_CHANT1/castLength6500/6500/2890ms are logical stages, not pure Buff operations.',
            'Every child LogicFunc calls RespawnMonsterByTarget with21args to template20186049, including unknown-unit arg4=38.',
            'The sex-gated root calls exactly one child with CastSkill(self,self,id,0,0).'],
        reconstruction_advice=[
            'Preserve one original root DEFAULT presentation. The Agua policy that emits only a child presentation would drop the complete Starlight action.',
            'Keep selected zero-behavior child as a logical dependency; no independent animation is justified by its behaviorID0.',
            'If scheduling its Logic at authored child castLength in offline mode, mark that as local scheduling policy, not observed original-server callback clock.',
            'Complete RespawnMonsterByTarget20186049 and its original birth/appearance dependencies before declaring this book usable; broad CastSkill admission alone is incomplete.',
            'Do not infer arg4=38 means seconds or entity TTL from the current unnamed21argument vector.'],
        boundaries=['Only fixed4skill family and explicit root behavior were read. No20186049 NPC/Born/avatar resources were read in this assignment.',
            'No native execution, process writes, restart, role/inventory reads or production changes.'])
    p=HERE/'starlight_family_facts_20261112.json'
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with p.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('流星初许固定四技能原资源事实\n\n'+'\n'.join(result['conclusions'])+'\n\n最小播放与逻辑链建议\n'+'\n'.join(result['reconstruction_advice'])+'\n\n边界\n'+'\n'.join(result['boundaries']))
    print(json.dumps(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),events=c['events'],metrics=result['metrics']),ensure_ascii=False))

if __name__=='__main__':main()
