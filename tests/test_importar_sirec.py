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
