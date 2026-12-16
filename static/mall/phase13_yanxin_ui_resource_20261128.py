"""Record the bounded saved-inventory review; never open client packages."""
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix("")
OUTPUTS = [PREFIX.with_suffix(".json"), PREFIX.with_suffix(".md")]
if any(path.exists() for path in OUTPUTS):
    raise FileExistsError("Exclusive phase13 output exists; do not overwrite")

INPUTS = [
    ROOT / "static/xinfa/resource_inventory.json",
    ROOT / "static/xinfa/extract_resources.py",
    ROOT / "static/feature_resources/README.txt",
    ROOT / "static/feature_resources/sources.json",
    ROOT / "static/feature_resources/build_manifest.py",
    ROOT.parent / "INVENTORY_20261025.md",
    ROOT.parent / "vfs/build_inventory.py",
    ROOT.parent / "vfs/out/manifest.jsonl",
    ROOT.parent / "vfs/out/inventory_summary.json",
    ROOT.parent / "vfs/current_inventory_20261122/manifest.jsonl",
    ROOT.parent / "vfs/current_inventory_20261122/inventory_summary.json",
]
raw = {str(path.resolve()): path.read_bytes() for path in INPUTS}
identities = [
    dict(path=path, length=len(data), sha256=hashlib.sha256(data).hexdigest())
    for path, data in raw.items()
]
xinfa = json.loads(raw[str(INPUTS[0].resolve())].decode("utf-8-sig"))
features = json.loads(raw[str(INPUTS[3].resolve())].decode("utf-8-sig"))
pattern = re.compile(r"xinfa|tengxin|yanxin|chengwu|衍心", re.IGNORECASE)
manifests = []
for manifest_path, summary_path in [(INPUTS[7], INPUTS[8]), (INPUTS[9], INPUTS[10])]:
    lines = raw[str(manifest_path.resolve())].decode("utf-8-sig").splitlines()
    matches = []
    extensions = Counter()
    for number, line in enumerate(lines, 1):
        row = json.loads(line)
        extensions[row["name"].rsplit(".", 1)[-1].upper()] += 1
        if pattern.search(row["name"]):
            matches.append(dict(line=number, **row))
    names = sorted({row["name"] for row in matches})
    effect_names = [
        name for name in names
        if name.startswith("DATA\\SFX\\FXUP\\EFFECT\\RUNTIME\\")
    ]
    ui_names = [name for name in effect_names if "\\UI|UI_XINFA2_" in name]
    summary = json.loads(raw[str(summary_path.resolve())].decode("utf-8-sig"))
    manifests.append(dict(
        path=str(manifest_path.resolve()), record_count=len(lines),
        producer_reported_total=summary["total_entries"],
        extension_histogram=dict(extensions), query=pattern.pattern,
        matching_record_count=len(matches), unique_matching_name_count=len(names),
        ui_effect_name_count=len(ui_names),
        all_matching_names_under_sfx_effect_runtime=(len(effect_names) == len(names)),
        unique_matching_names=names, matches=matches,
        coverage="Saved name index only. Payloads and current VFS identity were not verified. Duplicate names at different offsets are preserved.",
    ))

drift = [
    entry["path"] for entry in identities
    if hashlib.sha256(Path(entry["path"]).read_bytes()).hexdigest() != entry["sha256"]
]
if drift:
    raise RuntimeError("Selected report input changed: " + repr(drift))

