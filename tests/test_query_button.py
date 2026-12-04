"""A query button whose block has no primary key and whose WHERE the Forms code builds at run time (fixture:
lekerdezo_gomb_fmb.xml, the shape of a real Headstart form): the button returns the block's rows; the screen sends the
items of the WHERE string too; the model reads the code without its commented-out old versions; its answer runs one
bound query."""
import contextlib
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from unittest.mock import patch

from frm_forms import backend_assistant as engine
from frm_forms.ai_triggers import without_comments
from frm_forms.cli import main
from test_company_cl import CL_IMPORTS
from test_dto_dialect import compile_dps
import test_ai_triggers as ai

FIXTURE = Path(__file__).with_name("fixtures") / "lekerdezo_gomb_fmb.xml"
METHOD = "onCgnvW011PbLekerdezes"

ANSWER = """```java
// SERVICE
public RtPageResultDto<RtAitDto> onCgnvW011PbLekerdezes(UserDto user, RtQueryActionRequestDto request) throws Exception {
    return log1x(log, RtConstants.ON_CGNV_W011_PB_LEKERDEZES_NAME, user, null, () -> {
        var values = request.getBlocks() == null ? Map.<String, Map<String, String>>of() : request.getBlocks();
        String ubiInptipKod = PlsqlValues.text(values, "V_MY_ADLAP", "UBI_INPTIP_KOD");
        String ubiE04 = PlsqlValues.text(values, "V_MY_ADLAP", "UBI_E04");
        String ubiP01 = PlsqlValues.text(values, "V_MY_ADLAP", "UBI_P01");
        List<String> messages = new ArrayList<>();
        if (ubiInptipKod == null) {
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY, "Adatlap kiválasztása nem történt meg!");
        }
        StringBuilder where = new StringBuilder("AIT_STAT_KOD='00' and ((:V_MY_ADLAP.UBI_INPTIP_KOD = 'ASD_34ADLAP' and "
                + "AIT_INPTIP_KOD in ('ASD_34','ASD_340')) or (:V_MY_ADLAP.UBI_INPTIP_KOD = 'ASD104' and AIT_INPTIP_KOD = 'ASD104')) "
                + "and AIT_ILLIGAZ_KOD = :V_MY_ADLAP.ubi_igkod");
        if ("1".equals(ubiE04) && "0".equals(ubiP01)) {
            where.append(" and AIT_MYFORM_KOD='E04'");
        }
        if ("0".equals(ubiE04) && "1".equals(ubiP01)) {
            where.append(" and AIT_MYFORM_KOD='P01'");
        }
        int offset = request.getOffset();
        int limit = request.getLimit();
        String sql = "SELECT AIT_AZON, AIT_INPTIP_KOD, AIT_STAT_KOD, AIT_MYFORM_KOD, AIT_ILLIGAZ_KOD FROM V_ANK_ADLAP_ITEMS WHERE "
                + where + " ORDER BY AIT_AZON OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY";
        List<Object[]> rows = entityManager.createNativeQuery(sql)
                .setParameter("offset", offset)
                .setParameter("limit", limit + 1)
                .getResultList();
        boolean hasMore = rows.size() > limit;
        List<RtAitDto> result = new ArrayList<>();
        for (Object[] r : rows.subList(0, Math.min(rows.size(), limit))) {
            RtAitDto row = new RtAitDto();
            row.setAitAzon((BigDecimal) r[0]);
            row.setAitInptipKod((String) r[1]);
            row.setAitStatKod((String) r[2]);
            row.setAitMyformKod((String) r[3]);
            row.setAitIlligazKod((String) r[4]);
            result.add(row);
        }
        return new RtPageResultDto<>(result, messages, hasMore);
    });
}
```"""


class QueryButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        config = cls.root / "c.json"
        config.write_text(json.dumps({"AWU_AZON": "00123", "java_company_imports": CL_IMPORTS, "backend_trigger_mode": "ai"}))
        cls.output = cls.root / "module"
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = main(["migrate", str(FIXTURE), "--screen", "--module", "rt", "--config", str(config), "--out", str(cls.output)])
        assert code == 0, err.getvalue()
        cls.task = next(t for t in engine.prepare_workspace(cls.output)["tasks"] if t["method"] == METHOD)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def service(self) -> str:
        return (self.output / "backend/DPS/RtServiceImpl.java").read_text(encoding="utf-8")

    def test_the_button_returns_the_rows_of_its_keyless_block(self):
        plan = json.loads((self.output / "analysis/backend-plan.json").read_text(encoding="utf-8"))
        endpoints = {e["method"]: e for e in plan["endpoints"]}
        self.assertEqual(endpoints[METHOD]["query_block"], "AIT")
        self.assertIn("listAit", endpoints)
        self.assertIn("public RtPageResultDto<RtAitDto> onCgnvW011PbLekerdezes(UserDto user, RtQueryActionRequestDto request)",
                      self.service())

    def test_the_screen_sends_the_items_of_the_where_string_and_shows_the_rows(self):
        frame = ai.method_text(self.service(), METHOD)
        flat = " ".join(line.strip().lstrip("/").strip() for line in frame.splitlines())
        self.assertIn("V_MY_ADLAP.UBI_IGKOD (szöveg)", flat)  # only in the string: Forms binds it when the query runs
        screen = next((self.output / "frontend").rglob("*.component.ts")).read_text(encoding="utf-8")
        click = screen[screen.index("protected onPbLekerdezesClick(): void {"):]
        click = click[:click.index("\n  }\n")]
        self.assertIn("UBI_IGKOD: ", click)
        self.assertIn("const res = this.migrationData(response, 'rows');\n      this.aitRows = res.rows ?? [];", click)

    def test_the_model_reads_the_code_without_its_comments_and_the_file_keeps_them(self):
        prompt = engine.preview(self.output, self.task["id"], engine.Options())["user"]
        code = prompt[prompt.index("// --- programunit:LEKERDEZESI_FELTETELEK"):prompt.index("// --- programunit:WUZENET")]
        self.assertNotIn("'08ASD104' then", code)  # the commented-out old version
        self.assertNotIn("/*", code)
        self.assertNotIn("--", code.replace("// ---", ""))
        self.assertIn("lek_sql:='AIT_STAT_KOD=;00;", code)  # the code that runs
        self.assertIn("Set_Block_Property('AIT',DEFAULT_WHERE,lek_sql);", code)
        self.assertIn("'08ASD104' then", ai.method_text(self.service(), METHOD))  # the region of the file stays whole

    def test_the_answer_runs_one_bound_query_and_compiles(self):
        output = Path(tempfile.mkdtemp(dir=self.root)) / "module"  # the applied answer ends the task: a copy of its own
        shutil.copytree(self.output, output)
        task = next(t for t in engine.prepare_workspace(output)["tasks"] if t["method"] == METHOD)
        client = ai.MethodClient({METHOD: ANSWER})
        with patch("frm_forms.ollama.opener", return_value=client):
            result = engine.propose(output, task["id"], engine.Options())
        self.assertEqual((result["status"], len(client.requests)), ("proposal", 1), result["extraction"])
        engine.apply_proposal(output, result["id"], reviewed=True)
        service = (output / "backend/DPS/RtServiceImpl.java").read_text(encoding="utf-8")
        body = "\n".join(ai.code_lines(ai.method_text(service, METHOD)).splitlines())
        self.assertNotIn(":V_MY_ADLAP", body)  # Forms fills those in, Oracle does not: bound parameters now
        self.assertIn('.setParameter("ubiInptipKod", SqlValues.bind(ubiInptipKod))', body)
        self.assertIn('.setParameter("ubiIgkod", SqlValues.bind(PlsqlValues.text(values, "V_MY_ADLAP", "UBI_IGKOD")))', body)
        self.assertRegex(body, r"createNativeQuery\(sql\)\n\s+\.setParameter\(\"ubiInptipKod\"")  # one bind per line
        if shutil.which("java"):
            compile_dps(self, output, Path(tempfile.mkdtemp(dir=self.root)), cls="Rt")


class CommentTests(unittest.TestCase):
    REGION = """        //region Eredeti Forms-kód: B / POST-QUERY
        // Bemenet/kimenet: a rekord. -- a note keeps its text
        // --- B / POST-QUERY
        // BEGIN
        //   x := 'a--b /* no comment */'; -- trailing
        //   /* one */ y := 1; /* two
        //   lines */ z := 2;
        //
        //
        //   -- only a comment
        // END;
        //endregion
        row.x = 1; // a Java comment stays"""

    def test_comments_go_strings_and_notes_stay(self):
        result = without_comments(self.REGION)
        self.assertIn("// Bemenet/kimenet: a rekord. -- a note keeps its text", result)
        self.assertIn("//   x := 'a--b /* no comment */';\n", result)
        self.assertNotIn("trailing", result)
        self.assertNotIn("only a comment", result)
        self.assertNotIn("one */", result)
        self.assertIn("y := 1;", result)
        self.assertIn("z := 2;", result)
        self.assertIn("        //\n        // END;", result)  # the blank lines: one stays
        self.assertNotIn("//\n        //\n", result)
        self.assertTrue(result.endswith("row.x = 1; // a Java comment stays"))

    def test_a_method_without_a_forms_region_is_unchanged(self):
        method = "        //region AI-feladat: B / lista\n        // SQL: SELECT 1 FROM DUAL -- x\n        //endregion"
        self.assertEqual(without_comments(method), method)


if __name__ == "__main__":
    unittest.main()
