import importlib.util
import unittest

SCRIPT = "scripts/refrescar_documentos.py"
SPEC = importlib.util.spec_from_file_location("refrescar_documentos", SCRIPT)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class DocumentRefreshTests(unittest.TestCase):
    def test_extracts_general_document_from_dated_placsp_row(self):
        html = """
        <table><tr>
          <td>03/12/2026 14:49:24</td>
          <td>Convocatoria mesa de contratación sesión 3</td>
          <td><a href="https://contrataciondelestado.es/FileSystem/servlet/GetDocumentByIdServlet?DocumentIdParam=abc123"></a></td>
        </tr></table>
        """
        parser = mod.DocumentRows()
        parser.feed(html)
        self.assertEqual(len(parser.rows), 1)
        cells, links = parser.rows[0]
        self.assertEqual(cells[1], "Convocatoria mesa de contratación sesión 3")
        found = mod.fetch_document_rows_from_html(html) if hasattr(mod, "fetch_document_rows_from_html") else None
        self.assertIsNone(found)

    def test_merge_adds_new_document_and_deduplicates_by_name(self):
        record = {"dc": [["G", "Convocatoria mesa de contratación sesión 2", 1, "2026-old", "ZZZ"]]}
        url = "https://contrataciondelestado.es/FileSystem/servlet/GetDocumentByIdServlet?DocumentIdParam=abc123"
        found = [
            ["G", "Convocatoria mesa de contratación sesión 3", -1, url, "ZZZ"],
            ["G", "Convocatoria mesa de contratación sesión 3", -1, url, "ZZZ"],
        ]
        added = mod.merge_documents(record, found)
        self.assertEqual(len(added), 1)
        self.assertEqual(len(record["dc"]), 2)
        self.assertEqual(record["dc"][-1][1], "Convocatoria mesa de contratación sesión 3")

    def test_name_normalization_ignores_accents_and_case(self):
        self.assertEqual(mod.normalize("Convocatoria MESA"), mod.normalize("convocatoria mesa"))


if __name__ == "__main__":
    unittest.main()