report = dict(
    task="phase13_yanxin_ui_resource_20261128",
    recorded_at=datetime.now().astimezone().isoformat(),
    result="no_attributed_yanxin_selection_ui_script_or_callback_entry_in_checked_inventories",
    conclusion_zh="已查清单没有提供可归属原衍心1/2/3/4选择的UI脚本、布局绑定或回调入口；新增直接边0。",
    scope=dict(
        max_exact_resource_payloads=3, resource_payloads_inspected=0,
        new_direct_edges=0, production_writes=0, old_test_writes=0,
        tests_executed=0, binary_or_sfc_reads=0, rea_mcp_calls=0,
        game_or_service_actions=0, sale_or_cost_or_pending_changes=0,
        agents_created_or_closed=0, native_fitting_lottery_written=False,
    ),
    xinfa_inventory=dict(
        path=str(INPUTS[0].resolve()), count=len(xinfa),
        entry_fields=sorted(set().union(*(entry.keys() for entry in xinfa))),
        all_named_resources_are_tables=all(
            entry["name"].lower().endswith("table") for entry in xinfa
        ),
        names=[entry["name"] for entry in xinfa],
        producer=str(INPUTS[1].resolve()),
        recorded_source="analysis/server_build/out/tablebin_decomp.bin",
        source_opened_or_extractor_executed=False,
        observation="Table-fragment metadata, without a UI layout, event binding, script member, or callback field. Producer source confirms table-only extraction.",
    ),
    feature_sources=dict(
        path=str(INPUTS[3].resolve()), count=len(features),
        labels=[entry["label"] for entry in features],
        observation="README and producer identify table fragments, not a client UI script/layout binding inventory.",
    ),
    manifests=manifests,
    evidence_interpretation=dict(
        confirmed="Both saved name indices expose seven UI_XINFA2 effect names and one other Xinfa effect name, with duplicate offsets retained.",
        not_established=[
            "The effect names belong to the original Yanxin scroll selection UI.",
            "Filename suffixes 1..7 encode selectable scroll counts 1/2/3/4.",
            "Any uninspected XML payload contains a callback or 0x456C sender reference.",
            "The indices exhaust all client UI resources or match current VFS bytes.",
        ],
        selection="No script/layout/callback-specific candidate qualified; no arbitrary effect payloads were extracted to fill the three-resource allowance.",
        limit="Negative finding covers these named saved inventories and bounded shallow path discovery only; not the entire client.",
    ),
    missing_minimum_authoritative_local_fact="同版已提取UI成员或清单条目，明确把衍心/腾心选卷控件关联到事件、回调符号或脚本成员。",
    next_direct_edge=None,
    specific_unchecked_local_path_with_established_yanxin_ui_attribution=None,
    stopped_at="No attributed UI script/layout entry. SFX name-index offsets alone do not justify an arbitrary payload or binary-caller chase.",
    path_discovery=dict(
        nonrecursive_only=True,
        checked=[
            "codex_takeover/static immediate names",
            "codex_takeover/static/xinfa immediate filenames",
            "codex_takeover/static/feature_resources immediate names; runtime_* children unopened",
            "codex_takeover immediate filtered filenames",
            "analysis immediate filtered filenames/directories",
            "analysis/server_build/out filtered immediate names",
            "analysis/vfs immediate names; vfs/out filtered immediate names",
            "analysis/vfs/current_inventory_20261122 immediate filenames",
            "analysis/sfc immediate names; no package/member content opened",
        ],
        navigation_only="Known parent PROGRESS.md queried for UI/resource-list pointers. Prior sender excerpts and transaction suites were not reopened.",
    ),
    commands=[
        "Get-Content -LiteralPath static/xinfa/resource_inventory.json",
        "Get-Content -LiteralPath static/xinfa/extract_resources.py",
        "Get-Content: static/feature_resources/README.txt, sources.json, build_manifest.py",
        "rg -n -i --max-count 35 'ui|lua|sfc|extract|解包|清单' ../INVENTORY_20261025.md",
        "Get-Content -LiteralPath ../vfs/build_inventory.py -TotalCount 170; not executed",
        "rg -n -i --max-count 60 'xinfa|tengxin|yanxin|chengwu|衍心' ../vfs/out/manifest.jsonl",
        "rg -n -i --max-count 60 'xinfa|tengxin|yanxin|chengwu|衍心' ../vfs/current_inventory_20261122/manifest.jsonl",
        "& 'E:/Python315/python.exe' -B static/mall/phase13_yanxin_ui_resource_20261128.py",
    ],
    selected_input_identities=identities, selected_input_drift=drift,
    validation_scope="Eleven selected metadata files during report generation only; not production or whole-workspace acceptance.",
    builder_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
)

