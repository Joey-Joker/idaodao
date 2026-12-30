"""Retain fixed Agua source chain and exact native cast-phase evidence."""
from pathlib import Path
import contextlib,hashlib,io,json,struct,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sys.path.insert(0,str(ROOT/'analysis/codex_takeover'))
sys.path.insert(0,str(ROOT/'analysis/codex_takeover/static'))
import literal_skill_books as books
import current_listen_static as native

def main():
    prefix=HERE/'agua_static_facts_20261112'
    paths=[Path(__file__),Path(native.__file__),native.EXE_PATH,native.DUMP_PATH,native.MAP_PATH,
        books.CAPTURE,books.TEMP_SKILL_CAPTURE,books.BUFF_CAPTURE,books.TEMP_BUFF_CAPTURE,
        ROOT/'analysis/codex_takeover/static/protocol/skill_resource_reflection_full.txt']
    ranges=((0x49eaa9a,0x6f),(0x49ead5e,0xc4),(0x3718643,0x57),
        (0x371a6a0,0x13e),(0x371a912,0x34),(0x3718e51,0x6b),(0x370c48a,0xa0))
    out=io.StringIO()
    with contextlib.redirect_stdout(out):
        for va,n in ranges:native.dis(va,n)
        for va,n in((0x37189e4,8),(0x37196bc,11),(0x371acf4,11)):
            print('TABLE',hex(va),native.rd(va,n*4).hex(),[hex(0x400000+x)for x in struct.unpack('<'+str(n)+'I',native.rd(va,n*4))])
        print('castLength_divisor',hex(0x582fd98),native.rd(0x582fd98,4).hex(),struct.unpack('<f',native.rd(0x582fd98,4))[0])
    asm=prefix.with_suffix('.asm.txt')
    with asm.open('x',encoding='utf8')as f:f.write(out.getvalue())
    paths.append(asm)
    m=books.material();rows=m['rows'];buff=books.buff_material()[401060]
    chosen=[{k:r[k]for k in('id','behaviorID','words','raw_hex','raw_sha256','functions')}
        for r in(rows[i]for i in(20200948,20200954,20200955,20200956,20200949))]
    for r in chosen:r.update(cast_type=r['words'][21],cast_length=struct.unpack('<f',struct.pack('<I',r['words'][23]))[0])
    facts=dict(schema='original-agua-static-cast-source-facts-v1',static_only=True,
        exe_sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),
        dump_sha256=hashlib.sha256(native.DUMP).hexdigest(),
        sources={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths},
        skills=chosen,buff={k:buff[k]for k in('id','behavior','param','raw_hex','raw_sha256','functions')},
        original_enums={'0':'CT_INSTANT','1':'CT_CHANT','2':'CT_POSTPONE'},
        native_facts=[
            '49eaabb:CT_CHANT registered with numeric1; CT_POSTPONE numeric2 at49eaae2.',
            '49ead9f:+5c reflection m_fCastLength; original child bytes decode male1500, female/loli1900.',
            '37189e4[1]->3718660:CT_CHANT playback tests descriptor mask0x5da.',
            '371a72f/735:wire3 becomes descriptor3; 3&0x5da is nonzero.',
            '371a753:wire0x21 becomes descriptor0x801; 0x801&0x5da is zero; POSTPONE alternate wire is unsuitable.',
            '3718e8b/91:wire3 selects presentation usage0x20|2 (EU_START|EU_CHANT).',
            '3718e9d:wire0x100 selects usage1 (EU_DEFAULT).',
            '371a924/935/93a:when wire&0x22 and duration absent, FullSkill+5c is divided by1000.0 into native presentation duration.',
            'Root LogicFunc explicitly casts one sex child; each child LogicFunc adds401060 for600000ms.',
            'Root and all three sex children use the same behavior20200948.',
            'Temporary20200949 has no LogicFunc operations;401060 SkillOutFunc does not destruct on20200949.'],
        boundaries=[
            'No currently running official owned session was available at capture preparation; no live behavior objects read.',
            'Original behavior event usage inventory for20200948/20200949/401060 remains unobserved.',
            'Native presentation duration is proved; no original server callback execution-clock trace was captured.',
            'Do not infer animation durations, cleanup of401060, or extra parent DEFAULT from matching behavior IDs.'])
    with prefix.with_suffix('.json').open('x',encoding='utf8')as f:json.dump(facts,f,ensure_ascii=False,indent=2)
    with prefix.with_suffix('.txt').open('x',encoding='utf8')as f:
        f.write('阿瓜原资源与施放阶段（固定静态证据，无生产修改）\n\n')
        f.write('\n'.join(facts['native_facts'])+'\n\n证据边界\n'+'\n'.join(facts['boundaries'])+'\n')
    print(json.dumps(dict(path=str(prefix.with_suffix('.json')),asm_sha256=hashlib.sha256(asm.read_bytes()).hexdigest()),ensure_ascii=False))

if __name__=='__main__':main()
