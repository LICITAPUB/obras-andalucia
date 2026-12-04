#!/usr/bin/env python3
"""Inspección de detalle de candidatos ausentes en la auditoría SIREC."""
import json, urllib.request

API = "https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc-front-publico/elastic/sirec_pdc_expedientes_details/_search?pretty"
UA = "LICITAPUB-SIREC-candidate-check/1.0"
CANDIDATES = {
    "CONTR 2021 0000924573": "411341",
    "CONTR 2026 0000048095": "1009408",
    "CONTR 2024 0000887491": "766165",
    "CONTR 2025 0000563714": "933329",
    "CONTR 2025 0000568996 (referencia con lotes)": "935504",
}

def main():
    for contract, expediente_id in CANDIDATES.items():
        body=json.dumps({"query":{"match":{"_id":expediente_id}}}).encode()
        req=urllib.request.Request(API,data=body,headers={
            "User-Agent":UA,"Accept":"application/json","Content-Type":"application/json",
            "Origin":"https://www.juntadeandalucia.es"
        },method="POST")
        with urllib.request.urlopen(req,timeout=60) as response:
            payload=json.loads(response.read(8*1024*1024).decode("utf-8","replace"))
        hits=payload.get("hits",{}).get("hits",[])
        if not hits:
            print(f"NO_DETAIL | {contract} | {expediente_id}")
            continue
        source=hits[0].get("_source",{})
        print(f"\n=== {contract} | idExpediente={expediente_id} ===")
        for key in ("numeroExpediente","titulo","tipoContrato","codigosCpv","valorEstimado",
                    "importeLicitacion","fechaPublicacion","fechaLimitePresentacion","estado",
                    "situacion","lugarEjecucion","provinciasEjecucion","perfilContratante",\n                    "lotes","lotesContrato","lotesContratacion","municipiosEjecucion"):
            if key in source:
                print(f"{key} |",json.dumps(source[key],ensure_ascii=False)[:2200])
        print("anuncios_count |",len(source.get("anuncios") or []))
        print("documentos_count |",len(source.get("documentos") or []))
        for doc in (source.get("documentos") or [])[-3:]:
            print("LATEST_DOC |",json.dumps({k:doc.get(k) for k in ("id","nombre","categoria","fechaPublicacion","estado","descarga")},ensure_ascii=False)[:1800])

if __name__=="__main__":
    main()
