"""Read only saved native code/PE to retain original Buff predicate evidence."""
from pathlib import Path
from collections import Counter
import contextlib
import hashlib
import json
import re
import struct
import sys

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE / 'static'))
import current_listen_static as native


def main():
    globals_ = {0x6896ac0, 0x6896ac8, 0x6896ad0, 0x6896ad8,
                0x6896ae0, 0x6896ae8, 0x6896af0, 0x6896af8,
                0x6896b00, 0x6896b08, 0x6896b10, 0x6896bf8,
                0x6896aa8, 0x68967f8, 0x6896a80, 0x6896a88,
                0x6896a90, 0x6896a98}
    anchors = []
    for region in native.MAP['regions']:
        raw = native.DUMP[region['off']:region['off']+region['size']]
        for match in re.finditer(rb'\x48\x89\x05....', raw, re.S):
            va = region['va']+match.start()
            target = va+7+struct.unpack('<i', match.group()[3:])[0]
            if target not in globals_: continue
            prior = native.rd(va-30, 30)
            for ref in re.finditer(rb'\x48\x8d\x15....', prior, re.S):
                lea = va-30+ref.start()
                string_va = lea+7+struct.unpack('<i', ref.group()[3:])[0]
                string_bytes = native.rd(string_va, 40).split(b'\0')[0]
                code = native.rd(lea, va+7-lea)
                anchors.append(dict(global_va=hex(target), write_va=hex(va), lea_va=hex(lea),
                    string_va=hex(string_va), token=string_bytes.decode('ascii'),
                    bytes=code.hex(), sha256=hashlib.sha256(code).hexdigest()))
    spans = [(0x1b1eaa0, 0x42a), (0x1b1b760, 0x36), (0x2cba120, 0x8d), (0x1b1dce0, 0xd8)]
    result = dict(schema='saved-native-buff-predicate-stack-source-proof-v1', read_only=True,
        live_process_operations=False, saved_text_sha256=hashlib.sha256(native.DUMP).hexdigest(),
        current_exe_sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),
        guards=[dict(va=hex(va), size=size, bytes=native.rd(va,size).hex(),
                     sha256=hashlib.sha256(native.rd(va,size)).hexdigest()) for va,size in spans],
        token_initializers=anchors,
        facts=[
            '1B1ECA9 reads each actor Buff record+15 as u16;1B1ECAD/setge requires >=atoi(argument4).',
            '1B1ED26 reads each record sourceRID+4. SourceSelf compares it with the examined actor RID;Other uses != that RID;EventSource resolves the current event source RID.',
            '1B1B760 accepts Category and Category1..4 as the same selector class;2CBA120 checks four fixed categories and the captured extra int32 array.',
            '1B1EDB3 loads record+A0 as double and multiplies1000 before signed truncation;1B1EE01 substitutesINT_MAX for zero record+11 flag. The business meaning of those fields is not established here.',
            'Original comparators =,<,>,<=,>= are tied to their startup interned tokens and signed comparison helper1B1DCE0.',
            'The saved predicate checks at least9 arguments and consumes through argument8;the common tenth True operand is not read by this saved consumer. Its server meaning is unknown.',
        ],
        multiplier=dict(va='0x582f748', bytes=native.rd(0x582f748,8).hex(), value=struct.unpack('<d',native.rd(0x582f748,8))[0]),
        limits=['Saved client machine code only;not authoritative original server reconstruction or live native memory validation.',
                'Owned ledger expiry can replace the unresolved numeric tail only under an explicitly named offline policy.',
                'No DelBuffLayer native operation consumer was found in this bounded predicate investigation;its argument roles remain separate.'])
    # Preserve the bounded negative and operand inventory rather than imply
    # that the existing operation names prove their unobserved CPU behavior.
    sys.path.insert(0,str(CORE))
    from native_knack_semantics import resources as knack_resources
    rows=[];operand_sources={}
    for i in range(1,7):
        path=CORE/'static/combat'/f'65b19ffb1e734b85860f414ad20e25c2_entry_conditions_batch{i}.json'
        raw=path.read_bytes();operand_sources[str(path.relative_to(CORE))]=hashlib.sha256(raw).hexdigest()
        rows.extend(json.loads(raw)['conditions']['rows'])
    path=CORE/'static/combat/shared_buff_resources.json';raw=path.read_bytes()
    operand_sources[str(path.relative_to(CORE))]=hashlib.sha256(raw).hexdigest()
    shared=json.loads(raw);rows.extend(shared['definitions'].values())
    rows.extend(dict(id=int(did),functions=tail['functions'])for did,tail in knack_resources()['tails'].items())
    counts=Counter();deletions=[]
    for row in rows:
        for name,function in row.get('functions',{}).items():
            for frame in function.get('frames',[]):
                for operation in frame['operations']:
                    values=[a['value']for a in operation['arguments']]
                    if operation['operation_name']=='AddBuff':counts[tuple(values[4:])]+=1
                    if operation['operation_name']=='DelBuffLayer':deletions.append(dict(skill=row['id'],callback=name,arguments=values))
    exe_raw=native.EXE_PATH.read_bytes()
    result['layer_write_delete_boundary']=dict(
        operand_sources=operand_sources,
        addbuff_tails=[dict(arguments_from_index4=list(key),count=count)for key,count in counts.items()],
        delbufflayer_calls=deletions,buff125105_definition_captured='125105'in shared['definitions'],
        operation_literal_search=[dict(name=term,exe_ascii_count=exe_raw.count(term.encode()),saved_text_ascii_count=native.DUMP.count(term.encode()),
            exe_utf16_count=exe_raw.count(term.encode('utf-16le')))for term in ('DelBuffLayer','AddBuff','ClearBuff','ChangeSkillBehavior')],
        addbuff_ascii_contexts=[m.group().decode('ascii')for m in re.finditer(rb'[ -~]{4,}',exe_raw)if b'AddBuff'in m.group()],
        conclusion='AddBuff argument4 layer semantics and DelBuffLayer argument1/Stack operands are not decoded by this saved-client evidence. Current161 encoder literal layer1 is separate proof, not proof of server stacking.')
    out = CORE/'static/skill_semantics'
    (out/'native_buff_predicate_proof.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    with (out/'native_buff_predicate_proof.txt').open('w',encoding='utf8') as stream, contextlib.redirect_stdout(stream):
        for va,size in spans: native.dis(va,size)
        for a in anchors:
            print('\nTOKEN',a['token'],a['global_va']);native.dis(int(a['lea_va'],16),len(bytes.fromhex(a['bytes'])))
    print(json.dumps(dict(guards=len(result['guards']),anchors=len(anchors),multiplier=result['multiplier']['value'])))
    return result


if __name__=='__main__': main()
