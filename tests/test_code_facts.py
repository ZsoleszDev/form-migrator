"""The facts of the Forms code the comment of an AI method names beyond the code itself (ai_frames.code_facts):
the screen values typed, the values written back, the routines outside the module, the Forms package state."""

import unittest

from frm_forms import ai_frames


def item(name: str, kind: str = "text", **extra) -> dict:
    return {"name": name, "type": kind, "kind": extra.pop("item_kind", "text"), **extra}


MODEL = {
    "blocks": [
        {"name": "ORDERS", "items": [item("ID", "number"), item("CODE"), item("DUE", "datetime"), item("TOTAL", "number"),
                                     item("SAVE", item_kind="button")]},
        {"name": "CTRL", "items": [item("FILTER"), item("COUNT", "number")]},
    ],
    "program_units": [
        {"name": "ORDER_PKG", "programunittype": "Package Spec", "programunittext":
            "PACKAGE order_pkg IS\n  g_last NUMBER;\n  g_seen NUMBER := 0;\n  c_max CONSTANT NUMBER := 9;\n"
            "  e_locked EXCEPTION;\n  PROCEDURE total;\n  FUNCTION last_id RETURN NUMBER;\nEND;"},
        {"name": "ORDER_PKG", "programunittype": "Package Body", "programunittext":
            "PACKAGE BODY order_pkg IS\n  g_hidden VARCHAR2(10);\n  PROCEDURE total IS\n  BEGIN\n"
            "    SELECT SUM(qty) INTO :ORDERS.TOTAL FROM order_lines WHERE order_id = :ORDERS.ID;\n"
            "    g_last := :ORDERS.ID;\n  END;\n  FUNCTION last_id RETURN NUMBER IS BEGIN RETURN g_last; END;\nEND;"},
        {"name": "LOCAL_CHECK", "programunittype": "Procedure", "programunittext": "PROCEDURE local_check IS BEGIN NULL; END;"},
    ],
}


class TypedTests(unittest.TestCase):
    def test_screen_values_carry_the_type_the_java_reads_them_as(self):
        self.assertEqual(ai_frames.typed(["ORDERS.ID", "ORDERS.CODE", "ORDERS.DUE", "GLOBAL.USER", "NOPE.X"], MODEL),
                         ["ORDERS.ID (szám)", "ORDERS.CODE (szöveg)", "ORDERS.DUE (dátum)", "GLOBAL.USER", "NOPE.X"])


class ScreenWriteTests(unittest.TestCase):
    def test_assignments_select_into_copy_and_default_value_are_writes(self):
        code = ("BEGIN\n  :CTRL.COUNT := 0;\n  SELECT code, due INTO :ORDERS.CODE, :ORDERS.DUE FROM orders WHERE id = :ORDERS.ID;\n"
                "  COPY('x', 'CTRL.FILTER');\n  DEFAULT_VALUE('1', 'GLOBAL.MODE');\n  :GLOBAL.LAST := :ORDERS.ID;\n"
                "  INSERT INTO log (id) VALUES (:ORDERS.TOTAL);\n  IF :ORDERS.TOTAL > 0 THEN NULL; END IF;\nEND;")
        self.assertEqual(ai_frames.screen_writes([code], MODEL),
                         ["CTRL.COUNT", "ORDERS.CODE", "ORDERS.DUE", "CTRL.FILTER", "GLOBAL.MODE", "GLOBAL.LAST"])

    def test_an_unqualified_item_belongs_to_the_triggers_block(self):
        self.assertEqual(ai_frames.screen_writes(["BEGIN :total := 1; :unknown := 2; END;"], MODEL, "ORDERS"),
                         ["ORDERS.TOTAL"])
        self.assertEqual(ai_frames.screen_writes(["BEGIN :total := 1; END;"], MODEL), [])

    def test_an_item_written_twice_is_named_once(self):
        self.assertEqual(ai_frames.screen_writes(["BEGIN :CTRL.COUNT := 1; :CTRL.COUNT := 2; "
                                                  "SELECT 3 INTO :CTRL.COUNT FROM dual; END;"], MODEL), ["CTRL.COUNT"])

    def test_a_comment_writes_nothing(self):
        self.assertEqual(ai_frames.screen_writes(["BEGIN -- :ORDERS.ID := 1;\n NULL; END;"], MODEL), [])


