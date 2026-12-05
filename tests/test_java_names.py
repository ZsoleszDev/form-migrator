"""A name the AI-written code uses without declaring it (java_names): javac would stop on it in the developer's
project. Found per method and block; declared in place when its value is unambiguous, sent back to the model
otherwise."""
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from frm_forms import java_names
from frm_forms import backend_assistant as engine
import test_ai_triggers as ai
from test_dto_dialect import compile_dps
from test_query_button import ANSWER, METHOD, QueryButtonTests

SERVICE = """package p;
import static x.Y.staticHelper;
@XSlf4j
public class S extends Base {
    @PersistenceContext
    private EntityManager entityManager;
    private final OtherService otherService;
    public Res other(UserDto user, Req request) throws Exception {
        return log1x(log, C.N, user, null, () -> inheritedHelper(request.blocks()));
    }
    public Res onBtn(UserDto user, ActionRequest request) throws Exception {
        return log1x(log, C.N, user, null, () -> {
            //region Eredeti Forms-kód: X
            // A képernyő ezeket küldi: V_MY_ADLAP.UBI_IGKOD (szöveg), V_MY_ADLAP.OSSZEG (szám).
            //endregion
        });
    }
}"""


def context(**changes):
    values = dict(method="onBtn", service=SERVICE, parameters={"user": "UserDto", "request": "ActionRequest"},
                  repositories=[], variables={"igKod": {"name": "igKod", "value": "otherService.code(user)"}},
                  routines=frozenset(), module_class="Rt", beans=False,
                  screen_items={("V_MY_ADLAP", "UBI_IGKOD"): "text", ("V_MY_ADLAP", "OSSZEG"): "number",
                                ("OTHER", "NOT_READ"): "text"})
    values.update(changes)
    return SimpleNamespace(**values)


def names(body, helpers=(), ctx=None):
    return [re.search(r"`(\w+)(?:\(\.\.\.\))?`", en).group(1) for _, en in java_names.problems(body, list(helpers), ctx or context())]


class DetectionTests(unittest.TestCase):
    def test_what_is_declared_known_or_no_variable_at_all_is_no_problem(self):
        body = """var values = request.blocks();
            List<String> messages = new ArrayList<>();
            java.math.BigDecimal zero = java.math.BigDecimal.ZERO;
            int[] numbers = new int[] {1, 2};
            Map<String, Map<String, String>> nested = new HashMap<>();
            for (int i = 0; i < numbers.length; i++) {
                messages.add(String.valueOf(numbers[i]));
            }
            for (final Map.Entry<String, Map<String, String>> entry : nested.entrySet()) {
                messages.add(entry.getKey());
            }
            values.forEach((block, items) -> messages.add(block + items));
            messages.removeIf(text -> text.isEmpty());
            messages.forEach((String text) -> log.info(text));
            Query sqlQuery = entityManager.createNativeQuery("SELECT 1 FROM DUAL");
            Map<String, Object> sqlParams = new LinkedHashMap<>();
            sqlParams.forEach(sqlQuery::setParameter);
            outer:
            for (String text : messages) {
                if (text.isEmpty()) {
                    continue outer;
                }
            }
            try {
                staticHelper();
                inheritedHelper(values);
            } catch (IllegalStateException | IllegalArgumentException e) {
                messages.add(e.getMessage() + otherService.name() + this.entityManager);
            }
            Comparator<String> order = new Comparator<String>() {
                @Override
                public int compare(String a, String b) {
                    return a.compareTo(b);
                }
            };
            String label = zero.signum() > 0 ? "a" : "b";
            return log1x(log, C.N, user, null, () -> new ActionResult(Map.of(), messages, List.of(), Map.of()));"""
        self.assertEqual(names(body), [])

    def test_a_name_nothing_declares_in_reach(self):
        body = """List<String> messages = new ArrayList<>();
            if (messages.isEmpty()) {
                String inner = "x";
                messages.add(inner);
            }
            messages.add(inner);
            messages.add(lekSql);
            messages.add(later);
            String later = "y";
            return new ActionResult(Map.of(), messages, List.of(), Map.of());"""
        self.assertEqual(names(body), ["inner", "lekSql", "later"])

    def test_a_helper_gets_its_values_as_parameters_and_a_call_needs_its_method(self):
        helper = """private String where(String base) {
        return base + values.size() + otherService.name() + log.getName();
    }"""
        body = 'var values = request.blocks();\n            return where("A") + buildMore(values);'
        self.assertEqual(names(body, [helper]), ["buildMore", "values"])
        problems = java_names.problems(body, [helper], context())
        self.assertIn("a(z) where metódusban: values", problems[1][0])
        self.assertIn("`buildMore(...)` is called in onBtn(...) but no such method exists", problems[0][1])

    def test_a_wildcard_static_import_may_hold_any_name(self):
        ctx = context(service="import static x.Y.*;\n" + SERVICE)
        self.assertEqual(names("return anything + somethingElse();", ctx=ctx), [])

    def test_without_the_signature_the_body_is_not_judged(self):
        self.assertEqual(names("return lekSql;", ctx=context(parameters={})), [])


