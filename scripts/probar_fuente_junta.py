#!/usr/bin/env python3
"""Sondeo de solo lectura de fichas SIREC para localizar enlaces documentales."""
import re
import json
import urllib.error
import urllib.request
from urllib.parse import urljoin
from html.parser import HTMLParser

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36"
URLS = {
    "CONTR 2026 0000310097": "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc_sirec/perfiles-licitaciones/detalle-licitacion.jsf?idExpediente=1036598",
    "CONTR 2025 0000568996": "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc_sirec/perfiles-licitaciones/detalle-licitacion.jsf?idExpediente=935504",
}

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.scripts = []
        self.forms = []
        self.current = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "a":
            self.current = {"href": attrs.get("href", ""), "text": ""}
            self.links.append(self.current)
        elif tag.lower() == "script" and attrs.get("src"):
            self.scripts.append(attrs["src"])
        elif tag.lower() == "form":
            self.forms.append({"action": attrs.get("action", ""), "method": attrs.get("method", "")})
    def handle_data(self, data):
        if self.current and data.strip():
            self.current["text"] += " " + " ".join(data.split())
    def handle_endtag(self, tag):
        if tag.lower() == "a":
            self.current = None

def main():
    # Consulta inicial del índice de búsqueda, sin filtrar ni escribir datos.
    list_url = "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc-front-publico/elastic/sirec_pdc_expedientes/_search?pretty"
    list_payload = json.dumps({"query": {"match_all": {}}, "size": 5, "sort": [{"fechaPublicacion": {"order": "desc"}}]}).encode("utf-8")
    list_req = urllib.request.Request(list_url, data=list_payload, headers={
        "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
        "Origin": "https://www.juntadeandalucia.es",
    }, method="POST")
    try:
        with urllib.request.urlopen(list_req, timeout=60) as response:
            list_data = json.loads(response.read(8 * 1024 * 1024).decode("utf-8", "replace"))
        hits = list_data.get("hits", {}).get("hits", [])
        print(f"\n=== ÍNDICE DE EXPEDIENTES SIREC: hits={len(hits)} total={list_data.get('hits',{}).get('total')} ===")
        for hit in hits:
            source = hit.get("_source", {})
            print("LIST_ITEM |", json.dumps({k: source.get(k) for k in (
                "idExpediente", "numeroExpediente", "titulo", "tipoContrato", "codigosCpv",
                "importeLicitacion", "valorEstimado", "fechaPublicacion", "lugarEjecucion",
                "provinciasEjecucion", "perfilContratante")}, ensure_ascii=False)[:2200])
        provinces = ["04", "11", "14", "18", "21", "23", "29", "41"]
        queries = {
            "id_conocido": {"bool": {"must": [{"match": {"_id": "1036598"}}]}},
            "tipo_OBRA": {"bool": {"must": [{"match": {"tipoContrato.codigo": "OBRA"}}]}},
            "importe_gt_1m": {"bool": {"must": [{"range": {"valorEstimado": {"gt": 1000000}}}]}},
            "provincia_21": {"bool": {"must": [{"match": {"provinciasEjecucion": "21"}}]}},
            "obras_huelva": {"bool": {"must": [
                {"match": {"tipoContrato.codigo": "OBRA"}},
                {"range": {"valorEstimado": {"gt": 1000000}}},
                {"match": {"provinciasEjecucion": "21"}}
            ]}},
            "cpv_exacto": {"bool": {"must": [{"match": {"codigosCpv": "45247212-9"}}]}},
            "cpv_query_string_45": {"bool": {"must": [{"query_string": {"query": "45*", "fields": ["codigosCpv"]}}]}},
            "fecha_antes_2024": {"bool": {"must": [{"range": {"fechaPublicacion": {"lte": "2023-12-31"}}}]}},
        }
        for code in provinces:
            queries[f"obras_tipo_cpv_prov_{code}"] = {"bool": {"must": [
                {"range": {"valorEstimado": {"gt": 1000000}}},
                {"match": {"provinciasEjecucion": code}},
                {"bool": {"should": [
                    {"match": {"tipoContrato.codigo": "OBRA"}},
                    {"query_string": {"query": "45*", "fields": ["codigosCpv"]}}
                ], "minimum_should_match": 1}}
            ]}}
        for label, query in queries.items():
            body = json.dumps({"query": query, "size": 5, "sort": [{"fechaPublicacion": {"order": "desc"}}]}).encode("utf-8")
            req = urllib.request.Request(list_url, data=body, headers={
                "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
                "Origin": "https://www.juntadeandalucia.es",
            }, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=60) as response:
                    result = json.loads(response.read(8 * 1024 * 1024).decode("utf-8", "replace"))
                total = result.get("hits", {}).get("total")
                found = result.get("hits", {}).get("hits", [])
                print(f"QUERY_RESULT[{label}] total={total} returned={len(found)}")
                for hit in found[:5]:
                    source = hit.get("_source", {})
                    print(f"QUERY_ITEM[{label}] |", json.dumps({k: source.get(k) for k in (
                        "idExpediente", "numeroExpediente", "titulo", "tipoContrato", "codigosCpv",
                        "valorEstimado", "fechaPublicacion", "provinciasEjecucion")}, ensure_ascii=False)[:1800])
            except urllib.error.HTTPError as query_exc:
                try:
                    detail = query_exc.read(3000).decode("utf-8", "replace")
                except Exception:
                    detail = ""
                print(f"QUERY_ERROR[{label}] HTTP {query_exc.code}: {detail[:3000]}")
            except Exception as query_exc:
                print(f"QUERY_ERROR[{label}] {type(query_exc).__name__}: {query_exc}")
    except Exception as list_exc:
        print(f"LIST_API_ERROR {type(list_exc).__name__}: {list_exc}")

    for expediente, url in URLS.items():
        print(f"\n=== {expediente} ===")
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*"})
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                raw = response.read(8 * 1024 * 1024)
                final_url = response.geturl()
                content_type = response.headers.get("Content-Type", "")
                status = response.status
            html = raw.decode("utf-8", "replace")
            parser = Links()
            parser.feed(html)
            print(f"HTTP={status} content_type={content_type} bytes={len(raw)}")
            print(f"URL final: {final_url}")
            matches = [x for x in parser.links if re.search(r"document|anuncio|descarg|pdf|adjunt|GetDocumentByIdServlet", x["href"] + " " + x["text"], re.I)]
            print(f"Enlaces totales={len(parser.links)}; posibles documentales={len(matches)}")
            for item in matches[:80]:
                print(f"LINK | {item['text'].strip()[:180]} | {item['href']}")
            print(f"Scripts={len(parser.scripts)}")
            for src in parser.scripts[:30]:
                print("SCRIPT |", src)
            print(f"Forms={parser.forms[:15]}")
            for src in parser.scripts:
                if "/main." not in src:
                    continue
                js_url = urljoin(final_url, src)
                try:
                    js_req = urllib.request.Request(js_url, headers={"User-Agent": UA})
                    with urllib.request.urlopen(js_req, timeout=60) as js_response:
                        bundle = js_response.read(15 * 1024 * 1024).decode("utf-8", "replace")
                    strings = re.findall(r"""["']([^"']{1,240})["']""", bundle)
                    hits = sorted({x for x in strings if x.startswith("/") and re.search(r"api|document|anuncio|licit|expediente|perfil|descargar|publicacion|contrat", x, re.I)})
                    print(f"JS_BUNDLE bytes={len(bundle)} rutas_candidatas={len(hits)}")
                    for hit in hits[:220]:
                        print("JS_ROUTE |", hit[:240])
                    for term in ("P4_entorno", "obtenerDetalleLicitacion", "getDetalleLicitacion", "sirec_pdc_expedientes/_search", "getRssContrPub", "postRssContratacionPublica", "getData", "documento", "descargar"):
                        positions = [m.start() for m in re.finditer(re.escape(term), bundle, re.I)]
                        for pos in positions[:3]:
                            print(f"JS_CONTEXT[{term}] |", bundle[max(0,pos-700):pos+1500])
                except Exception as js_exc:
                    print(f"JS_ERROR {type(js_exc).__name__}: {js_exc}")
            # API pública de detalle descubierta en el bundle Angular.
            expediente_id = url.split("idExpediente=")[-1]
            api_url = "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc-front-publico/elastic/sirec_pdc_expedientes_details/_search?pretty"
            payload = json.dumps({"query": {"match": {"_id": expediente_id}}}).encode("utf-8")
            api_req = urllib.request.Request(api_url, data=payload, headers={
                "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
                "Origin": "https://www.juntadeandalucia.es", "Referer": final_url,
            }, method="POST")
            try:
                with urllib.request.urlopen(api_req, timeout=60) as api_response:
                    api_data = json.loads(api_response.read(8 * 1024 * 1024).decode("utf-8", "replace"))
                hits = api_data.get("hits", {}).get("hits", [])
                print(f"DETAIL_API hits={len(hits)}")
                if hits:
                    source = hits[0].get("_source", {})
                    print("DETAIL_KEYS |", sorted(source.keys()))
                    for key in ("numeroExpediente", "titulo", "tipoContrato", "codigosCpv", "provinciasEjecucion",
                                "importeLicitacion", "valorEstimado", "fechaPublicacion", "fechaLimitePresentacion",
                                "lugarEjecucion", "presupuesto", "anuncios", "documentos"):
                        value = source.get(key)
                        if isinstance(value, list):
                            print(f"DETAIL_FIELD[{key}] count={len(value)}")
                            for item in value[:12]:
                                print(f"DETAIL_ITEM[{key}] |", json.dumps(item, ensure_ascii=False)[:1200])
                        elif value is not None:
                            print(f"DETAIL_FIELD[{key}] |", json.dumps(value, ensure_ascii=False)[:1600])
            except Exception as api_exc:
                print(f"DETAIL_API_ERROR {type(api_exc).__name__}: {api_exc}")
            if not matches:
                for term in ("document", "anuncio", "adjunt", "licitacion"):
                    p = html.lower().find(term)
                    if p >= 0:
                        print(f"HTML[{term}] | {html[max(0,p-180):p+420].replace(chr(10),' ')[:600]}")
        except Exception as exc:
            print(f"ERROR {type(exc).__name__}: {exc}")

if __name__ == "__main__":
    main()
