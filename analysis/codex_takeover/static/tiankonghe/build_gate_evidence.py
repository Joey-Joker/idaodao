"""天地世相原条件提示及客户端占用状态的只读静态证据。"""
from pathlib import Path
import hashlib,json,mmap,sys

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import current_listen_static as native


def main():
    source=CORE.parents[1]/'analysis/server_build/out/tablebin_decomp.bin'
    extracted=[]
    with source.open('rb') as f:
        data=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
        for code,symbol,definition_offset,text_offset in (
            (25181,'ERR_SKILL_NotTianKong',0xeecb06,0x4f8619c6),
            (25137,'ERR_SKILL_NotShangWanMap',0xee96be,0x4f85fa70)):
            start=data.rfind(b'<mGameStrings',max(0,definition_offset-100),definition_offset+100)
            end=data.find(b'</mGameStrings>',start)+len(b'</mGameStrings>')
            definition=data[start:end]
            assert f'dwGameStringID="{code}"'.encode() in definition and symbol.encode() in definition
            start_text=data.rfind(b'<mItems',text_offset-100,text_offset+100)
            end_text=data.find(b'/>',start_text)+2
            translation=data[start_text:end_text]
            assert symbol.encode() in translation
            extracted.append(dict(code=code,symbol=symbol,definition_offset=hex(start),
                definition_xml=definition.decode('utf8'),definition_sha256=hashlib.sha256(definition).hexdigest(),
                translation_offset=hex(start_text),translation_xml=translation.decode('utf8'),
                translation_sha256=hashlib.sha256(translation).hexdigest()))
        data.close()
    ranges=[];assembly=[]
    for name,va,size in [('Current map suppresses ordinary weather while skybox active',0x27b616e,0x23),
                         ('Missing QS condition callback returns cell default byte',0x1b1e690,0x30)]:
        raw=native.rd(va,size)
        ranges.append(dict(name=name,va=hex(va),size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex()))
        assembly.append(name)
        assembly.extend(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str}' for i in native.MD.disasm(raw,va))
    terms=('CanUseTiankongHe','TianKongHeUse','ChangeDirection')
    negative=[]
    for path in (native.EXE_PATH,CORE.parents[1]/'XVersion/WuXia_Client_dx12Base.dll',CORE.parents[1]/'WuXia_Client_x64Base.dll'):
        raw=path.read_bytes()
        negative.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest(),
            exact_nul_terminated={term:{encoding:raw.find((term+'\0').encode(encoding)) for encoding in ('ascii','utf-16-le')} for term in terms}))
    with source.open('rb') as f:source_sha256=hashlib.file_digest(f,'sha256').hexdigest()
    result=dict(schema='tiankonghe-gate-static-evidence-v1',
        source=dict(path=str(source),size=source.stat().st_size,sha256=source_sha256,method='Exact retained table XML spans with per-span hashes'),
        errors=extracted,native_ranges=ranges,native_string_searches=negative,
        conclusions=dict(can_use='Original error 25181 explicitly rejects an existing world-aspect effect in the current map.',
            native_map_occupation='0x27B617C checks manager+0x1C != 0; 0x27B6188 compares manager+0x2C to current map; same-map occupation skips ordinary weather update.',
            map='Original error25137 requires an allowed world or island map; actual skill callbacks retain their exact map list.',
            direction='The six captured roots carry ChangeDirection(EventSource,276,0,1). The original QS operation implementation and conversion of276 were not located in these static files. Existing15F event36 accepts radians; do not claim276 radians or an original conversion without separate evidence.'),
        limits=['No process reads, writes, native invocation or UI actions.',
            'Error text and native manager establish same-map occupation semantics, not a complete original server scheduler.',
            'Absence of literal registrations is bounded to supplied files. Protected code and server-only implementations are not established.',
            'QS missing-callback default true is not evidence of a recovered CanUse predicate.'])
    output=HERE/'gate_static_evidence.json'
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    output.with_suffix('.asm.txt').write_text('\n'.join(assembly),encoding='utf8')
    print(json.dumps(dict(path=str(output),sha256=hashlib.sha256(output.read_bytes()).hexdigest(),errors=[e['translation_xml'] for e in extracted]),ensure_ascii=False))


if __name__=='__main__':main()
