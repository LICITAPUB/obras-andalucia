#!/usr/bin/env python3
"""Importador controlado de expedientes SIREC ausentes. Nunca sobrescribe el fichero fuente."""
from __future__ import annotations
import argparse, json, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from actualizar import locate
from refrescar_documentos_sirec import compact_document

API = "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc-front-publico/elastic/sirec_pdc_expedientes_details/_search?pretty"
DETAIL_URL = "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc_sirec/perfiles-licitaciones/detalle-licitacion.jsf?idExpediente={}"
PROVINCES = {
    "04": "Almería", "11": "Cádiz", "14": "Córdoba", "18": "Granada",
    "21": "Huelva", "23": "Jaén", "29": "Málaga", "41": "Sevilla",
}
STATUS_MAP = {
    "PRE": "Anuncio previo", "PUB": "En plazo", "EVA": "En evaluación",
    "ADJ": "Adjudicada", "RES": "Resuelta", "ANU": "Anulada", "ANUL": "Anulada",
}
UA = "LICITAPUB-SIREC-import/1.0"

def norm(value) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())

def euros(value) -> float:
    try:
        raw = str(value or "0").strip().replace(" ", "").replace(",", ".")
        amount = Decimal(raw)
        return float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return 0.0

def detail_provinces(source: dict) -> list[tuple[str, str]]:
    result = []
    for item in source.get("provinciasEjecucion") or []:
        if isinstance(item, dict):
            code = str(item.get("codigo") or "")
            name = str(item.get("nombre") or PROVINCES.get(code, ""))
        else:
            code = str(item)
            name = PROVINCES.get(code, "")
        if code in PROVINCES and name and (code, name) not in result:
            result.append((code, name))
    return result

def detail_cpvs(source: dict) -> list[str]:
    result = []
    for item in source.get("codigosCpv") or []:
        code = item.get("codigo", "") if isinstance(item, dict) else item
        code = re.sub(r"\D", "", str(code or ""))
        if code and code not in result:
            result.append(code)
    return result

def detail_qualifies(source: dict, cutoff: str) -> tuple[bool, str]:
    number = str(source.get("numeroExpediente") or "")
    published = str(source.get("fechaPublicacion") or "")[:10]
    tipo = source.get("tipoContrato") or {}
    type_code = str(tipo.get("codigo") or "") if isinstance(tipo, dict) else str(tipo)
    codices = str(tipo.get("codice") or "") if isinstance(tipo, dict) else ""
    cpvs = detail_cpvs(source)
    is_work = codices == "3" or type_code == "OBRA" or any(x.startswith("45") for x in cpvs)
    if not number:
        return False, "sin numeroExpediente"
    if published < cutoff:
        return False, f"fecha anterior al corte: {published}"
    if euros(source.get("valorEstimado")) <= 1_000_000:
        return False, "valor estimado no supera 1 M€"
    if not detail_provinces(source):
        return False, "sin provincia andaluza de ejecución"
    if not is_work:
        return False, "no es obra ni tiene CPV 45"
    return True, ""

def fetch_detail(expediente_id: str) -> dict:
    body = json.dumps({"query": {"match": {"_id": str(expediente_id)}}}).encode("utf-8")
    request = urllib.request.Request(API, data=body, headers={
        "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
        "Origin": "https://www.juntadeandalucia.es",
    }, method="POST")
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = json.loads(response.read(16 * 1024 * 1024).decode("utf-8", "replace"))
    hits = payload.get("hits", {}).get("hits", [])
    if not hits:
        raise RuntimeError(f"SIREC no devuelve detalle para idExpediente={expediente_id}")
    source = hits[0].get("_source", {})
    if str(source.get("idExpediente", "")) != str(expediente_id):
        raise RuntimeError(f"El API devolvió otro idExpediente para {expediente_id}")
    return source

def status_label(source: dict) -> tuple[str, str]:
    value = source.get("estado") or {}
    if isinstance(value, dict):
        code = str(value.get("codigo") or "")
        name = str(value.get("nombre") or value.get("descripcion") or "")
    else:
        code, name = str(value), str(value)
    return STATUS_MAP.get(code, name or code or "Desconocido"), code

def profile_name(source: dict) -> str:
    value = source.get("perfilContratante") or {}
    if isinstance(value, dict):
        return str(value.get("descripcion") or value.get("nombre") or value.get("denominacion") or "")
    return str(value)

