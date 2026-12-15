#!/usr/bin/env python3
"""Auditoría de solo lectura del índice SIREC para obras andaluzas."""
from __future__ import annotations
import argparse, json, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc-front-publico/elastic/sirec_pdc_expedientes/_search?pretty"
PROVINCES = {
    "04": "Almería", "11": "Cádiz", "14": "Córdoba", "18": "Granada",
    "21": "Huelva", "23": "Jaén", "29": "Málaga", "41": "Sevilla",
}
UA = "LICITAPUB-SIREC-capture-audit/1.0 (read-only)"

def normalize(value) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())

def amount(value) -> float:
    try:
        if isinstance(value, str):
            value = value.strip().replace(" ", "").replace(",", ".")
        return float(value)
    except (TypeError, ValueError):
        return 0.0

def source_provinces(source: dict) -> list[str]:
    value = source.get("provinciasEjecucion") or []
    return sorted({str(x) for x in value if str(x) in PROVINCES})

def source_cpvs(source: dict) -> list[str]:
    value = source.get("codigosCpv") or []
    result = []
    for item in value:
        if isinstance(item, dict):
            item = item.get("codigo", "")
        code = str(item or "").strip()
        if code:
            result.append(code)
    return result

def qualifies(source: dict, cutoff: str) -> bool:
    published = str(source.get("fechaPublicacion") or "")[:10]
    tipo = source.get("tipoContrato") or {}
    tipo_code = tipo.get("codigo", "") if isinstance(tipo, dict) else str(tipo)
    is_work = tipo_code == "OBRA" or any(code.startswith("45") for code in source_cpvs(source))
    return (
        published >= cutoff
        and amount(source.get("valorEstimado")) > 1_000_000
        and bool(source_provinces(source))
        and is_work
    )

def build_query(province_code: str) -> dict:
    return {"bool": {"must": [
        {"range": {"valorEstimado": {"gt": 1_000_000}}},
        {"match": {"provinciasEjecucion": province_code}},
        {"bool": {"should": [
            {"match": {"tipoContrato.codigo": "OBRA"}},
            {"query_string": {"query": "45*", "fields": ["codigosCpv"]}}
        ], "minimum_should_match": 1}}
    ]}}

def fetch_page(query: dict, offset: int, size: int) -> tuple[int, list[dict]]:
    body = json.dumps({
        "query": query, "from": offset, "size": size,
        "sort": [{"fechaPublicacion": {"order": "desc"}}],
        "_source": [
            "idExpediente", "numeroExpediente", "titulo", "tipoContrato",
            "codigosCpv", "valorEstimado", "fechaPublicacion",
            "provinciasEjecucion", "perfilContratante", "estado",
            "fechaLimitePresentacion", "lugarEjecucion"
        ],
    }).encode("utf-8")
    request = urllib.request.Request(API, data=body, headers={
        "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
        "Origin": "https://www.juntadeandalucia.es",
    }, method="POST")
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = json.loads(response.read(16 * 1024 * 1024).decode("utf-8", "replace"))
    hits = payload.get("hits", {})
    total = hits.get("total", 0)
    if isinstance(total, dict):
        total = total.get("value", 0)
    rows = [x.get("_source", {}) for x in hits.get("hits", [])]
    return int(total or 0), rows

def existing_keys(data: dict) -> tuple[set[str], set[str]]:
    numbers, sirec_ids = set(), set()
    for row in data.get("D", []):
        number = normalize(row.get("id"))
        if number:
            numbers.add(number)
        query = urllib.parse.parse_qs(urllib.parse.urlparse(row.get("u", "")).query)
        ids = query.get("idExpediente") or []
        if ids:
            sirec_ids.add(str(ids[0]))
    return numbers, sirec_ids

def candidate_view(source: dict, matched_provinces: set[str]) -> dict:
    tipo = source.get("tipoContrato") or {}
    return {
        "idExpediente": str(source.get("idExpediente", "")),
        "numeroExpediente": str(source.get("numeroExpediente", "")),
        "titulo": source.get("titulo", ""),
        "tipoContrato": tipo.get("codigo", "") if isinstance(tipo, dict) else str(tipo),
        "tipoContratoCodice": tipo.get("codice", "") if isinstance(tipo, dict) else "",
        "codigosCpv": source_cpvs(source),
        "valorEstimado": amount(source.get("valorEstimado")),
        "fechaPublicacion": source.get("fechaPublicacion", ""),
        "fechaLimitePresentacion": source.get("fechaLimitePresentacion", ""),
        "estado": source.get("estado"),
        "lugarEjecucion": source.get("lugarEjecucion"),
        "provinciasEjecucion": source_provinces(source),
        "provincias_consulta": sorted(matched_provinces),
        "perfilContratante": source.get("perfilContratante"),
        "url": f"https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc-front-publico/perfiles-licitaciones/detalle-licitacion?idExpediente={source.get('idExpediente')}",
    }

