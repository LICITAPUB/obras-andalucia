#!/usr/bin/env python3
"""Auditor independiente de captación PLACSP. Solo lectura: no altera datos ni cursores."""
from __future__ import annotations
import argparse,csv,json,re,time,unicodedata,urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation,ROUND_HALF_UP
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FEEDS={"perfiles":"https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom","agregadas":"https://contrataciondelestado.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom"}
CUTOFF="2024-01-01"; LIMIT=Decimal("1000000.00")
PROVINCES={"ES611":"Almería","ES612":"Cádiz","ES613":"Córdoba","ES614":"Granada","ES615":"Huelva","ES616":"Jaén","ES617":"Málaga","ES618":"Sevilla"}
PROVINCE_NAMES={"almeria":"Almería","cadiz":"Cádiz","cordoba":"Córdoba","granada":"Granada","huelva":"Huelva","jaen":"Jaén","malaga":"Málaga","sevilla":"Sevilla"}
UA="LICITAPUB-auditoria-captacion/1.0 (datos abiertos)"
def norm(s):
 s=unicodedata.normalize("NFD",s or "")
 return re.sub(r"[^a-z0-9]+"," ","".join(c for c in s if unicodedata.category(c)!="Mn").lower()).strip()
def direct(node,name):
 if node is None: return []
 return [x for x in list(node) if x.tag.rsplit("}",1)[-1]==name]
def descendants(node,name):
 return [x for x in node.iter() if x is not node and x.tag.rsplit("}",1)[-1]==name] if node is not None else []
def val(node,name,deep=False):
 found=descendants(node,name) if deep else direct(node,name)
 return (found[0].text or "").strip() if found else ""
def money(s):
 raw=(s or "0").strip().replace(",",".")
 if not re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)",raw): return Decimal("0.00")
 try: return Decimal(raw).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
 except (InvalidOperation,ValueError): return Decimal("0.00")
def province_city(loc):
 if loc is None: return "",""
 code=val(loc,"CountrySubentityCode")
 province=PROVINCES.get(code[:5],"") if code.startswith("ES61") else ""
 if not province: province=PROVINCE_NAMES.get(norm(val(loc,"CountrySubentity")),"")
 return province,val(loc,"CityName",True)
def assess(entry):
 contract=next(iter(direct(entry,"ContractFolderStatus")),None)
 project=next(iter(direct(contract,"ProcurementProject")),None)
 if contract is None or project is None: return {"matches":False,"reasons":["sin_contrato_o_proyecto"]}
 reasons=[]; updated=val(entry,"updated")
 if not updated or updated[:10]<CUTOFF: reasons.append("fuera_corte_fecha")
 type_code=val(project,"TypeCode")
 cpvs=[(x.text or "").strip() for x in descendants(project,"ItemClassificationCode") if (x.text or "").strip()]
 if type_code!="3" and not any(x.startswith("45") for x in cpvs): reasons.append("no_es_obra_typecode_ni_cpv")
 lots=[]
 for lot in direct(contract,"ProcurementProjectLot"):
  lp=next(iter(direct(lot,"ProcurementProject")),None)
  if lp is None: continue
  budget=next(iter(direct(lp,"BudgetAmount")),None); loc=next(iter(direct(lp,"RealizedLocation")),None)
  prov,city=province_city(loc)
  lots.append({"amount":money(val(budget,"TaxExclusiveAmount") or val(budget,"TotalAmount")),"province":prov,"city":city})
 loc=next(iter(direct(project,"RealizedLocation")),None); province,city=province_city(loc)
 if not province:
  ps={x["province"] for x in lots if x["province"]}
  if len(ps)==1: province=next(iter(ps))
 if not city:
  cs={x["city"] for x in lots if x["province"]==province and x["city"]}
  if len(cs)==1: city=next(iter(cs))
 if province not in PROVINCES.values(): reasons.append("sin_provincia_andaluza_ejecucion")
 budget=next(iter(direct(project,"BudgetAmount")),None)
 estimated=money(val(budget,"EstimatedOverallContractAmount"))
 lot_values=[x["amount"] for x in lots]; lot_sum=sum(lot_values,Decimal("0.00")).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
 tax=money(val(budget,"TaxExclusiveAmount")); total=money(val(budget,"TotalAmount"))
 if estimated>0: selected,basis=estimated,"EstimatedOverallContractAmount"
 elif lot_values and all(x>0 for x in lot_values): selected,basis=lot_sum,"suma_lotes"
 elif tax>0: selected,basis=tax,"TaxExclusiveAmount"
 else: selected,basis=total,"TotalAmount"
 if selected<=LIMIT: reasons.append("importe_no_supera_1m")
 key=re.sub(r"^.*/","",val(entry,"id")); contract_id=val(contract,"ContractFolderID")
 if not key or not contract_id: reasons.append("sin_identificador")
 return {"matches":not reasons,"reasons":reasons,"key":key,"contract_id":contract_id,"title":val(project,"Name"),
  "updated":updated,"type_code":type_code,"cpvs":cpvs,"province":province,"city":city,"amount":float(selected),
  "amount_basis":basis,"estimated_amount":float(estimated),"lots_amount_sum":float(lot_sum),
  "possible_amount_conflict":lot_sum>LIMIT and selected<=LIMIT}