class OutsideCallTests(unittest.TestCase):
    CODE = """DECLARE
  r orders%ROWTYPE;
  v_n NUMBER := settings_pkg.g_base;
  CURSOR c(p_id NUMBER) IS SELECT t.id FROM app.orders t WHERE t.id = p_id;
  PROCEDURE inner_step(p_rec IN orders%ROWTYPE) IS BEGIN NULL; END;
BEGIN
  IF rights.can_write AND :ORDERS.ID > 0 THEN
    FOR x IN c(1) LOOP v_n := x.id + r.total + p_rec.id; END LOOP;
    v_n := order_pkg.g_last + dbms_utility.get_time + sql%rowcount;
    message('audit.log ' || r.id);
    inner_step(r);
    local_check;
    qms$event_item('X');
    write_log('done');
    audit.save(:ORDERS.ID);
  END IF;
EXCEPTION WHEN errors.e_denied THEN error_handler(SQLCODE, SQLERRM);
END;"""

    def test_routines_and_package_values_outside_the_module_are_named(self):
        self.assertEqual(ai_frames.outside_calls([self.CODE], MODEL),
                         ["WRITE_LOG", "AUDIT.SAVE", "ERROR_HANDLER", "SETTINGS_PKG.G_BASE", "RIGHTS.CAN_WRITE",
                          "ERRORS.E_DENIED"])

    def test_the_framework_plumbing_already_noted_is_skipped(self):
        self.assertNotIn("WRITE_LOG", ai_frames.outside_calls([self.CODE], MODEL, ["write_log('done')"]))

    def test_oracle_packages_are_built_in_but_a_package_named_like_them_is_not(self):
        self.assertEqual(ai_frames.outside_calls(["BEGIN sys.dbms_lock.sleep(1); utl_file.fflush(f); "
                                                  "sysadm_pkg.run; END;"], MODEL), ["SYSADM_PKG.RUN"])

    def test_an_insert_alias_is_no_call(self):
        self.assertEqual(ai_frames.outside_calls(["BEGIN INSERT INTO orders o (o.id) VALUES (1); END;"], MODEL), [])


class PackageStateTests(unittest.TestCase):
    def test_package_variables_are_the_spec_and_body_variables(self):
        from frm_forms.plsql_passthrough import local_units
        unit = local_units(MODEL)["ORDER_PKG"]
        self.assertEqual(ai_frames.package_variables(unit), ["G_LAST", "G_SEEN", "G_HIDDEN"])

    def test_how_the_code_uses_the_state_forms_keeps_between_calls(self):
        from frm_forms.plsql_passthrough import local_units
        body = local_units(MODEL)["ORDER_PKG"]["text"]
        self.assertEqual(ai_frames.package_state(["BEGIN order_pkg.total; END;", body], MODEL),
                         ["ORDER_PKG.G_LAST (írja és olvassa)"])
        self.assertEqual(ai_frames.package_state(["BEGIN :CTRL.COUNT := order_pkg.g_seen; END;"], MODEL),
                         ["ORDER_PKG.G_SEEN (olvassa)"])
        self.assertEqual(ai_frames.package_state(["BEGIN order_pkg.g_seen := 1; END;"], MODEL),
                         ["ORDER_PKG.G_SEEN (írja)"])
        self.assertEqual(ai_frames.package_state(["BEGIN local_check; END;"], MODEL), [])


class CodeFactsTests(unittest.TestCase):
    def test_a_button_gets_its_writes_outside_calls_and_package_state(self):
        notes = ai_frames.code_facts(["BEGIN :ORDERS.TOTAL := order_pkg.g_seen; :GLOBAL.LAST := 1; "
                                      ":SYSTEM.MESSAGE_LEVEL := '25'; write_log('x'); END;"], MODEL)
        self.assertEqual(notes[0], "A képernyőre visszaírja: ORDERS.TOTAL (szám).")
        self.assertEqual(notes[1], "GLOBAL-értéket ír: GLOBAL.LAST.")
        self.assertTrue(notes[2].startswith("Nem a modul kódja") and "WRITE_LOG" in notes[2], notes)
        self.assertTrue(notes[3].startswith("Forms-csomagváltozó") and "ORDER_PKG.G_SEEN (olvassa)" in notes[3], notes)
        self.assertEqual(len(notes), 4)

    def test_a_long_list_of_outside_calls_is_cut_with_its_count(self):
        code = "BEGIN " + " ".join(f"step_{n}('x');" for n in range(15)) + " END;"
        line = ai_frames.code_facts([code], MODEL, screen=False)[0]
        self.assertIn("STEP_11 és még 3.", line)
        self.assertNotIn("STEP_12", line)

    def test_a_hook_has_no_screen_lines_and_plain_code_no_notes(self):
        notes = ai_frames.code_facts(["BEGIN :ORDERS.TOTAL := 1; END;"], MODEL, "ORDERS", screen=False)
        self.assertEqual(notes, [])


if __name__ == "__main__":
    unittest.main()
