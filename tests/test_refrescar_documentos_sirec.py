import importlib.util
import unittest
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/"scripts"/"refrescar_documentos_sirec.py"
SPEC=importlib.util.spec_from_file_location("refrescar_documentos_sirec",SCRIPT)
mod=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(mod)

class SirecDocumentTests(unittest.TestCase):
    def test_extracts_only_junta_id_expediente(self):
        self.assertEqual(mod.id_expediente("https://www.juntadeandalucia.es/x/detalle?idExpediente=1036598"),"1036598")
        self.assertEqual(mod.id_expediente("https://contrataciondelestado.es/detalle?idExpediente=1036598"),"")
    def test_maps_pcap_and_ppt_to_expected_document_types(self):
        pcap=mod.compact_document({"estado":"Activo","descarga":"https://www.juntadeandalucia.es/x/rest/descargar/documento/1","nombre":"PCAP.pdf","categoria":"PCAP - Pliego de Cláusulas Administrativas Particulares"})
        ppt=mod.compact_document({"estado":"Activo","descarga":"https://www.juntadeandalucia.es/x/rest/descargar/documento/2","nombre":"PPT.pdf","categoria":"PPT - Pliego de prescripciones técnicas"})
        self.assertEqual(pcap[0],"L"); self.assertEqual(ppt[0],"T")
    def test_keeps_date_category_and_name(self):
        item=mod.compact_document({"estado":"Activo","descarga":"https://www.juntadeandalucia.es/x/rest/descargar/documento/3","nombre":"Acta 1.pdf","categoria":"Actas del órgano de asistencia","fechaPublicacion":"2026-12-03T13:59:14+0100"})
        self.assertIn("2026-12-03",item[1]); self.assertIn("Actas del órgano de asistencia",item[1]); self.assertIn("Acta 1.pdf",item[1])
    def test_ignores_inactive_or_invalid_links(self):
        self.assertIsNone(mod.compact_document({"estado":"Anulado","descarga":"https://www.juntadeandalucia.es/x/rest/descargar/documento/4"}))
        self.assertIsNone(mod.compact_document({"estado":"Activo","descarga":"https://example.com/documento/4"}))
    def test_deduplicates_by_absolute_download_url(self):
        doc={"estado":"Activo","descarga":"https://www.juntadeandalucia.es/x/rest/descargar/documento/5","nombre":"Acta.pdf","categoria":"Actas"}
        existing=[mod.compact_document(doc)]
        merged,added=mod.merge_documents(existing,[doc,dict(doc,descarga="https://www.juntadeandalucia.es/x/rest/descargar/documento/6")])
        self.assertEqual(added,1); self.assertEqual(len(merged),2)
    def test_refreshes_only_after_seven_days(self):
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,12,4,tzinfo=timezone.utc)
        recent={"est":"En plazo","docs_refrescados_en":"2026-12-01T10:00:00+00:00"}
        old={"est":"En plazo","docs_refrescados_en":"2026-11-20T10:00:00+00:00"}
        self.assertFalse(mod.should_refresh(recent,now)); self.assertTrue(mod.should_refresh(old,now))

if __name__=="__main__": unittest.main()
