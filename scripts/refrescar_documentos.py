#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Refresca los documentos de cada expediente desde su ficha pública PLACSP.

La fecha <updated> del feed ATOM no siempre cambia al añadirse documentos
generales. Este proceso consulta la ficha oficial de forma independiente,
fusiona documentos nuevos y conserva los ya registrados.
"""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "obras.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
TIMEOUT = 45
MAX_HTML_BYTES = 10 * 1024 * 1024
DATE_RE = re.compile(r"^\d{2}/\d{2}/\d{4}(?:\s+\d{2}:\d{2}:\d{2})?$")


class DocumentRows(HTMLParser):
    """Extrae filas fechadas de la tabla de documentos de PLACSP."""
    def __init__(self):
        super().__init__()
        self.rows = []
        self.in_row = False
        self.in_cell = False
        self.in_anchor = False
        self.cells = []
        self.cell_parts = []
        self.links = []
        self.anchor_parts = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attrs = dict(attrs)
        if tag == "tr":
            self.in_row = True
            self.cells = []
            self.links = []
        elif self.in_row and tag in ("td", "th"):
            self.in_cell = True
            self.cell_parts = []
        elif self.in_row and tag == "a":
            self.in_anchor = True
            self.anchor_parts = []
            self.links.append({"href": attrs.get("href", ""), "title": attrs.get("title", "")})

    def handle_data(self, data):
        if self.in_row and self.in_cell and data.strip():
            value = " ".join(data.split())
            self.cell_parts.append(value)
            if self.in_anchor and self.links:
                self.anchor_parts.append(value)
                self.links[-1]["text"] = " ".join(self.anchor_parts)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "a":
            self.in_anchor = False
        elif tag in ("td", "th") and self.in_cell:
            value = " ".join(self.cell_parts).strip()
            self.cells.append(value)
            self.in_cell = False
        elif tag == "tr" and self.in_row:
            self.rows.append((self.cells[:], self.links[:]))
            self.in_row = False


def normalize(value):
    value = unicodedata.normalize("NFD", value or "")
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", value).strip().casefold()


def fetch_document_rows(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
        raw = response.read(MAX_HTML_BYTES + 1)
        if len(raw) > MAX_HTML_BYTES:
            raise ValueError("ficha oficial demasiado grande")
        html = raw.decode("utf-8", "replace")
    parser = DocumentRows()
    parser.feed(html)
    found = []
    for cells, links in parser.rows:
        if len(cells) < 2 or not DATE_RE.match(cells[0]):
            continue
        name = next((cell for cell in cells[1:] if cell and normalize(cell) not in {
            "ver documentos", "documento", "publicacion en plataforma"
        }), "")
        if not name:
            continue
        href = next((item.get("href", "") for item in links
                     if "GetDocumentByIdServlet" in item.get("href", "")
                     and "DocumentIdParam=" in item.get("href", "")), "")
        if not href:
            continue
        found.append(["G", name, -1, href, "ZZZ"])
    return found


def merge_documents(record, found):
    docs = record.setdefault("dc", [])
    existing_names = {normalize(item[1]) for item in docs if len(item) > 1 and item[1]}
    existing_ids = set()
    for item in docs:
        if len(item) < 4:
            continue
        try:
            if int(item[2]) >= 0:
                # The opaque ID is stored in the URL suffix in the existing PX format.
                existing_ids.add(str(item[3]))
            else:
                query = urllib.parse.parse_qs(urllib.parse.urlparse(item[3]).query)
                existing_ids.update(query.get("DocumentIdParam", []))
        except (TypeError, ValueError):
            continue

    added = []
    for item in found:
        name_key = normalize(item[1])
        query = urllib.parse.parse_qs(urllib.parse.urlparse(item[3]).query)
        doc_id = (query.get("DocumentIdParam") or [""])[0]
        if name_key in existing_names or (doc_id and doc_id in existing_ids):
            continue
        docs.append(item)
        added.append(item)
        existing_names.add(name_key)
        if doc_id:
            existing_ids.add(doc_id)
    return added


def save_atomic(path, payload):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), "utf-8")
    os.replace(temp, path)


def published_since(record, since):
    """Limita el refresco a expedientes cuya última publicación cumple el corte."""
    return str(record.get("up") or "")[:10] >= since


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DATA))
    parser.add_argument("--since", default="2026-11-01", help="fecha mínima de publicación (AAAA-MM-DD)")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--refresh-days", type=int, default=7)
    parser.add_argument("--id", default="", help="identificador PLACSP o expediente para prueba dirigida")
    parser.add_argument("--dry-run", action="store_true", help="no escribe el JSON")
    args = parser.parse_args()
    try:
        datetime.strptime(args.since, "%Y-%m-%d")
    except ValueError:
        parser.error("--since debe tener formato AAAA-MM-DD")
    path = Path(args.out)
    payload = json.loads(path.read_text("utf-8"))
    records = payload.get("D", [])
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=max(0, args.refresh_days))

    if args.id:
        selected = [r for r in records if (str(r.get("k", "")) == args.id or str(r.get("id", "")) == args.id) and published_since(r, args.since)]
        if not selected:
            sys.exit("No se encuentra el expediente solicitado: " + args.id)
    else:
        selected = []
        eligible = {"En plazo", "En evaluación", "Adjudicada"}
        for record in records:
            # Este refrescador solo procesa fichas PLACSP. Los expedientes de la
            # Junta se atienden con refrescar_documentos_sirec.py para no marcar
            # sus fichas como consultadas por el parser equivocado.
            host = urllib.parse.urlparse(str(record.get("u") or "")).hostname or ""
            if host.endswith("juntadeandalucia.es") or record.get("src") == "Junta de Andalucía":
                continue
            if record.get("est") not in eligible or not record.get("u") or not published_since(record, args.since):
                continue
            stamp = record.get("docs_refrescados_en", "")
            try:
                last = datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None
            except ValueError:
                last = None
            if last is None or last < cutoff:
                selected.append(record)
        selected.sort(key=lambda r: (r.get("docs_refrescados_en", "") != "", r.get("up", "")), reverse=False)
        selected = selected[:max(0, args.limit)]

    print(f"Expedientes candidatos: {len(selected)} | publicaciones desde: {args.since} | modo: {'dry-run' if args.dry_run else 'escritura'}")
    total_added = 0
    errors = 0
    for index, record in enumerate(selected, 1):
        print(f"[{index}/{len(selected)}] {record.get('id')} · {record.get('t', '')[:90]}")
        try:
            found = fetch_document_rows(record["u"])
            added = merge_documents(record, found)
            total_added += len(added)
            record["docs_refrescados_en"] = now.isoformat(timespec="seconds")
            record["docs_refresco_fuente"] = "Ficha oficial PLACSP"
            print(f"  Documentos visibles en ficha: {len(found)} | nuevos: {len(added)}")
            for item in added:
                print(f"  + {item[1]} | {item[3]}")
        except Exception as exc:
            errors += 1
            print(f"  ERROR de consulta: {type(exc).__name__}: {str(exc)[:240]}", file=sys.stderr)
        if not args.dry_run:
            save_atomic(path, payload)
        if index < len(selected):
            time.sleep(0.3)

    print(f"RESULTADO: expedientes={len(selected)} | documentos_nuevos={total_added} | errores={errors}")
    if not args.dry_run:
        if errors:
            payload["docs_refresco_ultimo_error"] = now.isoformat(timespec="seconds")
        else:
            payload.pop("docs_refresco_ultimo_error", None)
        save_atomic(path, payload)
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
