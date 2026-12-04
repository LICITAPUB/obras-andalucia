#!/usr/bin/env python3
"""Diagnóstico de solo lectura de los documentos publicados en el expediente 4835/2026.

No descarga ni modifica el histórico de LICITAPUB. Consulta la ficha pública
de PLACSP y deja en el log los enlaces/nombres de documentos que expone.
"""
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=rr9sX%2Fm%2B6hSOUi78BmzhOQ%3D%3D"
UA = "LICITAPUB-audit/1.0 (read-only document diagnostics)"
MAX_BYTES = 10 * 1024 * 1024


class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            attrs = dict(attrs)
            self.current = [attrs.get("href", ""), []]

    def handle_data(self, data):
        if self.current is not None:
            self.current[1].append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            href, parts = self.current
            self.links.append((" ".join(" ".join(parts).split()), href))
            self.current = None


def main():
    req = Request(URL, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
    try:
        with urlopen(req, timeout=45) as response:
            status = response.status
            final_url = response.geturl()
            content_type = response.headers.get("Content-Type", "")
            raw = response.read(MAX_BYTES + 1)
    except HTTPError as exc:
        print(f"PLACSP_HTTP_ERROR={exc.code}")
        print(f"DETAIL={str(exc)[:500]}")
        return
    except (URLError, TimeoutError, OSError) as exc:
        print(f"PLACSP_CONNECTION_ERROR={type(exc).__name__}: {exc}")
        return

    if len(raw) > MAX_BYTES:
        print(f"PLACSP_RESPONSE_TOO_LARGE>{MAX_BYTES}")
        return

    html = raw.decode("utf-8", "replace")
    parser = AnchorParser()
    parser.feed(html)
    print(f"HTTP_STATUS={status}")
    print(f"FINAL_URL={final_url}")
    print(f"CONTENT_TYPE={content_type}")
    print(f"HTML_BYTES={len(raw)}")
    print(f"ANCHORS_FOUND={len(parser.links)}")

    relevant = [
        (label, href) for label, href in parser.links
        if any(term in (label + " " + href).casefold()
               for term in ("convocatoria", "mesa de contratación", "documentidparam", "getdocumentsbyid"))
    ]
    print(f"DOCUMENT_LINKS_FOUND={len(relevant)}")
    for label, href in relevant:
        print(f"DOCUMENT | {label[:240]} | {href[:1200]}")

    lowered = html.casefold()
    for term in ("convocatoria mesa de contratación sesión 3", "convocatoria mesa de contrataci", "generaldocument"):
        pos = lowered.find(term)
        print(f"HTML_HAS[{term}]={pos >= 0}")
        if pos >= 0:
            snippet = " ".join(html[max(0, pos - 350):pos + 900].split())
            print(f"HTML_SNIPPET[{term}]={snippet[:1300]}")


if __name__ == "__main__":
    main()
