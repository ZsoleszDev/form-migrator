"""A LOV item is a dropdown (select), never an autocomplete: the model, the widget map and the reviewed overrides."""

import unittest

from frm_forms import screen_overrides
from frm_forms.common import MigrationError
from frm_forms.ui_types import WIDGETS

RULE = {'version': 1, 'form_name': 'F', 'groups': {}, 'items': {}}


def item(**extra):
    return {'owner': 'B.CODE', 'widget': 'select', 'lov': 'LOOK', 'options': [], 'records': 1, 'checked': None,
            'unchecked': None, 'validation': {'precision': None, 'scale': None}, 'layout_override': {}, **extra}


def rule(**edits):
    return {'source_fingerprint': '0' * 64, 'reason': 'Ellenőrizve.', 'set': edits}


class LovDropdownTests(unittest.TestCase):
    def test_autocomplete_is_no_widget_to_choose(self):
        self.assertNotIn('autocomplete', WIDGETS)
        self.assertIn('select', WIDGETS)

    def test_an_earlier_autocomplete_override_counts_as_select(self):
        value = {**RULE, 'items': {'B.CODE': rule(widget='autocomplete')}}
        screen_overrides.validate(value)
        self.assertEqual(value['items']['B.CODE']['set']['widget'], 'select')
        lov_item = item()
        screen_overrides.apply(lov_item, value['items']['B.CODE'])
        self.assertEqual(lov_item['widget'], 'select')  # a LOV select needs no static options

    def test_a_lov_item_stays_a_dropdown(self):
        with self.assertRaisesRegex(MigrationError, 'SCREEN_OVERRIDE_WIDGET: a LOV-ot használó mező lenyíló lista'):
            screen_overrides.apply(item(), rule(widget='text'))
        with self.assertRaisesRegex(MigrationError, 'SCREEN_OVERRIDE_WIDGET: listaopciók hiányoznak'):
            screen_overrides.apply(item(lov=''), rule(widget='select'))  # a static list needs its options

    def test_an_earlier_widget_map_with_autocomplete_still_loads(self):
        import json
        import tempfile
        from pathlib import Path
        from frm_forms.ui_config import widget_map
        bundled = json.loads((Path(__file__).resolve().parents[1] / 'frm_forms/data/widget-map.json').read_text(encoding='utf-8'))
        self.assertNotIn('autocomplete', bundled['widgets'])
        bundled['widgets']['autocomplete'] = {'type': 'autocomplete'}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'map.json'
            path.write_text(json.dumps(bundled), encoding='utf-8')
            self.assertNotIn('autocomplete', widget_map({'widget_map': str(path)})['widgets'])


if __name__ == '__main__':
    unittest.main()
