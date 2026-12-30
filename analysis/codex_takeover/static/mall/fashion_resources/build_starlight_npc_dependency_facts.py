from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]

def main():
    source=HERE/'starlight_npc_birth_20261112.json';data=json.loads(source.read_bytes())
    original=HERE/'starlight_npc_20186049.original.xml'
    if hashlib.sha256(original.read_bytes()).hexdigest()!=data['row']['sha256']:raise ValueError('Original Starlight NPC quote changed')
    start=654132763
    with(ROOT/'analysis/server_build/out/tablebin_decomp.bin').open('rb')as f:f.seek(start);window=f.read(8388608)
    terms=(b'mNpcId="90003095"',b'AVATAR_NPC_Kong_0001',b'mNpcId="170040042"')
    result=dict(schema='original-starlight-npc-dependency-facts-20261112-v1',static_only=True,no_live_RPM=True,
        original_npc=data,sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in(source,original)},
        bounded_avatar_probe=dict(source='analysis/server_build/out/tablebin_decomp.bin',offset=start,length=len(window),
            sha256=hashlib.sha256(window).hexdigest(),anchor='existing proven avatar170040042 stream_offset658327067',
            hits=[dict(term=t.decode(),relative_offset=window.find(t))for t in terms]),
        born_actions=data['row']['functions']['BornEventFunc'],
        proved=[
            'Exact NPC20186049 original complete XML retained from stated262144-byte neighboring window, without fullTable.bin scan.',
            'Original NPC references avatar90003095 named AVATAR_NPC_Kong_0001, the same avatar reference used by source-declared panda carrier templates20186052/53/54.',
            'Original HP1000/1000, scaleXY/Z1, camp14, attitude3, genderMale, noncombat, exclusiveTRUE, exclusiveSummonFALSE, hidden name panel.',
            'BornEvent has exactly AddBuff(self,self,400866,persistTime0,stack1,byLevel0,reset1,dynamicNone). No additional skill or respawn operation exists in this XML.',
            'No mbCanDelete attribute is present in this XML; do not translate absence into explicit true/false.',
            'Buff400866 is absent from currently retained literal_skill_books.buff_material; its native behavior/functions remain an unmet appearance dependency.'],
        unresolved=[
            'The avatar90003095 actual NPCAvatarComposeConfig row was not found in the bounded8MiB known avatar table window; this is not proof of absence elsewhere.',
            'Do not substitute EntityConfigTable mEntityID90003095:that row names clothing T_WD_Tunic_1000 and is a different resource domain from the NPC avatar ID.',
            'Buff400866 original functions/categories/behavior and actual visual events have not been captured or recovered in this assignment.',
            'persistTime0 is the explicit original argument. Without Buff definition it does not establish no effect, infinite lifetime or entity TTL.',
            'Respawn21argument arg4=38 and other unnamed parameter units remain unproved; no parent or child entity cleanup policy inferred.'])
    p=HERE/'starlight_npc_dependency_facts_20261112.json'
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with p.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('流星初许NPC20186049原离线依赖\n\n'+'\n'.join(result['proved'])+'\n\n未决项\n'+'\n'.join(result['unresolved']))
    print(json.dumps(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()),ensure_ascii=False))

if __name__=='__main__':main()
