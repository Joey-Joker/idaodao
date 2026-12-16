"""Retain bounded static fishing evidence and explicit end-to-end coverage gaps."""
from pathlib import Path
import contextlib,hashlib,io,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native

def main():
    ranges=[(0x1f78e00,0x1a9),(0x2f22af0,0x2f1),(0x1b23d10,0x16),(0x3781280,0x84),(0x2881f9c,0x112),
            (0x2881540,0x40),(0x3c901c0,0x24),(0x3c8f580,0x82),
            (0x392b2a0,0x1a0),(0x2476120,0x110),(0x196c09d,0x9d)]
    out=io.StringIO()
    with contextlib.redirect_stdout(out):
        for start,size in ranges:native.dis(start,size)
    target=HERE/'fishing_native_semantics.txt';target.write_text(out.getvalue(),encoding='utf-8')
    catalog=json.loads((HERE/'fishing_catalog.json').read_text(encoding='utf-8'))
    scan=json.loads((HERE/'fishing_region_sources.json').read_text(encoding='utf-8'))
    geometry=json.loads((HERE/'fishing_geometry_catalog.json').read_text(encoding='utf-8'))
    doc=dict(schema='original-fishing-coverage-audit',version=1,read_only=True,
             binary_sources=[dict(path=str(native.EXE_PATH),sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest()),
                             dict(path=str(native.DUMP_PATH),sha256=hashlib.sha256(native.DUMP).hexdigest())],
             native_evidence=dict(path=target.name,sha256=hashlib.sha256(target.read_bytes()).hexdigest(),ranges=[dict(va=hex(v),bytes=n)for v,n in ranges]),
             client_config=catalog['client_config'],float_npc_by_item=catalog['float_npc_by_item'],
             scope=[
                 dict(feature='ordinary request/response scalar protocol',status='implemented-pure',evidence='3C8FF60/3C902C0; fishing_codec_native.txt;9 requests; basic notices'),
                 dict(feature='casting/wait/bite/fetch visuals',status='original IDs recovered, parent scene/skill wiring pending',evidence=catalog['client_config_source']),
                 dict(feature='fish/group/refresh/price/appearance resources',status='retained original tables',evidence='fishing_catalog.json15 objects with source SHA; all91 groups join203 fish rows'),
                 dict(feature='fishing point geometry',status='implemented original XY geometry; current Jiangnan complete',evidence='Native2F22AF0 exact Data.server.root.sub.AreaCfg loader;46 maps13358 rows. Circle strict radius, rectangle inclusive half extents with original X=Height/Y=Width. Original341 refresh rows317 fully joined; remaining24map10052 lack AreaCfg. Current10011 all152 regionIDs/295instances exact joined. Plane and water are separate eligibility checks.'),
                 dict(feature='bait requirements',status='partial',evidence='FishGroupRefresh compiler_1897184: nFishBaitId0 means no bait;105 rows4024021,1 row4024025,235 omitted; no invented omitted-field default;12 show-condition Lua rows require evaluation.'),
                 dict(feature='rod requirements',status='partial',evidence='Original Lua Item4024004..8 float mapping, YuGan model; original equipment slot/eligibility not yet proven.'),
                 dict(feature='force/catch RNG/backup',status='not reconstructed',evidence='EndFetchPole sends exactly I32force, not success. Original maxTakeProb/decayRate/failTakeProb/backupGroup exist but no exact server formula/bonus order proven.'),
                 dict(feature='vitality costs',status='explicit source choice required',evidence='PerFish compiler explicitly calls success/failure vitality cost100/50 for fish1, but Basic has150/90; original precedence unknown. Quote never silently chooses.'),
                 dict(feature='fish item weight codec',status='implemented-pure',evidence='normal+14 iWeight→runtime+8C→tooltip; wire59..62 I32, count independent. fish_item_wire preserves other normal bytes; no subtype9.'),
                 dict(feature='atomic completion quote',status='implemented contract, missing authoritative rule dependencies',evidence='identity_fishing_quote requires region, conditions, inventory, server resolver and explicit cost policy; no production wiring/saves.'),
                 dict(feature='fish selling/dynamic market',status='request schema recovered only',evidence='6417Qnpc+i32container+i32position, native3C901C0/3C8F580. Prices/currency events original; exact adjustment/authority NPC rule pending.'),
                 dict(feature='cooperative fishing',status='codec partial',evidence='6407join,640Einvite,6410dismiss; no unproven multiplayer server grants.'),
                 dict(feature='fish race / Sumeru free fish',status='separate scopes, not ordinary fishing',evidence='6A41..6A48 FishRace;3586/3587 Sumeru. Do not route ordinary results there.')],
             quote_contract=dict(module='identity_fishing_quote.py',state_location="State.identity.activities['fishing']",required_session_fields=['phase','consumed','server_session','actor_id','map_id','region_id','refresh_id','fish_id','bite_at','pull_started_at','pull_deadline'],
                                 output=['after','vitality_cost','item_grants (with original weight)','reward_lilian','provenance'],
                                 constraints=['This is a pure transaction quote, not an original server probability implementation.','Caller must atomically persist activity+vitality+inventory and send notices only after success.','Use identity_fishing_regions actual AreaCfg membership, and require independent original plane/land/water eligibility.','Do not feed a client-supplied success boolean to resolve.','Bait consumption and rod eligibility remain parent authoritative dependencies.']))
    (HERE/'fishing_scope_matrix.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(native_ranges=len(ranges),scope_rows=len(doc['scope']),archives_checked=len(scan['archives'])),ensure_ascii=False))

if __name__=='__main__':main()
