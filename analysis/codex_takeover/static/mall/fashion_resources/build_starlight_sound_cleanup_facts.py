from pathlib import Path
import contextlib,hashlib,io,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit_starlight_sound_cleanup as audit
s=audit.s

def main():
    ranges=(
        (0x1d53cd7,0x14,'162 registration'),(0x1d1b8c0,0x144,'162 receive'),
        (0x2f8dd3d,0x30,'Buff removal relay to actor virtual408'),(0x1a70790,0x21,'Unit Buff update'),
        (0x1a23f70,0xb2,'Buff add/remove mode switch'),(0x1a241d0,0xf2,'Actor Buff behavior dispatch'),
        (0x19ff3b0,0x34e,'Remove exact Buff behavior instance'),(0x19feb20,0x94,'Stop then delete controller list'),
        (0x19ffc80,0x142,'Clear all actor Buff behavior instances'),(0x19fc977,0x204,'Sound/Mood controller construction'),
        (0x19f7e20,0x93,'CBuffSoundBehavior destructor'),(0x19f8750,0x92,'Sound exit and forced stop'),
        (0x19f87f0,0xc4,'CBuffSoundMoodBehavior destructor'),(0x19f88c0,0x82,'Mood enter'),
        (0x19f8950,0x82,'Mood exit'),(0x19f3600,0x36,'Base Buff controller end dispatch'),
        (0xf415e0,0x159,'Original Fmod audio module construction and global'),
        (0xf4f4d0,0x9a,'AmStopSound'),(0xf4fd70,0x58,'AmKeyOff separate branch'),
        (0xf4f7c0,0x3c,'Audio module enable/disable mood forwarding'),
        (0xf6b760,0x80,'Mood activation list registration'),(0xf6bb80,0x11f,'Mood activation list removal'),
        (0x1d14ca1,0x11,'597 ordinary actor hide/leave dispatch'),(0x1a254d0,0x60,'ManNPC virtual410 conditional Buff cleanup'),
        (0x1d14bc7,0x11,'597 specialized actor branch cleanup, not generalized'))
    out=io.StringIO();spans=[]
    with contextlib.redirect_stdout(out):
        for va,n,purpose in ranges:
            print('PURPOSE',purpose);s.dis(va,n)
            raw=s.rd(va,n);spans.append(dict(va=hex(va),bytes=n,sha256=hashlib.sha256(raw).hexdigest(),purpose=purpose))
    prefix=HERE/'starlight_sound_cleanup_facts_20261112_v2';asm=prefix.with_suffix('.asm.txt')
    with asm.open('x',encoding='utf8')as f:f.write(out.getvalue())
    classes={}
    for name,td in(('CBuffSoundBehavior',0x64e9320),('CBuffSoundMoodBehavior',0x64e93b0),('ManNPC',0x64ea530)):
        rows=[r for r in audit.vtables(td)if struct.unpack_from('<I',bytes.fromhex(r['col_hex']),4)[0]==0]
        if len(rows)!=1:raise ValueError('Exact primary RTTI vtable required '+name)
        row=rows[0];vt=int(row['vtable_va'],16)
        row['selected_slots']={hex(off):hex(struct.unpack('<Q',s.rd(vt+off,8))[0])for off in((0,0x18,0x50,0x68)if name!='ManNPC'else(0x408,0x410))}
        classes[name]=row
    paths=[Path(__file__),Path(audit.__file__),s.EXE_PATH,s.DUMP_PATH,s.MAP_PATH,asm,
        HERE/'starlight_birth_buff400866_facts_20261112.json',HERE/'starlight_sound_mood_layout_20261112_v2.json']
    result=dict(schema='original-starlight-buff-sound-cleanup-native-v1',static_only=True,no_live_RPM=True,native_calls=False,process_writes=False,
        exe_sha256=hashlib.sha256(s.EXE_PATH.read_bytes()).hexdigest(),dump_sha256=hashlib.sha256(s.DUMP).hexdigest(),
        sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths},spans=spans,classes=classes,
        audio_module=dict(global_va='0x6920688',fmod_vtable='0x53fa4a0',slots={'0x78':'0xf4f4d0 AmStopSound','0x130':'0xf4fd70 AmKeyOff','0x1e0':'0xf4f7c0 EnableMood','0x1e8':'0xf4f7e0 DisableMood'}),
        cleanup_chain=['162 ->1d1b8c0 ->2f8dc00 ->actor virtual408. Original ManNPC primary vtable54b03c0+408 points directly to1a23f70;mainplayer has1a70790 wrapper. Then1a241d0 removal mode1 ->19ff3b0.',
            '19ff600..644 matches stored behavior instance, then19feb20 calls every controller virtual18 before deleting them via virtual0.',
            'Sound virtual18=19f87b0 invokes virtual68=19f8750; sound destructor19f7e20 independently stops any still-valid handle.',
            'The two actual400866 sounds have sound_type0. Both take AmStopSound virtual78,not AmKeyOff130. Each controller stores its own channel handle+38 and resets it to-1.',
            'Mood virtual18=19f3600 invokes virtual68=19f8950 only from active state2; destructor19f87f0 also invokes matching audio disable branch.',
            'Mood enter19f88c0 and exit19f8950 compare Buff actor RID to World+130 mainplayer RID;only equal/nonzero identity reaches global audio mood operations.',
            'Mood enter calls audio+1e0->f4f7c0->f6b760;exit/destructor call audio+1e8->f4f7e0->f6bb80,with mood ID from original resource+14 and r8=-1.',
            'f6bb80 r8=-1 clears the corresponding per-mood activation vector and removes active/pending mood entries. This is not proved per-Buff reference counting.',
            '597 ordinary ManNPC route invokes primary vtable410=1a254d0;that function conditionally clears actor+1470 via19ffc80. Other typed597 branches exist;do not generalize one branch.'],
        advice=['Send162 for the actual NPC RID/Buff400866/exact instance before597 for the NPC RID on the same ordered transport.',
            'Let original Buff controller teardown stop the two loop channels;do not issue global StopSound or manual music reset.',
            'Keep400866 on source-declared NPC20186049. Because it differs from mainplayer RID,the original Buff mood gate is expected to skip SM_DISABLE_MUSIC for this NPC.',
            'If the same resource were legitimately applied to mainplayer,it has paired original Enable/DisableMood callbacks;retain their ownership gate instead of synthesizing a global toggle.'],
        boundaries=['Static executable control-flow evidence,not observed auditory playback/cleanup acceptance.',
            '597 final actor destruction timing and all conditional actor-state branches were not exercised;162 first provides explicit exact-instance controller cleanup.',
            'The original audio manager supports a no-audio implementation selected at construction;this audit does not assert active Fmod/device state.',
            'No claim that400866 on its NPC actually disabled global background music merely because resource mSoundMoodID11 is named SM_DISABLE_MUSIC.'])
    with prefix.with_suffix('.json').open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with prefix.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('流星初许400866原循环声与Mood清理\n\n'+'\n'.join(result['cleanup_chain'])+'\n\n建议顺序\n'+'\n'.join(result['advice'])+'\n\n边界\n'+'\n'.join(result['boundaries']))
    print(json.dumps(dict(path=str(prefix.with_suffix('.json')),sha256=hashlib.sha256(prefix.with_suffix('.json').read_bytes()).hexdigest(),asm_sha256=hashlib.sha256(asm.read_bytes()).hexdigest())))

if __name__=='__main__':main()