class RepairTests(unittest.TestCase):
    def test_a_screen_value_and_a_java_variable_are_declared_where_every_use_reaches_them(self):
        body = """var values = request.blocks();
            List<String> messages = new ArrayList<>();
            if (values != null) {
                messages.add(ubiIgkod);
            }
            messages.add(ubiIgkod + igKod);
            osszeg = osszeg.add(BigDecimal.ONE);
            return new ActionResult(Map.of(), messages, List.of(), Map.of());"""
        notes = []
        fixed = java_names.repair(body, context(), notes, set())
        self.assertIn("""            List<String> messages = new ArrayList<>();
            String ubiIgkod = PlsqlValues.text(values, "V_MY_ADLAP", "UBI_IGKOD");
            if (values != null) {""", fixed)
        self.assertIn("""            var igKod = otherService.code(user);
            messages.add(ubiIgkod + igKod);""", fixed)
        self.assertIn("""            BigDecimal osszeg = PlsqlValues.number(values, "V_MY_ADLAP", "OSSZEG");
            osszeg = osszeg.add(BigDecimal.ONE);""", fixed)
        self.assertEqual(names(fixed), [])
        self.assertIn("Helyben deklarálva", notes[0])

    def test_a_name_with_no_sure_value_is_left_for_the_model(self):
        # NOT_READ is an item of the form, but the task's code does not read it: no guess
        for body in ("return notRead;", "return lekSql;"):
            notes = []
            self.assertEqual(java_names.repair(body, context(), notes, set()), body)
            self.assertEqual(notes, [])


class SequenceClient:
    """Ollama double that gives its answers one after the other."""

    def __init__(self, answers):
        self.answers, self.requests = list(answers), []

    def open(self, request, timeout):
        self.requests.append(json.loads(request.data))
        content = self.answers[min(len(self.requests), len(self.answers)) - 1]
        return io.BytesIO(json.dumps({"done": True, "done_reason": "stop",
                                      "message": {"role": "assistant", "content": content}}).encode())


class ProposalTests(unittest.TestCase):
    """The query button of lekerdezo_gomb_fmb.xml, its answer broken two ways."""

    @classmethod
    def setUpClass(cls):
        QueryButtonTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def module(self):
        output = Path(tempfile.mkdtemp(dir=self.root)) / "module"
        shutil.copytree(self.output, output)
        task = next(t for t in engine.prepare_workspace(output)["tasks"] if t["method"] == METHOD)
        return output, task

    def test_a_helper_without_its_value_goes_back_to_the_model_once_and_the_fixed_answer_is_taken(self):
        broken = ANSWER.replace("            where.append(\" and AIT_MYFORM_KOD='E04'\");",
                                "            where.append(form(\"E04\"));").replace(
            "        return new RtPageResultDto<>(result, messages, hasMore);\n    });\n}",
            "        return new RtPageResultDto<>(result, messages, hasMore);\n    });\n}\n\n"
            "private String form(String code) {\n    return \" and AIT_MYFORM_KOD='\" + code + \"'\" + ubiP01;\n}")
        self.assertNotEqual(broken, ANSWER)
        output, task = self.module()
        client = SequenceClient([broken, ANSWER])
        with patch("frm_forms.ollama.opener", return_value=client):
            result = engine.propose(output, task["id"], engine.Options())
        self.assertEqual((result["status"], len(client.requests)), ("proposal", 2), result["extraction"])
        correction = client.requests[1]["messages"][-1]["content"]
        self.assertIn("`ubiP01` is used in form(...) but never declared there", correction)

    def test_a_screen_value_the_model_did_not_declare_is_declared_in_place_and_compiles(self):
        answer = ANSWER.replace("        String ubiP01 = PlsqlValues.text(values, \"V_MY_ADLAP\", \"UBI_P01\");\n", "")
        self.assertNotEqual(answer, ANSWER)
        output, task = self.module()
        client = SequenceClient([answer])
        with patch("frm_forms.ollama.opener", return_value=client):
            result = engine.propose(output, task["id"], engine.Options())
        self.assertEqual((result["status"], len(client.requests)), ("proposal", 1), result["extraction"])
        self.assertTrue(any("Helyben deklarálva" in n and "ubiP01" in n for n in result["extraction"]["notes"]))
        engine.apply_proposal(output, result["id"], reviewed=True)
        method = ai.method_text((output / "backend/DPS/RtServiceImpl.java").read_text(encoding="utf-8"), METHOD)
        self.assertIn('String ubiP01 = PlsqlValues.text(values, "V_MY_ADLAP", "UBI_P01");', method)
        if shutil.which("java"):
            compile_dps(self, output, Path(tempfile.mkdtemp(dir=self.root)), cls="Rt")


if __name__ == "__main__":
    unittest.main()