def map_lots(source: dict, fallback_province: str) -> list[dict]:
    result = []
    for index, lot in enumerate(source.get("lotes") or [], start=1):
        province_entries = detail_provinces({"provinciasEjecucion": lot.get("provinciasEjecucion") or []})
        lot_provinces = [name for _, name in province_entries]
        location = lot.get("lugarEjecucion") or {}
        location_name = str(location.get("nombre") or "") if isinstance(location, dict) else str(location)
        province = lot_provinces[0] if lot_provinces else (location_name if location_name in PROVINCES.values() else fallback_province)
        if not province:
            province = fallback_province
        municipality = "Varias provincias" if len(lot_provinces) > 1 else (location_name if location_name and location_name != "Andalucía" else province)
        lot_id = str(lot.get("numeroLote") or lot.get("id") or index)
        title = str(lot.get("titulo") or lot.get("nombre") or "")
        lot_amount = euros(lot.get("valorEstimado") or lot.get("importeSinIVA") or 0)
        result.append({"id": lot_id, "t": title[:240], "imp": lot_amount, "mun": municipality, "prov": province})
    return result

def candidate_provinces(candidate: dict) -> tuple[list[str], list[str]]:
    codes = []
    for value in candidate.get("provinciasEjecucion") or []:
        code = str(value)
        if code in PROVINCES and code not in codes:
            codes.append(code)
    return codes, [PROVINCES[code] for code in codes]

def candidate_cpvs(candidate: dict) -> list[str]:
    result = []
    for value in candidate.get("codigosCpv") or []:
        code = value.get("codigo", "") if isinstance(value, dict) else value
        code = re.sub(r"\D", "", str(code or ""))
        if code and code not in result:
            result.append(code)
    return result

def candidate_type(candidate: dict) -> tuple[str, str]:
    type_code = str(candidate.get("tipoContrato") or "")
    type_codice = str(candidate.get("tipoContratoCodice") or "")
    if not type_codice and type_code == "OBRA":
        type_codice = "3"
    return type_code, type_codice

def apply_candidate_metadata(record: dict, candidate: dict, imported_at: str) -> dict:
    codes, names = candidate_provinces(candidate)
    if names:
        record["prov"] = names[0]
        record["provincias_ejecucion"] = names
        record["provincias_ejecucion_codigos"] = codes
        locate(record, "")
        if len(names) > 1:
            record["mun"] = "Varias provincias"
            record["ap"] = 1
    type_code, type_codice = candidate_type(candidate)
    cpvs = candidate_cpvs(candidate)
    if candidate.get("numeroExpediente"):
        record["id"] = str(candidate["numeroExpediente"])
    if candidate.get("titulo"):
        record["t"] = str(candidate["titulo"])[:240]
    if candidate.get("valorEstimado") is not None:
        record["imp"] = euros(candidate.get("valorEstimado"))
    if candidate.get("fechaPublicacion"):
        record["up"] = candidate["fechaPublicacion"]
    if candidate.get("fechaLimitePresentacion"):
        record["pl"] = candidate["fechaLimitePresentacion"]
    record["org"] = profile_name(candidate) or record.get("org", "")
    record["lugar_ejecucion"] = candidate.get("lugarEjecucion") or record.get("lugar_ejecucion")
    if cpvs:
        record["cpv"] = cpvs
    if type_code:
        record["tipo_contrato_sirec_codigo"] = type_code
    if type_codice:
        record["tipo_contrato_codigo"] = type_codice
    cpv_work = any(code.startswith("45") for code in (cpvs or record.get("cpv", [])))
    record["cpv_obra"] = cpv_work
    confirmed = type_code == "OBRA" or type_codice == "3"
    record["clasificacion_radar"] = "obra_confirmada" if confirmed else "candidato_cpv"
    record["motivo_clasificacion"] = "TypeCode=3" if confirmed else "CPV 45"
    candidate_status, candidate_status_code = status_label(candidate)
    if not record.get("estado_sirec_codigo"):
        record["est"] = candidate_status
        record["estado_sirec_codigo"] = candidate_status_code
    record["sirec_id"] = str(candidate.get("idExpediente") or record.get("sirec_id") or "")
    record["sirec_importado_en"] = imported_at
    record["sirec_metadata_only"] = False
    record["detail_unavailable"] = False
    record["detail_error"] = ""
    return record

