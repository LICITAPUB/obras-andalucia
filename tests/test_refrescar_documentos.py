import importlib.util
import unittest

SPEC = importlib.util.spec_from_file_location("refrescar_documentos", "scripts/refrescar_documentos.py")
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class DocumentRefreshTests(unittest.TestCase):
    def test_document_row_parser_extracts_date_title_and_direct_link(self):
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
        self.assertEqual(cells[0], "03/12/2026 14:49:24")
        self.assertEqual(cells[1], "Convocatoria mesa de contratación sesión 3")
        self.assertEqual(links[0]["href"].split("DocumentIdParam=")[-1], "abc123")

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


    def test_publication_cutoff_excludes_old_records(self):
        self.assertTrue(mod.published_since({"up": "2026-11-01T10:00:00Z"}, "2026-11-01"))
        self.assertFalse(mod.published_since({"up": "2026-10-31T23:59:59Z"}, "2026-11-01"))
        self.assertFalse(mod.published_since({}, "2026-11-01"))

    def test_name_normalization_ignores_accents_and_case(self):
        self.assertEqual(mod.normalize("Convocatoria MESA"), mod.normalize("convocatoria mesa"))


if __name__ == "__main__":
    unittest.main()
