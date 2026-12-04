#!/usr/bin/env python3
"""Obtiene los enlaces asociados a la fila de la sesión 3 del expediente 4835/2026."""
from html.parser import HTMLParser
from urllib.request import Request, urlopen

URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=rr9sX%2Fm%2B6hSOUi78BmzhOQ%3D%3D"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"

class RowParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_row = False
        self.row_text = []
        self.row_links = []
        self.rows = []
        self.in_anchor = False
        self.anchor_text = []
    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attrs = dict(attrs)
        if tag == "tr":
            self.in_row = True
            self.row_text, self.row_links = [], []
        elif tag == "a" and self.in_row:
            self.in_anchor = True
            self.anchor_text = []
            self.row_links.append({"href": attrs.get("href", ""), "title": attrs.get("title", "")})
    def handle_data(self, data):
        if self.in_row and data.strip():
            value = " ".join(data.split())
            self.row_text.append(value)
            if self.in_anchor and self.row_links:
                self.anchor_text.append(value)
                self.row_links[-1]["text"] = " ".join(self.anchor_text)
    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "a":
            self.in_anchor = False
        elif tag == "tr" and self.in_row:
            self.rows.append((" | ".join(self.row_text), self.row_links))
            self.in_row = False

def main():
    req = Request(URL, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml", "Accept-Language": "es-ES,es;q=0.9"})
    with urlopen(req, timeout=45) as response:
        html = response.read(10 * 1024 * 1024).decode("utf-8", "replace")
        print("HTTP_STATUS=", response.status, sep="")
        print("FINAL_URL=", response.geturl(), sep="")
    p = RowParser()
    p.feed(html)
    for i, (text, links) in enumerate(p.rows):
        if "Convocatoria mesa de contratación sesión 3".casefold() in text.casefold():
            print(f"SESSION3_ROW_INDEX={i}")
            print(f"SESSION3_ROW_TEXT={text}")
            for link in links:
                print(f"SESSION3_LINK={link}")
    print("END")
if __name__ == "__main__":
    main()
