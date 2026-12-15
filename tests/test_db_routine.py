"""CommonMigrateTools.DbRoutine: a database routine called by its name, its signature read at run time."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from frm_forms.compact_backend import common_tools_source, write_common_tools
from java_support import write_stubs

ROOT = Path(__file__).resolve().parents[1]


class DbRoutineTests(unittest.TestCase):
    def test_only_the_ai_mode_has_it(self):
        ai = common_tools_source({'backend_trigger_mode': 'ai', 'java_package': 'hu.x'})
        old = common_tools_source({'backend_trigger_mode': 'plsql', 'java_package': 'hu.x'})
        self.assertIn('public static final class DbRoutine', ai)
        self.assertIn('import org.hibernate.Session;', ai)
        self.assertNotIn('frm:ai-', ai)
        self.assertNotIn('DbRoutine', old)
        for name in ('org.hibernate.Session', 'javax.persistence.EntityManager', 'java.util.concurrent.ConcurrentHashMap'):
            self.assertNotIn('import ' + name + ';', old)
        jakarta = common_tools_source({'backend_trigger_mode': 'ai', 'java_package': 'hu.x', 'jpa_namespace': 'jakarta'})
        self.assertIn('import jakarta.persistence.EntityManager;', jakarta)
        self.assertNotIn('javax.persistence', jakarta)

    def test_calls_against_a_fake_oracle(self):
        if not shutil.which('java'):
            self.skipTest('Java szükséges.')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            # as the migration writes it (java_tidy, layout): its javax imports must survive the tidying
            write_common_tools(root, {'backend_trigger_mode': 'ai', 'java_package': 'hu.x'})
            tools = root / 'backend/CL/CommonMigrateTools.java'
            smoke = root / 'backend/CL/DbRoutineSmoke.java'
            smoke.write_text((ROOT / 'tests/DbRoutineSmoke.java.txt').read_text(encoding='utf-8'), encoding='utf-8')
            sources = write_stubs(root / 'stubs') + [tools, smoke]
            args = root / 'sources.args'
            args.write_text('\n'.join('"' + str(p).replace('\\', '/') + '"' for p in sources), encoding='utf-8')
            classes = root / 'classes'
            build = subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '--release', '11', '-Xlint:all',
                                    '-d', str(classes), '@' + str(args)], capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            self.assertNotIn('CommonMigrateTools.java', build.stderr)  # no lint warning in the shipped helper
            run = subprocess.run(['java', '-cp', str(classes), 'hu.x.cl.DbRoutineSmoke'], capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn('db routine assertions passed', run.stdout)


if __name__ == '__main__':
    unittest.main()
