"""Retained binary/source evidence only. Never opens a live process."""
from pathlib import Path
import contextlib,hashlib,io,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n


def main():
    loc=HERE/'hunting_pet_table_175219187.xml'
    texts=dict(re.findall(r'<mItems key="([^"]+)" Value="([^"]*)"',loc.read_text(encoding='utf8')))
    errors=[]
    for index,rva in enumerate(struct.unpack('<44I',n.rd(0x1ef6e94,176))):
        address=n.IB+rva
        for ins in n.MD.disasm(n.rd(address,28),address):
            if ins.mnemonic=='jmp':break
            if ins.mnemonic=='lea'and ins.op_str.startswith('rdx, [rip'):
                symbol=n.string(ins.address+ins.size+ins.operands[1].mem.disp)
                if symbol and symbol.startswith('XYERR_PET_'):
                    errors.append(dict(code=-0x20f84+index,symbol=symbol,text=texts.get(symbol),case_va=hex(address)))
                    break
    (HERE/'pet_management_original_errors.json').write_text(json.dumps(dict(source='retained native1EF6A40 / jump-table1EF6E94',localization_sha256=hashlib.sha256(loc.read_bytes()).hexdigest(),rows=errors),ensure_ascii=False,indent=2),encoding='utf8')
    ranges=[('rename_ui_sender',0x2b78c80,0x197),('own_panel_lookup',0x2b7a710,0x77),
            ('release_confirmation',0x2b7b8a0,0x179),('release_sender',0x2b7ba20,0x63),
            ('rename_decoder',0x391e890,0x125),('rename_encoder',0x391e7e0,0xa1),
            ('request_union_decoder',0x399ef60,0x194),('response_union_encoder',0x39a0950,0x11c),
            ('response_union_decoder',0x39a0aa0,0x118),('pet_wrapper_decoder',0x39a39b0,0xa2),
            ('release_reply_and_notify',0x1ef6650,0x1d8),('rename_reply',0x1ef82e0,0x14d)]
    evidence=[];out=io.StringIO()
    for label,address,size in ranges:
        raw=n.rd(address,size)
        evidence.append(dict(label=label,va=hex(address),size=size,sha256=hashlib.sha256(raw).hexdigest()))
        with contextlib.redirect_stdout(out):print(label);n.dis(address,size)
    (HERE/'pet_management_audited_native.txt').write_text(out.getvalue(),encoding='utf8')
    def cases(table):return [hex(n.IB+x)for x in struct.unpack('<13I',n.rd(table,52))]
    sources=[]
    for path in (n.DUMP_PATH,n.MAP_PATH,loc,HERE/'hunting_pet_table_2326834306.xml',HERE/'hunting_pet_table_25500393.xml'):
        sources.append(dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    report=dict(schema='original-pet-management-audit-v1',read_only=True,sources=sources,native_ranges=evidence,
                request_union_decoder_cases=cases(0x399f0f4),reply_union_encoder_cases=cases(0x39a0a6c),reply_union_decoder_cases=cases(0x39a0bb8),
                tags=dict(delete_request=2,rename_request=5,delete_notify=5,full_info_sync_notify=13),
                wire=dict(rename='U8tag5,QWORDpetRID,BE32length-including-NUL,1..32bytes',delete='U8tag2,QWORDpetRID',
                          reply='I32error,U8tag2-or5,QWORDpetRID;no-empty-union-placeholder'),
                restrictions=dict(name_maximum_utf8_bytes=31,name_nonempty='UI2B78CD5 requires input length>0; native codec alone accepts NUL-only',
                                  same_name='UI2B78CE4 compares proposed text with cached record+10; equal is ignored',
                                  ownership='UI2B78CA5 requires petRID in owned panel cache; server must separately check owned state',
                                  release_life_state='both live release and dead burial are confirmed through same tag2; dead only changes confirmation text',
                                  rename_fee='unrecovered; no fee, wallet, currency or item field/check in audited sender',
                                  release_lock_or_breeding_protection='unrecovered; no such guard in audited panel command/confirmation/callback',
                                  follow_cleanup='1EF6650 removes owned cache and emits UI DEL only; no explicit scene cancellation; server must cancel actual following atomically'),
                native_execution=False,live_game_access=False)
    (HERE/'pet_management_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(ranges=len(evidence),errors=len(errors),schema=report['schema'])))


if __name__=='__main__':main()