def map_detail(source: dict, imported_at: str, candidate: dict | None = None) -> dict:
    expediente_id = str(source.get("idExpediente") or (candidate or {}).get("idExpediente") or "")
    contract_number = str(source.get("numeroExpediente") or (candidate or {}).get("numeroExpediente") or f"SIREC-{expediente_id}")
    title = str(source.get("titulo") or source.get("objetoContrato") or (candidate or {}).get("titulo") or contract_number)
    provinces = detail_provinces(source)
    province_codes = [x[0] for x in provinces]
    province_names = [x[1] for x in provinces]
    if not province_names and candidate:
        province_codes, province_names = candidate_provinces(candidate)
    if not province_names:
        raise ValueError(f"{expediente_id}: sin provincia de ejecución en índice ni detalle")
    primary_province = province_names[0]
    multi = len(province_names) > 1
    tipo = source.get("tipoContrato") or {}
    type_code = str(tipo.get("codigo") or "") if isinstance(tipo, dict) else str(tipo)
    type_codice = str(tipo.get("codice") or "") if isinstance(tipo, dict) else ""
    if not type_codice and type_code == "OBRA":
        type_codice = "3"
    cpvs = detail_cpvs(source)
    cpv_work = any(x.startswith("45") for x in cpvs)
    status, status_code = status_label(source)
    documents = [item for item in (compact_document(x) for x in (source.get("documentos") or [])) if item]
    record = {
        "k": f"SIREC-{expediente_id}",
        "id": contract_number,
        "t": title[:240],
        "prov": primary_province,
        "org": profile_name(source),
        "src": "Junta de Andalucía",
        "tipo_contrato_codigo": type_codice,
        "cpv": cpvs,
        "cpv_obra": cpv_work,
        "clasificacion_radar": "obra_confirmada" if type_codice == "3" else "candidato_cpv",
        "motivo_clasificacion": "TypeCode=3" if type_codice == "3" else "CPV 45",
        "est": status,
        "imp": euros(source.get("valorEstimado")),
        "lotes": map_lots(source, primary_province),
        "criteria_version": 2,
        "location_source": "execution",
        "pl": source.get("fechaLimitePresentacion") or "",
        "u": DETAIL_URL.format(urllib.parse.quote(expediente_id)),
        "dc": documents,
        "up": source.get("fechaPublicacion") or source.get("fechaUltimaModificacion") or imported_at,
        "sirec_id": expediente_id,
        "estado_sirec_codigo": status_code,
        "tipo_contrato_sirec_codigo": type_code,
        "provincias_ejecucion": province_names,
        "provincias_ejecucion_codigos": province_codes,
        "lugar_ejecucion": source.get("lugarEjecucion"),
        "docs_refresco_fuente": "SIREC",
        "docs_refresco_total": len(documents),
        "sirec_importado_en": imported_at,
        "sirec_metadata_only": False,
        "detail_unavailable": False,
        "detail_error": "",
    }
    locate(record, "")
    if multi:
        record["mun"] = "Varias provincias"
        record["ap"] = 1
    if candidate:
        apply_candidate_metadata(record, candidate, imported_at)
    record["docs_refrescados_en"] = imported_at
    return record