def audit(data: dict, cutoff: str, page_size: int, max_pages: int) -> dict:
    numbers, sirec_ids = existing_keys(data)
    by_id: dict[str, dict] = {}
    raw_by_province, eligible_by_province, pages_by_province = {}, {}, {}
    errors = []
    for code, province_name in PROVINCES.items():
        query = build_query(code)
        offset = page = raw_count = eligible_count = 0
        total = None
        seen_page_ids = set()
        while total is None or offset < total:
            if page >= max_pages:
                errors.append(f"{province_name}: límite de {max_pages} páginas alcanzado ({offset}/{total})")
                break
            try:
                current_total, rows = fetch_page(query, offset, page_size)
            except Exception as exc:
                errors.append(f"{province_name} offset={offset}: {type(exc).__name__}: {exc}")
                break
            if total is None:
                total = current_total
            if not rows:
                if offset < total:
                    errors.append(f"{province_name}: página vacía en offset {offset}, total {total}")
                break
            page += 1
            raw_count += len(rows)
            new_page_keys = 0
            for source in rows:
                sid = str(source.get("idExpediente", "")).strip()
                number = normalize(source.get("numeroExpediente"))
                page_key = sid or number
                if page_key and page_key in seen_page_ids:
                    continue
                if page_key:
                    seen_page_ids.add(page_key)
                    new_page_keys += 1
                if not qualifies(source, cutoff):
                    continue
                eligible_count += 1
                key = sid or number
                if not key:
                    continue
                current = by_id.get(key)
                if current is None:
                    by_id[key] = {"source": source, "matched_provinces": {code}}
                else:
                    current["matched_provinces"].add(code)
            offset += len(rows)
            if new_page_keys == 0:
                errors.append(f"{province_name}: página repetida en offset {offset - len(rows)}; paginación no avanza")
                break
            time.sleep(0.15)
        if total is not None and offset < total and not any(province_name in error for error in errors):
            errors.append(f"{province_name}: lectura incompleta ({offset}/{total} filas)")
        raw_by_province[code] = {"province": province_name, "hits_total": total or 0, "rows_read": raw_count}
        eligible_by_province[code] = eligible_count
        pages_by_province[code] = page

    candidates = [candidate_view(x["source"], x["matched_provinces"]) for x in by_id.values()]
    present, missing = [], []
    for candidate in candidates:
        number = normalize(candidate.get("numeroExpediente"))
        sid = str(candidate.get("idExpediente", ""))
        if (number and number in numbers) or (sid and sid in sirec_ids):
            present.append(candidate)
        else:
            missing.append(candidate)
    missing.sort(key=lambda x: (x.get("fechaPublicacion", ""), x.get("valorEstimado", 0)), reverse=True)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "SIREC - índice sirec_pdc_expedientes",
        "cutoff": cutoff,
        "criteria": {"type": "tipoContrato.codigo=OBRA OR CPV starts 45", "valorEstimado": "> 1.000.000", "execution_province": "Andalucía", "publication_date": f">= {cutoff}"},
        "complete": not errors,
        "summary": {
            "unique_candidates": len(candidates), "present_in_database": len(present),
            "missing_from_database": len(missing), "pages_by_province": pages_by_province,
            "raw_by_province": raw_by_province, "eligible_rows_by_province": eligible_by_province,
            "errors": errors,
        },
        "missing": missing,
        "present_sample": present[:50],
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "obras.json")
    parser.add_argument("--out", type=Path, default=Path("audit-output/sirec-captacion.json"))
    parser.add_argument("--since", default="2024-01-01")
    parser.add_argument("--page-size", type=int, default=1000)
    parser.add_argument("--max-pages-per-province", type=int, default=50)
    args = parser.parse_args()
    data = json.loads(args.data.read_text(encoding="utf-8"))
    report = audit(data, args.since, args.page_size, args.max_pages_per_province)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(f"RESULTADO | completo={report['complete']} | candidatos={report['summary']['unique_candidates']} | presentes={report['summary']['present_in_database']} | ausentes={report['summary']['missing_from_database']} | informe={args.out}")
    return 0 if report["complete"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
