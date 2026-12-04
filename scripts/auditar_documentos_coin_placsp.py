#!/usr/bin/env python3
"""Inspecciona en solo lectura el HTML oficial de PLACSP para 4835/2026."""
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import re

URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=rr9sX%2Fm%2B6hSOUi78BmzhOQ%3D%3D"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"

class Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current = None
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            d = dict(attrs)
            self.current = [d.get("href", ""), []]
    def handle_data(self, data):
        if self.current is not None:
            self.current[1].append(data)
    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            href, parts = self.current
            self.links.append((" ".join(" ".join(parts).split()), href))
            self.current = None

def main():
    req = Request(URL, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    })
    try:
        with urlopen(req, timeout=45) as response:
            html = response.read(10 * 1024 * 1024).decode("utf-8", "replace")
            print("HTTP_STATUS=", response.status, sep="")
            print("FINAL_URL=", response.geturl(), sep="")
            print("HTML_CHARS=", len(html), sep="")
    except HTTPError as exc:
        print("HTTP_ERROR=", exc.code, sep="")
        print("BODY=", exc.read(2000).decode("utf-8", "replace"))
        return
    except (URLError, TimeoutError, OSError) as exc:
        print("CONNECTION_ERROR=", type(exc).__name__, str(exc), sep="")
        return

    p = Parser()
    p.feed(html)
    print("ANCHORS=", len(p.links), sep="")
    relevant = [(label, href) for label, href in p.links
                if any(t in (label + " " + href).casefold()
                       for t in ("convocatoria", "mesa de contratación", "documentidparam", "getdocumentsbyid"))]
    print("RELEVANT_ANCHORS=", len(relevant), sep="")
    for label, href in relevant:
        print("ANCHOR |", label[:250], "|", href[:1400])

    low = html.casefold()
    terms = ("convocatoria mesa de contratación sesión 3",
             "convocatoria mesa de contratación sesión 2",
             "generaldocument", "getdocumentbyidservlet", "documentidparam",
             "convocatoria mesa")
    for term in terms:
        positions = [m.start() for m in re.finditer(re.escape(term), low)][:5]
        print(f"TERM[{term}]_COUNT={low.count(term)}")
        for pos in positions:
            snippet = " ".join(html[max(0, pos-300):pos+1000].split())
            print(f"SNIPPET[{term}]={snippet[:1300]}")

if __name__ == "__main__":
    main()
