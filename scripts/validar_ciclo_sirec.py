#!/usr/bin/env python3
"""Validación estricta del ciclo ordinario de captación e importación SIREC."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "audit-output"
CUTOFF = "2026-11-01"


def read_json(name: str) -> dict:
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def norm(value: object) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def main() -> int:
    original = read_json("obras-original.json")
    imported = read_json("obras-importadas.json")
    report = read_json("sirec-captacion.json")
    post = read_json("sirec-post-import.json")
    summary = read_json("resumen-importacion.json")

    old_rows = original.get("D", [])
    new_rows = imported.get("D", [])
    old_by_key = {str(row.get("k")): row for row in old_rows}
    new_by_key = {str(row.get("k")): row for row in new_rows}
    old_keys = set(old_by_key)
    new_keys = set(new_by_key)
    added_rows = [row for row in new_rows if str(row.get("k")) not in old_keys]

    expected_ids = {
        str(row.get("idExpediente"))
        for row in report.get("missing", [])
        if row.get("idExpediente")
    }
    added_ids = {str(row.get("sirec_id")) for row in added_rows if row.get("sirec_id")}
    all_ids = [str(row.get("sirec_id")) for row in new_rows if row.get("sirec_id")]
    all_keys = [str(row.get("k")) for row in new_rows]
    old_numbers = {norm(row.get("id")) for row in old_rows if row.get("id")}
    added_numbers = [norm(row.get("id")) for row in added_rows if row.get("id")]

    province_codes = {"04", "11", "14", "18", "21", "23", "29", "41"}
    checks = {
        "audit_complete": bool(report.get("complete")) and report.get("cutoff") == CUTOFF,
        "all_eight_provinces_scanned": set(report.get("summary", {}).get("raw_by_province", {})) == province_codes,
        "post_audit_complete": bool(post.get("complete")) and post.get("cutoff") == CUTOFF,
        "all_original_records_preserved": old_keys.issubset(new_keys),
        "all_original_records_unchanged": all(new_by_key.get(key) == row for key, row in old_by_key.items()),
        "record_keys_unique": len(all_keys) == len(set(all_keys)),
        "sirec_ids_unique": len(all_ids) == len(set(all_ids)),
        "new_contract_numbers_unique": len(added_numbers) == len(set(added_numbers)),
        "new_contract_numbers_not_already_present": not (set(added_numbers) & old_numbers),
        "new_records_respect_cutoff": all(str(row.get("up") or "")[:10] >= CUTOFF for row in added_rows),
        "all_missing_candidates_imported": added_ids == expected_ids,
        "no_metadata_only_records": all(not row.get("sirec_metadata_only") for row in added_rows),
        "all_new_records_have_sirec_detail_provenance": all(
            row.get("docs_refresco_fuente") == "SIREC"
            and bool(row.get("docs_refrescados_en"))
            and not row.get("detail_unavailable")
            and not row.get("detail_number_mismatch")
            for row in added_rows
        ),
        "import_selected_all_candidates": summary.get("selected") == len(expected_ids),
        "imported_all_candidates": summary.get("added") == len(expected_ids),
        "no_candidates_skipped": summary.get("skipped") == 0,
        "import_errors_zero": not summary.get("errors"),
        "detail_unavailable_zero": summary.get("detail_unavailable", 0) == 0,
        "detail_number_mismatches_zero": summary.get("detail_number_mismatches", 0) == 0,
        "post_audit_missing_zero": post.get("summary", {}).get("missing_from_database") == 0,
    }

    result = {
        "source": "SIREC",
        "cutoff": CUTOFF,
        "original_records": len(old_rows),
        "final_records": len(new_rows),
        "unique_candidates": report.get("summary", {}).get("unique_candidates"),
        "provinces_covered": sorted(report.get("summary", {}).get("raw_by_province", {}).keys()),
        "candidates_to_import": len(expected_ids),
        "records_added": len(added_rows),
        "documents_in_new_records": sum(len(row.get("dc", [])) for row in added_rows),
        "integrity_checks": checks,
        "failed_checks": [name for name, passed in checks.items() if not passed],
        "production_base_replaced": False,
    }
    (OUT / "resumen-validacion-sirec.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["failed_checks"]:
        print("SIREC no se aplica a la base ordinaria: validación fallida.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
