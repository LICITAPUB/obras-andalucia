import importlib.util
import sys
import unittest
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/"scripts"/"importar_sirec.py"
SPEC=importlib.util.spec_from_file_location("importar_sirec",SCRIPT)
mod=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(mod)

class SirecImportTests(unittest.TestCase):
    def sample(self):
        return {
            "idExpediente": "999001",
            "numeroExpediente": "CONTR 2026 0000999001",
            "titulo": "Obras de prueba en Huelva",
            "tipoContrato": {"codigo":"OBRA","codice":"3"},
            "codigosCpv": [{"codigo":"45247212-9"}],
            "valorEstimado": 1500000.129,
            "fechaPublicacion": "2026-12-03T12:00:00+0100",
            "fechaLimitePresentacion": "2026-12-20T14:00:00+0100",
            "estado": {"codigo":"EVA","nombre":"Evaluación"},
            "provinciasEjecucion": [{"codigo":"21","nombre":"Huelva"},{"codigo":"23","nombre":"Jaén"}],
            "perfilContratante": {"descripcion":"Consejería de prueba"},
            "documentos": [{"estado":"Activo","descarga":"https://www.juntadeandalucia.es/x/rest/descargar/documento/999","nombre":"Acta.pdf","categoria":"Actas del órgano de asistencia","fechaPublicacion":"2026-12-03"}],
            "lotes": [{"numeroLote": 2, "titulo": "Lote de prueba", "valorEstimado": 750000, "provinciasEjecucion": [{"codigo":"23","nombre":"Jaén"}], "lugarEjecucion": {"nombre":"Jaén"}}],
        }
    def candidate(self):
        return {
            "idExpediente":"999001",
            "numeroExpediente":"CONTR 2026 0000999001",
            "titulo":"Obras de prueba en Huelva",
            "tipoContrato":"OBRA",
            "tipoContratoCodice":"3",
            "codigosCpv":["45247212-9"],
            "valorEstimado":1500000.13,
            "fechaPublicacion":"2026-12-03T12:00:00+0100",
            "fechaLimitePresentacion":"2026-12-20T14:00:00+0100",
            "estado":{"codigo":"EVA","nombre":"Evaluación"},
            "provinciasEjecucion":["21","23"],
            "perfilContratante":{"descripcion":"Consejería de prueba"},
            "lugarEjecucion":{"nombre":"Andalucía"},
        }
    def report(self, candidate):
        return {
            "complete":True,
            "summary":{
                "unique_candidates":1,"present_in_database":0,"missing_from_database":1,
                "raw_by_province":{"21":{"province":"Huelva","rows_read":100}},
                "eligible_rows_by_province":{"21":3},"pages_by_province":{"21":1},
            },
            "missing":[candidate],
        }
    def test_qualifies_valid_detail(self):
        ok,reason=mod.detail_qualifies(self.sample(),"2024-01-01")
        self.assertTrue(ok,reason)
    def test_rejects_old_or_low_value_or_non_work(self):
        source=self.sample(); source["fechaPublicacion"]="2023-12-31"
        self.assertFalse(mod.detail_qualifies(source,"2024-01-01")[0])
        source=self.sample(); source["valorEstimado"]=999999
        self.assertFalse(mod.detail_qualifies(source,"2024-01-01")[0])
        source=self.sample(); source["tipoContrato"]={"codigo":"SERV","codice":"2"}; source["codigosCpv"]=[{"codigo":"72200000-7"}]
        self.assertFalse(mod.detail_qualifies(source,"2024-01-01")[0])
    def test_maps_status_amount_provinces_and_docs(self):
        record=mod.map_detail(self.sample(),"2026-12-04T10:00:00+01:00")
        self.assertEqual(record["k"],"SIREC-999001")
        self.assertEqual(record["est"],"En evaluación")
        self.assertEqual(record["tipo_contrato_codigo"],"3")
        self.assertEqual(record["imp"],1500000.13)
        self.assertEqual(record["prov"],"Huelva")
        self.assertEqual(record["mun"],"Varias provincias")
        self.assertEqual(record["provincias_ejecucion"],["Huelva","Jaén"])
        self.assertEqual(len(record["dc"]),1)
        self.assertEqual(record["lotes"][0]["id"],"2")
        self.assertEqual(record["lotes"][0]["imp"],750000.0)
        self.assertEqual(record["lotes"][0]["prov"],"Jaén")
    def test_imports_index_candidate_when_detail_is_unavailable(self):
        data={"D":[]}
        candidate=self.candidate()
        mod.fetch_detail=lambda sid: (_ for _ in ()).throw(RuntimeError("sin ficha"))
        result=mod.import_report(data,self.report(candidate),"2024-01-01",set(),0,"2026-12-04T10:00:00+01:00")
        self.assertEqual(result["added"],1)
        self.assertEqual(result["detail_unavailable"],1)
        self.assertEqual(result["errors"],[])
        row=data["D"][0]
        self.assertTrue(row["sirec_metadata_only"])
        self.assertTrue(row["detail_unavailable"])
        self.assertEqual(row["est"],"En evaluación")
        self.assertEqual(row["provincias_ejecucion"],["Huelva","Jaén"])
        self.assertEqual(row["mun"],"Varias provincias")
        self.assertEqual(row["dc"],[])
        self.assertTrue(data["sirec_progress"]["complete"])
        self.assertEqual(data["sirec_progress"]["records_added"],1)
        self.assertEqual(data["sirec_progress"]["raw_rows"],100)
    def test_list_metadata_overrides_inconsistent_detail(self):
        data={"D":[]}
        candidate=self.candidate()
        source=self.sample()
        source["valorEstimado"]=900000
        source["fechaPublicacion"]="2023-12-31"
        source["provinciasEjecucion"]=[]
        mod.fetch_detail=lambda sid:source
        result=mod.import_report(data,self.report(candidate),"2024-01-01",set(),0,"2026-12-04T10:00:00+01:00")
        self.assertEqual(result["added"],1)
        row=data["D"][0]
        self.assertEqual(row["imp"],1500000.13)
        self.assertTrue(row["up"].startswith("2026-12-03"))
        self.assertEqual(row["prov"],"Huelva")
        self.assertFalse(row["detail_unavailable"])
        self.assertEqual(row["detail_number_mismatch"],False)
    def test_rejects_overwrite_of_source_path(self):
        with self.assertRaises(ValueError):
            mod.validate_paths(Path("/tmp/base.json"),Path("/tmp/base.json"))
        mod.validate_paths(Path("/tmp/base.json"),Path("/tmp/copia.json"))
    def test_updates_dataset_metadata_after_import(self):
        data={"D":[],"info":"old","updated":"01/01/2026"}
        report={"missing":[{"idExpediente":"999001","numeroExpediente":"CONTR 2026 0000999001"}]}
        mod.fetch_detail=lambda sid:self.sample()
        result=mod.import_report(data,report,"2024-01-01",set(),0,"2026-12-04T10:00:00+01:00")
        self.assertEqual(result["added"],1)
        self.assertEqual(data["updated"],"04/12/2026")
        self.assertIn("PLACSP + SIREC",data["info"])
        self.assertIn("1 licitaciones",data["info"])
    def test_existing_keys_normalization(self):
        data={"D":[{"id":"CONTR 2026 0000999001","u":"https://www.juntadeandalucia.es/x?idExpediente=999001"}]}
        report={"missing":[{"idExpediente":"999001","numeroExpediente":"CONTR 2026 0000999001"}]}
        mod.fetch_detail=lambda sid:self.sample()
        result=mod.import_report(data,report,"2024-01-01",set(),0,"2026-12-04T10:00:00+01:00")
        self.assertEqual(result["added"],0)
        self.assertEqual(result["skipped"],1)

if __name__=="__main__": unittest.main()
