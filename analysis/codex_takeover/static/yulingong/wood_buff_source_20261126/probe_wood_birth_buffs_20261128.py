"""沿已核验字段序解析震木出生 Buff，保留其原始行为及表达式。"""
import hashlib
import json
from pathlib import Path

from probe_wood_buff_schema_reuse_20261128 import BuffReader

HERE = Path(__file__).resolve().parent
TARGETS = (764003, 764005, 764009, 764010, 764011, 764014,
           764022, 764023, 764025, 764026, 764036, 769358)


def main():
    schema_path = HERE / "wood_buff_schema_reuse_20261128.json"
    evidence_path = HERE / "wood_buff_source_evidence.json"
    plain_path = HERE / "BuffLogical_YLG_S4.decrypted.bin"
    schema_raw = schema_path.read_bytes()
    evidence_raw = evidence_path.read_bytes()
    plain = plain_path.read_bytes()
    schema = json.loads(schema_raw)
    evidence = json.loads(evidence_raw)
    assert hashlib.sha256(plain).hexdigest() == evidence["decrypted"]["sha256"]
    assert hashlib.sha256(evidence_raw).hexdigest() == schema["inputs"]["wood_evidence"]["sha256"]
    assert len(schema["field_order"]) == 34
    reader = BuffReader(plain)
    reader.prefix("stBuffTable")
    reader.prefix("stBuffTable")
    reader.count(1)
    count = reader.scalar("I")
    assert count == evidence["decrypted"]["row_count"] == 1160
    selected = {}
    for _ in range(count):
        row = reader.record(schema["field_order"])
        ident = row["fields"]["dwBuffID"]
        if ident in TARGETS:
            assert ident not in selected
            selected[ident] = row
    assert reader.offset == evidence["decrypted"]["footer_offset"]
    assert set(selected) == set(TARGETS), set(TARGETS) - set(selected)
    result = dict(
        schema="original-wood-birth-buff-fields-v1",
        source=dict(path=str(plain_path), sha256=hashlib.sha256(plain).hexdigest(),
                    rows=count, parsed_end=reader.offset),
        field_order_source=dict(path=str(schema_path),
                                sha256=hashlib.sha256(schema_raw).hexdigest()),
        rows=[dict(id=ident, **selected[ident]) for ident in TARGETS],
        boundary="仅解释原表具名字段和表达式；dwBehaviorID 的实际行为仍须追对应表。")
    output = HERE / "wood_birth_buff_fields_20261128.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(output=str(output), rows_parsed=count,
        targets=[dict(id=ident, name=selected[ident]["fields"]["sName"],
            behavior=selected[ident]["fields"]["dwBehaviorID"],
            functions={name: value for name, value in selected[ident]["fields"].items()
                       if name.endswith("Func") and value is not None})
                 for ident in TARGETS]), ensure_ascii=False))


if __name__ == "__main__":
    main()
