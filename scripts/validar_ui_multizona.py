#!/usr/bin/env python3
"""Validación estática del soporte de expedientes con varias provincias."""
import re, subprocess, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def inline_scripts(path: Path):
    html=path.read_text(encoding="utf-8")
    return re.findall(r"<script\b(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script\s*>",html,re.I|re.S)

def validate(path: Path):
    scripts=inline_scripts(path)
    if not scripts:
        raise AssertionError(f"No se encontró JavaScript inline en {path.name}")
    for index,source in enumerate(scripts):
        with tempfile.NamedTemporaryFile("w",suffix=".js",encoding="utf-8",delete=False) as tmp:
            tmp.write(source)
            temp=Path(tmp.name)
        try:
            subprocess.run(["node","--check",str(temp)],check=True,capture_output=True,text=True)
        except subprocess.CalledProcessError as exc:
            raise AssertionError(f"JavaScript inválido en {path.name}: {exc.stderr}") from exc
        finally:
            temp.unlink(missing_ok=True)
    return len(scripts)

def main():
    index=(ROOT/"index.html").read_text(encoding="utf-8")
    detail=(ROOT/"detalle.html").read_text(encoding="utf-8")
    required=[
        ("filtro provincial multizona","d.provincias_ejecucion.indexOf(p)>=0" in index),
        ("barras con reparto por lotes","lotAmounts" in index),
        ("exportación CSV de provincias","Provincias de ejecución" in index),
        ("ficha de detalle multizona","Varias provincias:" in detail),
        ("panel independiente de contadores SIREC",'id="sirecPanel"' in index and "function renderSirecProgress" in index),
        ("acceso de demostración retirado",'href="detalle.html?demo=1"' not in index and "side-demo" not in index),
    ]
    for label,ok in required:
        print(("OK" if ok else "ERROR")+" | "+label)
    if not all(ok for _,ok in required):
        raise SystemExit(1)
    print("JavaScript inline válido:",validate(ROOT/"index.html"),"bloque(s) en index.html y",validate(ROOT/"detalle.html"),"en detalle.html")

if __name__=="__main__":
    main()
