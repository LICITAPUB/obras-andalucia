import importlib.util,unittest,xml.etree.ElementTree as ET
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/"scripts"/"auditar_captacion.py"
SPEC=importlib.util.spec_from_file_location("auditar_captacion",SCRIPT)
audit=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(audit)
def entry(type_code="3",cpv="",province="ES617",estimated="1200000",lot_amount="0",updated="2026-11-30T10:00:00Z"):
 cpv_xml=f"<cbc:ItemClassificationCode>{cpv}</cbc:ItemClassificationCode>" if cpv else ""
 location=f"<cac:RealizedLocation><cbc:CountrySubentityCode>{province}</cbc:CountrySubentityCode><cac:Address><cbc:CityName>Coín</cbc:CityName></cac:Address></cac:RealizedLocation>" if province else ""
 lot=""
 if lot_amount!="0": lot=f"""<ProcurementProjectLot><ID>1</ID><ProcurementProject><BudgetAmount><TaxExclusiveAmount>{lot_amount}</TaxExclusiveAmount></BudgetAmount><RealizedLocation><CountrySubentityCode>ES617</CountrySubentityCode><Address><CityName>Coín</CityName></Address></RealizedLocation></ProcurementProject></ProcurementProjectLot>"""
 return ET.fromstring(f"""<entry xmlns="http://www.w3.org/2005/Atom" xmlns:cac="urn:test:cac" xmlns:cbc="urn:test:cbc"><id>https://example.test/20716093</id><updated>{updated}</updated><ContractFolderStatus><ContractFolderID>4835/2026</ContractFolderID><ProcurementProject><Name>Puente sobre el río Pereilas</Name><TypeCode>{type_code}</TypeCode>{cpv_xml}{location}<BudgetAmount><EstimatedOverallContractAmount>{estimated}</EstimatedOverallContractAmount><TaxExclusiveAmount>0</TaxExclusiveAmount></BudgetAmount></ProcurementProject>{lot}</ContractFolderStatus></entry>""")
class IndependentAuditTests(unittest.TestCase):
 def test_detects_qualifying_tender(self):
  x=audit.assess(entry()); self.assertTrue(x["matches"]); self.assertEqual(x["key"],"20716093"); self.assertEqual(x["contract_id"],"4835/2026"); self.assertEqual(x["province"],"Málaga")
 def test_falls_back_to_unique_lot_province_and_amount(self):
  x=audit.assess(entry(province="",estimated="0",lot_amount="1250000")); self.assertTrue(x["matches"]); self.assertEqual(x["province"],"Málaga"); self.assertEqual(x["city"],"Coín"); self.assertEqual(x["amount_basis"],"suma_lotes")
 def test_cpv_45_is_also_a_work_candidate(self): self.assertTrue(audit.assess(entry(type_code="2",cpv="45221100-3"))["matches"])
 def test_rejects_non_work_contract(self):
  x=audit.assess(entry(type_code="2",cpv="30200000-1")); self.assertFalse(x["matches"]); self.assertIn("no_es_obra_typecode_ni_cpv",x["reasons"])
 def test_flags_amount_conflict_for_manual_review(self):
  x=audit.assess(entry(estimated="900000",lot_amount="1200000")); self.assertFalse(x["matches"]); self.assertTrue(x["possible_amount_conflict"])
 def test_respects_historical_cutoff(self):
  x=audit.assess(entry(updated="2023-12-31T23:59:59Z")); self.assertFalse(x["matches"]); self.assertIn("fuera_corte_fecha",x["reasons"])
if __name__=="__main__": unittest.main()
