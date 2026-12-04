#!/usr/bin/env python3
"""Extrae las filas de documentos de la ficha PLACSP 4835/2026, solo lectura."""
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=rr9sX%2Fm%2B6hSOUi78BmzhOQ%3D%3D"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"

class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_row = False
        self.parts = []
        self.rows = []
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "tr":
            self.in_row = True
            self.parts = []
    def handle_data(self, data):
        if self.in_row and data.strip():
            self.parts.append(" ".join(data.split()))
    def handle_endtag(self, tag):
        if tag.lower() == "tr" and self.in_row:
            value = " | ".join(self.parts)
            if value:
                self.rows.append(value)
            self.in_row = False

def main():
    req = Request(URL, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml", "Accept-Language": "es-ES,es;q=0.9"})
    try:
        with urlopen(req, timeout=45) as response:
            html = response.read(10 * 1024 * 1024).decode("utf-8", "replace")
            print("HTTP_STATUS=", response.status, sep="")
            print("FINAL_URL=", response.geturl(), sep="")
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        print("FETCH_ERROR=", repr(exc), sep="")
        return
    p = Rows()
    p.feed(html)
    print("TABLE_ROWS=", len(p.rows), sep="")
    for i, row in enumerate(p.rows):
        low = row.casefold()
        if any(term in low for term in ("documento", "mesa", "convocatoria", "03/12/2026", "03/12/26", "2026-12-03")):
            print(f"ROW[{i}]={row[:2500]}")
    print("TOTAL_MESA_MENTIONS=", sum("mesa" in x.casefold() for x in p.rows), sep="")
    print("TOTAL_CONVOCATORIA_MENTIONS=", sum("convocatoria" in x.casefold() for x in p.rows), sep="")

if __name__ == "__main__":
    main()
