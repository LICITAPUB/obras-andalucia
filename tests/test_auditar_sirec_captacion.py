import importlib.util
import unittest
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/"scripts"/"auditar_sirec_captacion.py"
SPEC=importlib.util.spec_from_file_location("auditar_sirec_captacion",SCRIPT)
mod=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(mod)

class SirecCaptureAuditTests(unittest.TestCase):
    def test_build_query_uses_total_amount_province_and_work_or_cpv(self):
        q=mod.build_query("29")["bool"]["must"]
        self.assertEqual(q[0],{"range":{"valorEstimado":{"gt":1_000_000}}})
        self.assertEqual(q[1],{"match":{"provinciasEjecucion":"29"}})
        self.assertEqual(q[2]["bool"]["minimum_should_match"],1)
    def test_qualifies_by_work_type_or_cpv45(self):
        base={"fechaPublicacion":"2026-12-03T10:00:00+0100","valorEstimado":2_000_000,"provinciasEjecucion":["29"]}
        self.assertTrue(mod.qualifies(dict(base,tipoContrato={"codigo":"OBRA"}),"2024-01-01"))
        self.assertTrue(mod.qualifies(dict(base,tipoContrato={"codigo":"SERV"},codigosCpv=["45247212-9"]),"2024-01-01"))
        self.assertFalse(mod.qualifies(dict(base,tipoContrato={"codigo":"SERV"},codigosCpv=["72200000-7"]),"2024-01-01"))
    def test_enforces_date_and_amount_cutoff(self):
        base={"tipoContrato":{"codigo":"OBRA"},"provinciasEjecucion":["21"]}
        self.assertFalse(mod.qualifies(dict(base,fechaPublicacion="2023-12-31",valorEstimado=2_000_000),"2024-01-01"))
        self.assertFalse(mod.qualifies(dict(base,fechaPublicacion="2024-01-01",valorEstimado=1_000_000),"2024-01-01"))
    def test_extracts_only_andalusian_province_codes(self):
        self.assertEqual(mod.source_provinces({"provinciasEjecucion":["21","29","ES"]}),["21","29"])
    def test_matches_existing_by_contract_number_or_sirec_id(self):
        data={"D":[{"id":"CONTR 2026 0000310097","u":"https://www.juntadeandalucia.es/x?idExpediente=1036598"}]}
        numbers,ids=mod.existing_keys(data)
        self.assertIn("CONTR20260000310097".replace("CONTR","CONTR"),numbers)
        self.assertIn("1036598",ids)
    def test_deduplicates_multi_province_candidate(self):
        source={"idExpediente":1,"numeroExpediente":"X","titulo":"Obra","tipoContrato":{"codigo":"OBRA","codice":"3"},"codigosCpv":[],"valorEstimado":2_000_000,"fechaPublicacion":"2026-01-01","fechaLimitePresentacion":"2026-02-01","estado":{"codigo":"PUB","nombre":"Publicado"},"lugarEjecucion":{"nombre":"Andalucía"},"provinciasEjecucion":["14","29"]}
        view=mod.candidate_view(source,{"14","29"})
        self.assertEqual(view["provincias_consulta"],["14","29"])
        self.assertEqual(view["provinciasEjecucion"],["14","29"])
        self.assertEqual(view["tipoContratoCodice"],"3")
        self.assertEqual(view["estado"]["codigo"],"PUB")
        self.assertEqual(view["fechaLimitePresentacion"],"2026-02-01")

if __name__=="__main__": unittest.main()