def map_candidate_fallback(candidate: dict, imported_at: str, detail_error: str) -> dict:
    expediente_id = str(candidate.get("idExpediente") or "")
    contract_number = str(candidate.get("numeroExpediente") or f"SIREC-{expediente_id}")
    title = str(candidate.get("titulo") or contract_number)
    province_codes, province_names = candidate_provinces(candidate)
    if not province_names:
        raise ValueError(f"{expediente_id}: candidato sin provincia de ejecución")
    primary_province = province_names[0]
    multi = len(province_names) > 1
    type_code, type_codice = candidate_type(candidate)
    cpvs = candidate_cpvs(candidate)
    cpv_work = any(code.startswith("45") for code in cpvs)
    status, status_code = status_label(candidate)
    record = {
        "k": f"SIREC-{expediente_id}",
        "id": contract_number,
        "t": title[:240],
        "prov": primary_province,
        "org": profile_name(candidate),
        "src": "Junta de Andalucía",
        "tipo_contrato_codigo": type_codice,
        "cpv": cpvs,
        "cpv_obra": cpv_work,
        "clasificacion_radar": "obra_confirmada" if type_code == "OBRA" or type_codice == "3" else "candidato_cpv",
        "motivo_clasificacion": "TypeCode=3" if type_code == "OBRA" or type_codice == "3" else "CPV 45",
        "est": status,
        "imp": euros(candidate.get("valorEstimado")),
        "lotes": [],
        "criteria_version": 2,
        "location_source": "execution",
        "pl": candidate.get("fechaLimitePresentacion") or "",
        "u": DETAIL_URL.format(urllib.parse.quote(expediente_id)),
        "dc": [],
        "up": candidate.get("fechaPublicacion") or imported_at,
        "sirec_id": expediente_id,
        "estado_sirec_codigo": status_code,
        "tipo_contrato_sirec_codigo": type_code,
        "provincias_ejecucion": province_names,
        "provincias_ejecucion_codigos": province_codes,
        "lugar_ejecucion": candidate.get("lugarEjecucion"),
        "docs_refresco_fuente": "SIREC",
        "docs_refresco_total": 0,
        "sirec_importado_en": imported_at,
        "sirec_metadata_only": True,
        "detail_unavailable": True,
        "detail_error": detail_error,
    }
    locate(record, "")
    if multi:
        record["mun"] = "Varias provincias"
        record["ap"] = 1
    return record

def validate_paths(data_path: Path, out_path: Path) -> None:
    if data_path.resolve() == out_path.resolve():
        raise ValueError("--out debe ser distinto de --data para proteger la base original")

def build_sirec_progress(report: dict, result: dict, cutoff: str, imported_at: str) -> dict:
    summary = report.get("summary", {})
    raw_by = summary.get("raw_by_province", {})
    eligible_by = summary.get("eligible_rows_by_province", {})
    pages_by = summary.get("pages_by_province", {})
    provinces = {}
    for code, raw in raw_by.items():
        name = str(raw.get("province") or PROVINCES.get(str(code), str(code)))
        provinces[name] = {
            "rows_read": int(raw.get("rows_read") or 0),
            "eligible_rows": int(eligible_by.get(code, 0)),
            "pages": int(pages_by.get(code, 0)),
        }
    raw_rows = sum(x["rows_read"] for x in provinces.values())
    eligible_rows = sum(x["eligible_rows"] for x in provinces.values())
    pages_processed = sum(x["pages"] for x in provinces.values())
    candidates_to_add = int(summary.get("missing_from_database") or 0)
    records_added = int(result.get("added") or 0)
    records_skipped = int(result.get("skipped") or 0)
    records_remaining = max(0, candidates_to_add - records_added - records_skipped)
    full_scope = int(result.get("selected") or 0) == candidates_to_add
    return {
        "source": "SIREC",
        "updated_at": imported_at,
        "date_cutoff": cutoff,
        "raw_rows": raw_rows,
        "eligible_rows": eligible_rows,
        "pages_processed": pages_processed,
        "unique_candidates": int(summary.get("unique_candidates") or 0),
        "already_present": int(summary.get("present_in_database") or 0),
        "candidates_to_add": candidates_to_add,
        "records_added": records_added,
        "records_skipped": records_skipped,
        "records_remaining": records_remaining,
        "detail_unavailable": int(result.get("detail_unavailable") or 0),
        "detail_number_mismatches": int(result.get("detail_number_mismatches") or 0),
        "errors": len(result.get("errors") or []),
        "complete": bool(report.get("complete")) and full_scope and not result.get("errors") and records_remaining == 0,
        "provinces": provinces,
    }

