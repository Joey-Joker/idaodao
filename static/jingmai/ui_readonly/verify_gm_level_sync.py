"""Read-only offline CPU audit: original 551 level response and consumers."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'mall'))
sys.path.insert(0,str(HERE.parent))
sys.path.insert(0,str(HERE.parents[2]))
from emulate_empty_actor import CPU,OUTPUT
from select_codec import select
import current_listen_static as native
from gm_level_protocol import level_body,build_level_sync

def decoded(cpu,offset=0):
    return [cpu.read(OUTPUT+offset+o,n) for o,n in [(0,4),(4,8),(12,4),(16,4),(20,8),(28,8),(36,8)]]

def main():
    assert select(0x551)==(0x3c32820,0x3acf040)
    actor=0x10000034fa033
    cases=[]
    for target in range(1,201):
        now=130
        data=level_body(actor,target,now,left_exp=123,next_level_exp=456,max_exp=789)
        assert build_level_sync(actor,target,now,left_exp=123,next_level_exp=456,max_exp=789)[12:]==data
        c=CPU(data);r,k=c.run(0x3acf040)
        assert (r,k)==(0,44) and decoded(c)==[0,actor,target,now,123,456,789]
        wrapper=CPU(struct.pack('>I',0x551)+data);wr,wk=wrapper.run(0x3c3c6f0)
        assert (wr,wk)==(0,48) and decoded(wrapper,4)==[0,actor,target,now,123,456,789]
        cases.append(dict(target=target,result=r,cursor=k,wrapper_result=wr,wrapper_cursor=wk))
    data=level_body(actor,1,200,left_exp=2**64-1,next_level_exp=2**63+19,max_exp=0)
    c=CPU(data);r,k=c.run(0x3acf040)
    assert (r,k)==(0,44) and decoded(c)==[0,actor,1,200,2**64-1,2**63+19,0]
    rejected=0
    for n in range(44):
        bad=CPU(data[:n]);error,_=bad.run(0x3acf040)
        assert error!=0;rejected+=1
    invalid=0
    valid=dict(actor_id=actor,target_level=130,now_level=129,
               left_exp=0,next_level_exp=456,max_exp=789)
    for field,values in {
        'actor_id':[0,-1,2**64,True,'33'],
        'target_level':[0,201,True,1.0],
        'now_level':[0,201,False,1.0],
        'left_exp':[-1,2**64,True,0.0],
        'next_level_exp':[-1,2**64,False,0.0],
        'max_exp':[-1,2**64,True,0.0],
    }.items():
        for value in values:
            args=dict(valid);args[field]=value
            try:level_body(**args)
            except ValueError:invalid+=1
            else:raise AssertionError((field,value))
    for field in ('left_exp','next_level_exp','max_exp'):
        args=dict(valid);del args[field]
        try:level_body(**args)
        except TypeError:invalid+=1
        else:raise AssertionError('XP argument is not mandatory: '+field)
    doc=dict(scope='Offline original instruction interpretation and static consumer audit; no target process calls or save mutation',
      dump_sha256=hashlib.sha256(native.DUMP).hexdigest(),opcode='0x551',name='SCENE_MSGID_LEVELUP_RSP',
      decoder='0x3ACF040',selector_call='0x3C32820',wrapper='0x3C3C6F0',body_length=44,
      fields=[['iRet','BE i32'],['ullActor_id','BE u64'],['iTarget_level','BE i32'],['iNow_level','BE i32'],['ullLeft_exp','BE u64'],['ullNext_level_exp','BE u64'],['ullMax_exp','BE u64']],
      consumer_chain=['551 registration1D5406F→1D19700','Category1 lookup1D19732; null exits','Visual lookup1D1976D; if present1D19780→1A23AD0(iTarget_level)','1A23B26→2F92400 no increase/equality guard','2F924B5..C0 storesencoded(target−37) atBasic+100 and incrementsrevision','1A23B4B emitsplayer.level.change and1D19AB6 emitsOnGrowLevel'],
      da3_comparison=dict(opcode='DA3',basic_selector=1,leaf='3ADBAD0',level_output_offset='0x59',consumer='1D164AA→2F92400',
       record_fields=['actor:u64','name:NULstring','actor_base_model:48bytes','career:u8','level:u8','origin_career:u8','second_career:u8','fake_name:NULstring','family_rid:u64'],
       note='This is a whole identity/model update, not a level-only selector; do not fabricate unrelated values for a GM level change.'),
      constraints=['Only own current actor; Category1 and live visual must exist. Without visual551 updates XP fields but notBasic level.',
       'Original response does real level writes on decreases too; client also runs level-up UI/growth notifications, so it is not only a toast.',
       'Do not send552 fake player request. The GM server owns persistence/profile/powers and sends authoritative551 after commit.',
       'Supply real/local-policy XP fields. The builder does not invent or derive savedXP.',
       'After writing target, send original1D79 condition1 refresh after initialized1D6B; level setter prewrite qualification is upgrade-only and otherwise sees old level.',
       'Client level notification does not calculate server fight/primary/powers/skills. Root must project recomposed original level profile and current equipment/cultivation once.'],
      tests=dict(all_levels=cases,wide_u64_fixture=True,truncated_rejected=rejected,invalid_builder_inputs_rejected=invalid))
    (HERE/'gm_level_sync_cpu_validation.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print(f'551 leaf+Scene wrapper: levels 1..200, downgrade and wide XP pass; {rejected} truncated bodies and {invalid} invalid builder inputs rejected')
if __name__=='__main__':main()