def fetch_feed(url):
 req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/atom+xml, application/xml"})
 with urllib.request.urlopen(req,timeout=120) as response: return ET.fromstring(response.read())
def next_url(root):
 for x in descendants(root,"link"):
  if x.get("rel")=="next" and x.get("href"): return x.get("href")
 return ""
def scan(name,start,max_pages):
 url=start; pages=seen=matched=0; rejected=Counter(); candidates={}; conflicts=[]; errors=[]; cutoff=False
 while url and pages<max_pages:
  try: root=fetch_feed(url)
  except Exception as exc: errors.append(f"{type(exc).__name__}: {exc}"); break
  pages+=1; entries=descendants(root,"entry"); seen+=len(entries); dates=[]
  for entry in entries:
   item=assess(entry)
   if item.get("updated"): dates.append(item["updated"])
   if item.get("possible_amount_conflict"): conflicts.append(item)
   if item["matches"]:
    matched+=1; key=item["key"]; previous=candidates.get(key)
    if previous is None or item["updated"]>previous["updated"]: item["source_feed"]=name; candidates[key]=item
   else: rejected.update(item.get("reasons",[]))
  newest=max(dates,default="")
  if newest and newest[:10]<CUTOFF: cutoff=True; break
  url=next_url(root)
  if url: time.sleep(0.15)
 return {"pages":pages,"entries_seen":seen,"matching_entries":matched,"unique_candidates":len(candidates),"candidates":candidates,
  "rejected_reasons":dict(rejected),"possible_amount_conflicts":conflicts,"errors":errors,"complete":not url or cutoff,
  "stopped_at_page_limit":bool(url and pages>=max_pages)}
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--data",type=Path,default=ROOT/"data"/"obras.json")
 parser.add_argument("--max-pages-per-feed",type=int,default=1500)
 parser.add_argument("--out",type=Path,default=ROOT/"audit-output")
 args=parser.parse_args()
 if args.max_pages_per_feed<1: parser.error("--max-pages-per-feed debe ser mayor que cero")
 data=json.loads(args.data.read_text(encoding="utf-8"))
 existing={str(x.get("k")):x for x in data.get("D",[]) if x.get("k")}
 feeds={}; all_candidates={}
 for name,url in FEEDS.items():
  print(f"Auditoría independiente: {name}",flush=True); result=scan(name,url,args.max_pages_per_feed)
  feeds[name]={k:v for k,v in result.items() if k!="candidates"}
  for key,item in result["candidates"].items():
   old=all_candidates.get(key)
   if old is None or item["updated"]>old["updated"]: all_candidates[key]=item
  print(f" páginas={result['pages']} entradas={result['entries_seen']} coincidencias={result['matching_entries']} únicos={result['unique_candidates']}",flush=True)
 missing=[]; present=[]
 for key,item in all_candidates.items():
  row=dict(item)
  if key in existing: row["database_updated"]=existing[key].get("up",""); row["database_contract_id"]=existing[key].get("id",""); present.append(row)
  else: missing.append(row)
 report={"generated_at":datetime.now(timezone.utc).isoformat(),"cutoff":CUTOFF,"minimum_amount_eur_exclusive":float(LIMIT),
  "criteria":["TypeCode=3 o CPV 45","ejecución en Andalucía","importe total > 1.000.000 €","updated desde 2024-01-01"],
  "database":{"file":str(args.data),"records":len(existing),"updated":data.get("updated"),"info":data.get("info")},
  "production_telemetry_snapshot":data.get("placsp_progress",{}),"feeds":feeds,
  "independent_scan":{"unique_source_candidates":len(all_candidates),"already_in_database":len(present),"missing_from_database":len(missing),
   "possible_amount_conflicts":sum(len(x.get("possible_amount_conflicts",[])) for x in feeds.values()),
   "scan_complete":all(x.get("complete") for x in feeds.values())},"missing":missing}
 args.out.mkdir(parents=True,exist_ok=True)
 (args.out/"auditoria-captacion.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
 fields=["key","contract_id","title","province","city","amount","amount_basis","updated","source_feed","type_code","cpvs"]
 with (args.out/"expedientes-no-capturados.csv").open("w",encoding="utf-8-sig",newline="") as handle:
  writer=csv.DictWriter(handle,fieldnames=fields,extrasaction="ignore"); writer.writeheader()
  for row in missing: row=dict(row); row["cpvs"]=" | ".join(row.get("cpvs",[])); writer.writerow(row)
 summary=report["independent_scan"]
 print(f"RESULTADO: candidatos={summary['unique_source_candidates']}; capturados={summary['already_in_database']}; ausentes={summary['missing_from_database']}; completo={summary['scan_complete']}")
 print(f"Informe: {args.out/'auditoria-captacion.json'}")
 return 0 if summary["scan_complete"] and not any(x.get("errors") for x in feeds.values()) else 2
if __name__=="__main__": raise SystemExit(main())
