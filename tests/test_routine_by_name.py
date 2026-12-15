"""Database routines without a reviewed signature: the service calls them by their name (CommonMigrateTools.DbRoutine).

The replica form's save button calls ANK_NAPLO.MENTES and tests ANK_JOG.IRHAT; schema.json has no signature for them.
The answer that calls both by name is insertable at once, with a TODO above each call; a skipped call or a routine listed
under MISSING instead of being called goes back to the model with an exact request.
"""
import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from frm_forms import backend_assistant as assistant
from frm_forms.assistant_reply import Context, mark_by_name
from frm_forms.cli import main
from frm_forms.common import read_json
from frm_forms.discovery import scan

from java_support import COMPANY_IMPORTS, trigger_mode
from test_backend_assistant import Client

setUpModule, tearDownModule = trigger_mode('ai')

ROOT = Path(__file__).resolve().parents[1]
REPLICA = ROOT / 'tests' / 'fixtures' / 'felmeres_replika_fmb.xml'
METHOD = 'onCtrlPbMent'


def answer(*, write=True, mentes=True, missing=()):
    """The model's answer for the save button: IRHAT is always called by name, MENTES as the arguments say."""
    call = '            DbRoutine.call(entityManager, "ANK_NAPLO.MENTES", id, statusz, vevo);\n' if mentes else ''
    listed = ''.join(f'- {name}\n' for name in missing)
    return ('```java\n// SERVICE\n'
            f'public ActionResult {METHOD}(UserDto user, ActionRequest request) throws Exception {{\n'
            '    return log1x(log, RtConstants.ON_CTRL_PB_MENT_NAME, user, null, () -> {\n'
            '        var values = request.blocks() == null ? Map.<String, Map<String, String>>of() : request.blocks();\n'
            '        BigDecimal id = PlsqlValues.number(values, "RENDELES", "ID");\n'
            '        String statusz = PlsqlValues.text(values, "RENDELES", "STATUSZ");\n'
            '        String vevo = PlsqlValues.text(values, "RENDELES", "VEVO");\n'
            '        List<List<String>> commands = new ArrayList<>();\n'
            '        Map<String, Map<String, String>> blocks = new LinkedHashMap<>();\n'
            '        if (Boolean.TRUE.equals(DbRoutine.function(entityManager, "ANK_JOG.IRHAT"))) {\n'
            '            commands.add(List.of("COMMIT_FORM"));\n'
            + call +
            ('            PlsqlValues.put(blocks, "CTRL", "UTOLSO", statusz);\n' if write else '') +
            '        }\n'
            '        return new ActionResult(blocks, List.of(), commands, Map.of());\n'
            '    });\n}\n```\n' + (f'MISSING:\n{listed}' if listed else ''))


class RoutineByNameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        config = root / 'config.json'
        config.write_text('{"java_company_imports": %s}' % str(COMPANY_IMPORTS).replace("'", '"'), encoding='utf-8')
        cls.generated = root / 'generated'
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            assert main(['migrate', str(REPLICA), '--module', 'rt', '--screen', '--config', str(config),
                         '--out', str(cls.generated)]) == 0

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.out = Path(self.temp.name) / self.id().rsplit('.', 1)[-1]
        shutil.copytree(self.generated, self.out)
        index = read_json(self.out / assistant.AREA / 'index.json')
        self.task = next(t['id'] for t in index['tasks'] if t['method'] == METHOD)
        self.options = assistant.Options(num_ctx=32768, use_cache=False)

    def propose(self, *answers):
        client = Client(*answers)
        with patch('frm_forms.ollama.opener', return_value=client):
            result = assistant.propose(self.out, self.task, self.options)
        return result, client

    def test_the_prompt_offers_the_call_by_name(self):
        user = assistant.preview(self.out, self.task, self.options)['user']
        self.assertIn('Database routines without a reviewed signature: ANK_NAPLO.MENTES, ANK_JOG.IRHAT.', user)
        self.assertIn('DbRoutine.call(entityManager, "PKG.PROC", a, b)', user)
        self.assertIn('hívd úgy, ahogy a feladat megadja', user)
        self.assertNotIn('Called database routines without a method', user)

    def test_an_answer_calling_them_by_name_is_insertable_with_a_todo(self):
        result, client = self.propose(answer(missing=('ank_naplo.mentes procedure', 'ank_jog.irhat function')))
        self.assertEqual(len(client.requests), 1)
        self.assertEqual(result['status'], 'proposal')
        response = result['response']
        self.assertEqual(response['missing_context'], [])
        self.assertEqual(response['unverified_routines'], ['ANK_JOG.IRHAT', 'ANK_NAPLO.MENTES'])
        body = response['body']
        for name in ('ANK_JOG.IRHAT', 'ANK_NAPLO.MENTES'):
            todo = f'// TODO: ellenőrizetlen adatbázis-rutin: {name} (az aláírását futáskor az adatbázisból olvassa ki).'
            self.assertEqual(body.count(todo), 1, body)
            below = body.split(todo, 1)[1].split('\n', 2)[1]
            self.assertIn(f'"{name}"', below)
        self.assertFalse([w for w in result['extraction']['warnings'] if 'hiányzik' in w], result['extraction']['warnings'])
        applied = assistant.apply_proposal(self.out, result['id'], reviewed=True)
        self.assertTrue(applied['applied'])
        service = (self.out / 'backend/DPS/RtServiceImpl.java').read_text(encoding='utf-8')
        self.assertIn('CommonMigrateTools.DbRoutine;', service)
        self.assertIn('ellenőrizetlen adatbázis-rutin: ANK_NAPLO.MENTES', service)

    def test_a_skipped_routine_is_asked_for(self):
        result, client = self.propose(answer(mentes=False), answer())
        self.assertEqual(len(client.requests), 2)
        self.assertIn('The Forms code calls ANK_NAPLO.MENTES', client.requests[-1]['messages'][-1]['content'])
        self.assertEqual(result['status'], 'proposal')

    def test_listing_it_as_missing_instead_of_calling_it_is_corrected(self):
        result, client = self.propose(answer(mentes=False, missing=('ank_naplo.mentes procedure',)), answer())
        self.assertEqual(len(client.requests), 2)
        self.assertIn('Do not list ANK_NAPLO.MENTES under MISSING', client.requests[-1]['messages'][-1]['content'])
        self.assertEqual(result['status'], 'proposal')
        self.assertEqual(result['response']['missing_context'], [])


class MarkTests(unittest.TestCase):
    def context(self, libraries=()):
        return Context('m', mode='service', by_name=frozenset({'PKG.P'}), libraries=tuple(libraries))

    def test_one_todo_per_routine_above_its_first_call_and_none_in_comments(self):
        code = ('// DbRoutine.call(entityManager, "PKG.Q", a);\n'
                '    Object[] after = DbRoutine.call(entityManager, "pkg.p", a, b);\n'
                '    DbRoutine.call(entityManager, "PKG.P", a, b);\n')
        marked = mark_by_name(code, self.context())
        self.assertEqual(marked.count('TODO'), 1)
        self.assertIn('    // TODO: ellenőrizetlen adatbázis-rutin: PKG.P (az aláírását', marked)
        self.assertNotIn('PKG.Q (az', marked)
        self.assertEqual(mark_by_name(marked, self.context()), marked)

    def test_an_attached_library_is_named(self):
        marked = mark_by_name('x = DbRoutine.function(entityManager, "PKG.P");', self.context(['ANKLIB']))
        self.assertIn('//    A form csatolt könyvtára (ANKLIB) is tartalmazhatja', marked)


class InSqlTests(unittest.TestCase):
    def test_a_function_inside_a_statement_runs_in_the_database(self):
        calls = {c['name'].lower(): c for c in scan(
            'BEGIN SELECT pkg.f(:b.x) INTO v FROM dual;\n'
            'FOR r IN (SELECT pkg.g(t.a) a FROM t) LOOP pkg.p(r.a); END LOOP;\n'
            'UPDATE t SET a = pkg.h(a) WHERE id = 1; pkg.q(v); END;')['calls']}
        for name in ('pkg.f', 'pkg.g', 'pkg.h'):
            self.assertTrue(calls[name].get('in_sql'), name)
        for name in ('pkg.p', 'pkg.q'):
            self.assertFalse(calls[name].get('in_sql'), name)


if __name__ == '__main__':
    unittest.main()
