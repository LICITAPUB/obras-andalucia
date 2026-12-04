#!/usr/bin/env python3
"""Segunda pasada de diagnóstico HTTP de solo lectura para el expediente 4835/2026."""
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=rr9sX%2Fm%2B6hSOUi78BmzhOQ%3D%3D"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"

def main():
    req = Request(URL, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        "Cache-Control": "no-cache",
    })
    try:
        with urlopen(req, timeout=45) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
            print("HTTP_STATUS=", response.status, sep="")
            print("FINAL_URL=", response.geturl(), sep="")
            print("CONTENT_TYPE=", response.headers.get("Content-Type", ""), sep="")
            print("SERVER=", response.headers.get("Server", ""), sep="")
            print("HTML_BYTES=", len(raw), sep="")
            print("BODY_PREVIEW=", repr(raw[:2000].decode("utf-8", "replace")), sep="")
    except HTTPError as exc:
        body = exc.read(2000).decode("utf-8", "replace")
        print("HTTP_ERROR=", exc.code, sep="")
        print("BODY_PREVIEW=", repr(body), sep="")
    except (URLError, TimeoutError, OSError) as exc:
        print("CONNECTION_ERROR=", type(exc).__name__, str(exc), sep="")

if __name__ == "__main__":
    main()
