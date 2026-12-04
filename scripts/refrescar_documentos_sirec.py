#!/usr/bin/env python3
"""Refresco documental SIREC/Junta. Solo escribe en el fichero indicado por --out."""
from __future__ import annotations
import argparse, json, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc-front-publico/elastic/sirec_pdc_expedientes_details/_search?pretty"
JUNTA_HOST = "www.juntadeandalucia.es"
ACTIVE_STATES = {"En plazo", "En evaluación", "Adjudicada"}
REFRESH_DAYS = 7
UA = "LICITAPUB-SIREC-document-refresh/1.0 (datos abiertos)"

def id_expediente(url: str) -> str:
    parsed = urllib.parse.urlparse(url or "")
    if parsed.hostname != JUNTA_HOST:
        return ""
    return (urllib.parse.parse_qs(parsed.query).get("idExpediente") or [""])[0]

def fetch_detail(expediente_id: str) -> dict:
    payload = json.dumps({"query": {"match": {"_id": str(expediente_id)}}}).encode("utf-8")
    request = urllib.request.Request(API, data=payload, headers={
        "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
        "Origin": "https://www.juntadeandalucia.es",
    }, method="POST")
    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.loads(response.read(8 * 1024 * 1024).decode("utf-8", "replace"))
    hits = result.get("hits", {}).get("hits", [])
    if not hits:
        raise RuntimeError(f"SIREC no devolvió detalle para idExpediente={expediente_id}")
    source = hits[0].get("_source", {})
    if str(source.get("idExpediente", "")) != str(expediente_id):
        raise RuntimeError(f"El API devolvió un expediente distinto para idExpediente={expediente_id}")
    return source

def compact_document(doc: dict) -> list | None:
    if doc.get("estado") and str(doc["estado"]).lower() != "activo":
        return None
    url = str(doc.get("descarga") or "").strip()
    if not url.startswith("https://www.juntadeandalucia.es/") or "/rest/descargar/documento/" not in url:
        return None
    filename = str(doc.get("nombre") or "Documento").strip()
    category = str(doc.get("categoria") or "").strip()
    published = str(doc.get("fechaPublicacion") or "")[:10]
    label = " · ".join(x for x in (published, category, filename) if x)
    normalized = category.lower()
    if "pcap" in normalized or "cláusulas administrativas" in normalized:
        kind = "L"
    elif "ppt" in normalized or "prescripciones técnicas" in normalized:
        kind = "T"
    elif "anexo" in normalized:
        kind = "A"
    else:
        kind = "G"
    return [kind, label, -1, url, "ZZZ"]

def existing_url(item: list) -> str:
    if len(item) >= 4 and int(item[2]) == -1:
        return str(item[3])
    return ""

def merge_documents(existing: list, source_docs: list) -> tuple[list, int]:
    merged = list(existing or [])
    urls = {existing_url(x) for x in merged if isinstance(x, list)}
    added = 0
    for doc in source_docs or []:
        item = compact_document(doc)
        if not item or item[3] in urls:
            continue
        merged.append(item)
        urls.add(item[3])
        added += 1
    return merged, added

def should_refresh(record: dict, now: datetime) -> bool:
    if record.get("est") not in ACTIVE_STATES:
        return False
    last = record.get("docs_refrescados_en")
    if not last:
        return True
    try:
        value = datetime.fromisoformat(str(last).replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return now - value >= timedelta(days=REFRESH_DAYS)
    except ValueError:
        return True

def refresh_record(record: dict, now_iso: str) -> tuple[int, int]:
    expediente_id = id_expediente(record.get("u", ""))
    if not expediente_id:
        raise ValueError(f"El registro {record.get('k')} no tiene enlace directo SIREC válido")
    detail = fetch_detail(expediente_id)
    merged, added = merge_documents(record.get("dc", []), detail.get("documentos", []))
    record["dc"] = merged
    record["docs_refrescados_en"] = now_iso
    record["docs_refresco_fuente"] = "SIREC"
    record["docs_refresco_total"] = len(merged)
    return len(detail.get("documentos", [])), added

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "obras.json")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--id", action="append", help="Clave k o número de expediente; se puede repetir")
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    target = args.out or args.data
    data = json.loads(args.data.read_text(encoding="utf-8"))
    records = data.get("D", [])
    wanted = set(args.id or [])
    now = datetime.now(timezone.utc)
    selected = []
    for record in records:
        if not id_expediente(record.get("u", "")):
            continue
        if wanted:
            if str(record.get("k", "")) not in wanted and str(record.get("id", "")) not in wanted:
                continue
        elif not should_refresh(record, now):
            continue
        selected.append(record)
    selected = selected[:max(0, args.limit)]
    now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
    processed = errors = added_total = 0
    for record in selected:
        try:
            available, added = refresh_record(record, now_iso)
            processed += 1
            added_total += added
            print(f"{record.get('k')} | {record.get('id')} | documentos_api={available} | nuevos={added} | total={len(record.get('dc', []))}", flush=True)
        except Exception as exc:
            errors += 1
            print(f"ERROR {record.get('k')} | {exc}", file=sys.stderr, flush=True)
        if processed + errors < len(selected):
            time.sleep(0.15)
    if not args.dry_run and processed:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + ".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        temp.replace(target)
    print(f"RESULTADO | seleccionados={len(selected)} | procesados={processed} | documentos_nuevos={added_total} | errores={errors} | destino={target} | dry_run={args.dry_run}")
    return 0 if errors == 0 else 2

if __name__ == "__main__":
    raise SystemExit(main())
