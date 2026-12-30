"""定点比较四个经典职业122父任务的原目标参数和原子顺序。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT / "static/story_classic_four_reward_source_audit.json"
SCHOOLS = ROOT / "static/story_school_openings.json"
OUTPUT = ROOT / "static/story_classic_four_objective_source_audit.json"


def build_audit():
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw)
    catalog_raw = SCHOOLS.read_bytes()
    schools = json.loads(catalog_raw)
    rows, findings = [], []
    with (ROOT.parent / "server_build/out/tablebin_decomp.bin").open("rb") as stream:
        for source in prior["quests"]:
            qid = source["quest"]
            stream.seek(source["offset"])
            raw = stream.read(source["end_offset"] - source["offset"])
            assert hashlib.sha256(raw).hexdigest() == source["sha256"], qid
            node = ET.fromstring(raw.replace(b"[XlsProp]", b"XlsProp"))
            assert int(node.attrib["dwQuestID"]) == qid, qid
            expected = [dict(index=int(t.attrib["requestIndex"]), kind=t.attrib["enumGoal"],
                             target=int(t.attrib["dwGoalParam1"]), second=int(t.attrib["nGoalParam2"]))
                        for t in node.findall("./request/request")]
            children = [int(c.attrib["nID"]) for c in node.findall("./vecQiaoduan/vecQiaoduan")]
            child_requests = [dict(quest=int(c.attrib["nID"]),
                                   request_indices=[int(i.attrib["v"]) for i in c.findall("./vecRequestIndex/vecRequestIndex")])
                              for c in node.findall("./vecQiaoduan/vecQiaoduan")]
            stages = schools[str(source["career"])]["stages"]
            current = stages[str(qid)]
            actual = [dict((key, t[key]) for key in ("index", "kind", "target", "second"))
                      for stage in (*current["children"], qid) for t in stages[str(stage)]["targets"]]
            expected.sort(key=lambda t: t["index"])
            actual.sort(key=lambda t: t["index"])
            delta = []
            if expected != actual:
                delta.append(dict(field="request_parameters", source=expected, current=actual))
            if children != current["children"]:
                delta.append(dict(field="child_order", source=children, current=current["children"]))
            row = {key: source[key] for key in ("career", "quest", "name", "offset", "end_offset", "sha256")}
            row.update(source_targets=expected, current_targets=actual, source_children=children,
                       source_child_requests=child_requests, current_children=current["children"], differences=delta)
            rows.append(row)
            if delta:
                findings.append(dict(quest=qid, career=source["career"], differences=delta))
    return dict(schema="story-classic-four-objective-source-audit-v1",
                source=dict(prior=str(PRIOR.relative_to(ROOT)),
                            prior_sha256=hashlib.sha256(prior_raw).hexdigest(),
                            read_rows=len(rows), read_bytes=sum(r["end_offset"]-r["offset"] for r in rows)),
                catalog=dict(file=str(SCHOOLS.relative_to(ROOT)), sha256=hashlib.sha256(catalog_raw).hexdigest()),
                summary=dict(parents=len(rows), requests=sum(len(r["source_targets"]) for r in rows),
                             children=sum(len(r["source_children"]) for r in rows),
                             careers=dict(Counter(r["career"] for r in rows)),
                             parameter_mismatches=sum(d["field"] == "request_parameters" for r in findings for d in r["differences"]),
                             child_route_mismatches=sum(d["field"] == "child_order" for r in findings for d in r["differences"]),
                             differing_parents=[r["quest"] for r in findings]),
                parents=rows, findings=findings,
                boundary="只比较原request index/kind/param1/param2和vecQiaoduan顺序；不推定导航位置为成功区域，不证明事件内部成功或实机全链。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    audit = build_audit()
    if args.write:
        OUTPUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(dict(summary=audit["summary"], findings=audit["findings"]), ensure_ascii=False, indent=2))
    raise SystemExit(bool(audit["findings"]))