def import_report(data: dict, report: dict, cutoff: str, ids: set[str], limit: int, imported_at: str) -> dict:
    existing_numbers, existing_sirec = set(), set()
    for row in data.get("D", []):
        if row.get("id"):
            existing_numbers.add(norm(row["id"]))
        sid = str(row.get("sirec_id") or "")
        if not sid:
            query = urllib.parse.parse_qs(urllib.parse.urlparse(row.get("u", "")).query)
            sid = (query.get("idExpediente") or [""])[0]
        if sid:
            existing_sirec.add(sid)
    candidates = report.get("missing", [])
    if ids:
        candidates = [x for x in candidates if str(x.get("idExpediente")) in ids]
    if limit:
        candidates = candidates[:limit]
    added, skipped, errors = [], [], []
    detail_unavailable = detail_number_mismatches = 0
    for index, candidate in enumerate(candidates):
        sid = str(candidate.get("idExpediente") or "")
        number = str(candidate.get("numeroExpediente") or "")
        if (sid and sid in existing_sirec) or (number and norm(number) in existing_numbers):
            skipped.append({"idExpediente": sid, "numeroExpediente": number, "reason": "duplicado en base"})
            continue
        source, detail_error = None, ""
        try:
            source = fetch_detail(sid)
        except Exception as exc:
            detail_error = f"{type(exc).__name__}: {exc}"
            detail_unavailable += 1
            print(f"DETALLE_NO_DISPONIBLE | {sid} | {detail_error}", flush=True)
        try:
            if source:
                detail_number = str(source.get("numeroExpediente") or "")
                mismatch = bool(number and norm(detail_number) != norm(number))
                record = map_detail(source, imported_at, candidate)
                if mismatch:
                    detail_number_mismatches += 1
                    record["detail_number_mismatch"] = True
                    record["detail_number_report"] = number
                    record["detail_number_detail"] = detail_number
                    print(f"AVISO_NUMERO | {sid} | índice={number} | detalle={detail_number}", flush=True)
                else:
                    record["detail_number_mismatch"] = False
            else:
                record = map_candidate_fallback(candidate, imported_at, detail_error)
            data.setdefault("D", []).append(record)
            added.append(record)
            existing_numbers.add(norm(record["id"]))
            existing_sirec.add(sid)
            mode = "índice" if record.get("sirec_metadata_only") else "detalle"
            print(f"IMPORTADO | {sid} | {record['id']} | {record['est']} | docs={len(record['dc'])} | lotes={len(record['lotes'])} | modo={mode}", flush=True)
        except Exception as exc:
            errors.append({"idExpediente": sid, "numeroExpediente": number, "error": f"{type(exc).__name__}: {exc}"})
            print(f"ERROR | {sid} | {exc}", file=sys.stderr, flush=True)
        if index + 1 < len(candidates):
            time.sleep(0.15)
    data["D"].sort(key=lambda x: str(x.get("up") or ""), reverse=True)
    result = {
        "selected": len(candidates), "added": len(added), "skipped": len(skipped),
        "errors": errors, "detail_unavailable": detail_unavailable,
        "detail_number_mismatches": detail_number_mismatches,
        "added_records": added, "skipped_records": skipped,
    }
    data["sirec_progress"] = build_sirec_progress(report, result, cutoff, imported_at)
    if added:
        data["updated"] = datetime.fromisoformat(imported_at).strftime("%d/%m/%Y")
        data["info"] = (
            f"{len(data['D'])} licitaciones de obra en Andalucía · PLACSP + SIREC · "
            f"criterio total/ejecución aplicado a nuevos registros · desde {cutoff}"
        )
    return result

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="Fichero destino; debe ser distinto de --data")
    parser.add_argument("--since", default="2024-01-01")
    parser.add_argument("--id", action="append", default=[], help="idExpediente concreto; repetible")
    parser.add_argument("--limit", type=int, default=0, help="Máximo de candidatos; 0 = todos")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--summary-out", type=Path, help="Resumen JSON de añadidos, omitidos y errores")
    args = parser.parse_args()
    try:
        validate_paths(args.data, args.out)
    except ValueError as exc:
        parser.error(str(exc))
    data = json.loads(args.data.read_text(encoding="utf-8"))
    report = json.loads(args.report.read_text(encoding="utf-8"))
    if not report.get("complete", False):
        parser.error("No se importan candidatos de una auditoría SIREC incompleta")
    imported_at = datetime.now().astimezone().isoformat(timespec="seconds")
    result = import_report(data, report, args.since, set(args.id), args.limit, imported_at)
    print(f"RESULTADO | seleccionados={result['selected']} | añadidos={result['added']} | omitidos={result['skipped']} | errores={len(result['errors'])} | dry_run={args.dry_run}")
    if args.summary_out:
        summary = {key: result[key] for key in ("selected", "added", "skipped", "errors", "detail_unavailable", "detail_number_mismatches", "skipped_records")}
        args.summary_out.parent.mkdir(parents=True, exist_ok=True)
        args.summary_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.dry_run and result["added"]:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        temp = args.out.with_suffix(args.out.suffix + ".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        temp.replace(args.out)
        print(f"DESTINO | {args.out}")
    if result["errors"]:
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