old, current = manifests
markdown = [
    "# 第十三阶段：衍心选择UI资源入口核查", "",
    "结论：已查既有清单没有提供可归属原衍心1/2/3/4选择的UI脚本、布局绑定或回调入口。新增直接边0，精确资源正文核查0/3。", "",
    "## 当前确证", "",
    f"- static/xinfa/resource_inventory.json共{len(xinfa)}条，全部为表资源；字段仅name/offset/length/sha256/file。提取器源码确认输入是既有tablebin解压流，本轮未运行提取器或打开该流。",
    f"- static/feature_resources/sources.json共{len(features)}条表片段来源。README及构建源码没有提供衍心UI脚本/控件回调清单；未打开runtime_*子目录。",
    f"- analysis/vfs/out/manifest.jsonl共{old['record_count']}条；名称查询命中{old['matching_record_count']}条，去重{old['unique_matching_name_count']}个名称。",
    f"- analysis/vfs/current_inventory_20261122/manifest.jsonl共{current['record_count']}条；名称查询命中{current['matching_record_count']}条，去重{current['unique_matching_name_count']}个名称。日期来自目录名，不代表本轮验证了客户端包身份。",
    "- 命中均在DATA\\SFX\\FXUP\\EFFECT\\RUNTIME：7个UI|UI_XINFA2_1.XML至UI_XINFA2_7.XML，另1个QSM|YH_XINFA_KUOSANQUAN_01.XML。同名多偏移保留，未擅选生效版本。",
    f"- 当前清单扩展名统计为{current['extension_histogram']}；这是名称索引事实，不证明XML内部有无事件或脚本引用。", "",
    "## 本轮未建立的关系", "",
    "UI_XINFA2_1…7只有SFX路径名称命中，没有资源引用把它们连到衍心选卷控件。后缀数字不能作为1/2/3/4枚选择值。未为凑足三个目标抽取特效正文；不将未读内容判为绝无回调。", "",
    "仍缺的最小本地权威事实：同版已提取UI成员或清单条目，明确把衍心/腾心选卷控件关联到事件、回调符号或脚本成员。目前没有具备该归属证据、可作为下一直接边的具体未查路径。包偏移仅有名称索引身份，不构成该直接边。", "",
    "这只是上述清单的证据边界，不是整个客户端不存在该资源的结论。未宽扫SFC、二进制或仓库，不重读两份0x456C摘录，不重复事务测试。", "",
    "## 实际操作与核实", "",
    "执行了精确文件读取、非递归名称查询、两份既有manifest的有界rg名称查询及一次固定元数据报告生成。两份查询均未触及60条输出上限；完整命中行号、包名、偏移、长度和输入SHA256在同名前缀JSON中。", "",
    f"报告生成窗口复核{len(identities)}份固定元数据无漂移；不扩展为生产或全工作区验收。生产、旧测试、正式角色、成本和pending零写入；测试0、REA MCP调用0、游戏/服务操作0、智能体增关0。native_fitting_lottery.py未写。", "",
    "仅新增同名前缀.py、.json、.md。命令：E:/Python315/python.exe -B static/mall/phase13_yanxin_ui_resource_20261128.py。落盘读回由独立后续命令核实。",
]
OUTPUTS[0].write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
OUTPUTS[1].write_text("\n".join(markdown) + "\n", encoding="utf-8")
print(json.dumps(dict(
    outputs=[str(path) for path in OUTPUTS], xinfa_tables=len(xinfa),
    feature_source_count=len(features),
    manifests=[dict(records=entry["record_count"], matches=entry["matching_record_count"],
                    unique_names=entry["unique_matching_name_count"],
                    ui_effect_names=entry["ui_effect_name_count"]) for entry in manifests],
    exact_payloads=0, new_direct_edges=0, selected_input_drift=drift,
), ensure_ascii=False, indent=2))
