"""Retain adopted local fishing policy separately from original resource facts."""
from pathlib import Path
import contextlib,hashlib,io,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]));sys.path.insert(0,str(HERE.parent))
from identity_fishing_runtime import POLICY,LOCAL_BITE_GUARANTEE_SECONDS
import current_listen_static as n

def main():
    evidence=io.StringIO()
    with contextlib.redirect_stdout(evidence):
        for va,size in [(0x1a76e2f,0x9f),(0x153aff0,0xe6),(0x116ed90,0x116),(0x1b1eed0,0x69),(0x1a2d8d0,0xc2),(0x1d41042,0x97),(0x287c990,0xa0)]:n.dis(va,size)
    (HERE/'fishing_water_and_tool_native.txt').write_text(evidence.getvalue(),encoding='utf-8')
    paths=['fishing_catalog.json','fishing_geometry_catalog.json','fishing_geometry_native_verification.json','fishing_products_catalog.json','fishing_tools_catalog.json']
    report=dict(policy=POLICY,status='Pure runtime ready for parent atomic integration; no live calls/saves by this agent',
                sources=[dict(path=name,sha256=hashlib.sha256((HERE/name).read_bytes()).hexdigest())for name in paths],
                original_facts=['203 original fish products,91 original weighted groups,341 original refresh configurations.',
                    'Original FishTable max probabilities are integer50/65/70/75/95/100; fail5..50; decay1..3. These are not fractional0.8 or ten-thousandth values.',
                    'Original FishingBiteTable3 water-type curves are identical for elapsed1..25 and reach95, not100.',
                    'FishBasic.nBiteDelaySec=10, original Lua FishingWaitTime=25; both named seconds.',
                    'Current Jiangnan152 groups/295 original area instances match exact native raw values and all group plane0.',
                    'Container7 maps native slot=position+887; instrument3→890,rod4→891,bait6→893.',
                    'Original rod/bait equipment comes from world2B0 IdentityEquip; durability0 is valid.',
                    'Binding:188 fish products GET2→acquire flags1,15 NONE0→flags0. Original fish weight field is normal+14, independent subtype.'],
                adopted_local_rules=dict(
                    eligibility='Original target XY area geometry and native plane metadata plus original cast range1450 are an offline fishing-zone qualification proxy. Water raycast is NOT restored or claimed.',
                    time='Earliest attempt at original Basic delay10 elapsed seconds. At elapsed10..24 use original equal bite curve plus original refresh bite bonus. Explicit LOCAL guarantee at25 seconds.',
                    last_second_guarantee=LOCAL_BITE_GUARANTEE_SECONDS,
                    probability='Inside original force interval: maxTakeProb-abs(force-standard)*decayRate; outside use failTakeProb; add original bait+refresh bonuses and clamp0..100. This exact decay/bonus ordering is local reconstruction.',
                    failure_reward='Use original nBackupFishGroup and original weights/weight bounds. No arbitrary template or client-selected reward.',
                    cost='Selected challenge fish original succ/fail cost once at finish. Basic costs are not additionally charged. Start checks max(succ,fail) but no debit. Finish balance failure grants nothing and atomic commit must roll back all changes.',
                    bait='Only original equipped required bait allowed. No per-catch bait consumption or rod wear invented. Omitted nFishBaitId interpreted locally as no explicit required bait.',
                    rng='All fish/weight/success tickets preselected by server at start and persisted. No success/weight/fish fields accepted from client.',
                    lifecycle='6401 only after bite;6403 only after pull start and before original PullTime deadline. One completion; map/scene/tool change cancels; no offline auto-reward; clock rollback rejected.',
                    receipts='Receipt operation/token MUST include persisted server_session nonce per round; otherwise identical reserve0 requests collide across rounds.'),
                native_water_query=dict(source='fishing_water_and_tool_native.txt',
                    chain='1A76E41 checks skill flagAB;target ManPlayer+3A84/+3A88/+3A8C→FishingMgr+24FC;1A76EB1 calls153AFF0(provider67EF350,floatXY*)→116ED90(engine67EF0A0+6B8,XY,provider+2B8)→writes returned Z+24F8;visual float NPC uses+24F0XYZ.',
                    limitation='153AFF0 updates provider cache+2B8. No native query is called here; pure RPM alone cannot evaluate that function or certify water at a new XY.',
                    actor_in_water='Lua IsInWater→1B1EED0→1A2D8D0 reads actor statebit18 or fields+163E/+3674 and possible mount+3674; separate from new XY water query.'),
                integration=dict(activity_path="identity.activities['fishing']",module='identity_fishing_runtime.py',
                    required='Coordinator supplies trusted original context/equipment/condition verification, current vitality, randbelow and fresh32hex nonce; atomically commit after+vitality_cost+item_grants(weight/binding)+practice+scoped receipt before response.',
                    out_of_scope=['Fish race','Cooperative fishing','Dynamic market selling','Native arbitrary-XY water collision']))
    (HERE/'fishing_runtime_policy.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(POLICY)
if __name__=='__main__':main()
