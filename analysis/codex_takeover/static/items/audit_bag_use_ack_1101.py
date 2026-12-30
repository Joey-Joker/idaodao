"""Saved-code evidence only; no live process access or fabricated use ACK."""
from pathlib import Path
import contextlib,hashlib,io,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as s

buf=io.StringIO()
with contextlib.redirect_stdout(buf):
    for va,size in ((0x1d53f93,0x24),(0x1d3c1fb,0x20),(0x1d3c50e,0xa7),
                    (0x1d3c8f5,0x82),(0x1d3c020,0x14a),(0x1dfbd19,0xb6)):
        s.dis(va,size)
text=buf.getvalue();target=HERE/'bag_use_ack_native_1101.txt';target.write_text(text,encoding='utf8')
doc=dict(schema='original-installed-bag-use-ack-audit-v1',runtime_observed=False,
    source_code=str(s.DUMP_PATH),source_sha256=hashlib.sha256(s.DUMP).hexdigest(),
    evidence=str(target),evidence_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
    observations=[
        '3E81 registered1d53f93 ->handler1d3c1d0; zero error enters1d3c50e.',
        'Success action1 has equipment UI refresh. Success normal item queries resource and calls1dfbc90, whose retained body selects item audio paths.',
        'Action3 tail1d3c8f5..971 updates original item count-limit state from resource+1e0, which is0 on all captured bags.',
        '3E84 registered1d53fa7 ->handler1d3c020; handler matches native task bucket13, compares task+30 with templateID and calls vtable+8 withtrue.',
        'Retained3E84 handler does not directly mutate inventory quantities; authoritative inventory updates are separate3E82 packets.'
    ],unresolved=[
        'No exact original server installed-bag response capture was recovered.',
        'Cannot establish that the reconstructed right-click action3 completes all client use-wait tasks with3E81 alone.',
        'Need real UI test: install one bag, immediately use another ordinary item or install a second bag; inspect request arrival and UI wait state.'
    ],implementation='BagExpansion currently emits absolute6F5/3E82 plus3E81 only; no3E84 or item consumption is fabricated.',
    accepted_scope='Explicit container3 action1 drag transfers follow original inventory transaction route; right-click completion still needs live acceptance.')
HERE.joinpath('bag_use_ack_audit_1101.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps({'evidence':str(target),'right_click_wait_completion':'unverified_live_acceptance_required'},ensure_ascii=False))
