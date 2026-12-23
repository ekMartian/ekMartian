import copy
import unittest
import xml.etree.ElementTree as ET

from scripts import dashboard


class DashboardTests(unittest.TestCase):
    def test_published_assets_match_validated_snapshots(self):
        for name, (validate, _) in dashboard.RENDERERS.items():
            data = dashboard.read(name)
            validate(data)
            for filename, svg in dashboard.render_all(name, data).items():
                with self.subTest(image=filename):
                    self.assertEqual(svg, (dashboard.ROOT / "assets" / filename).read_text())
                    self.assertLess(len(svg), 40_000)
                    ET.fromstring(svg)

    def test_source_rejects_repository_strings_and_unknown_labels(self):
        data = dashboard.read("source")
        for key, value in (
            ("project_categories", {"https://github.com/private-name": data["projects"]}),
            ("source_bytes", {"private/source/path": 10}),
            ("private_repo_names", ["private/example"]),
        ):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    dashboard.validate_repository({**data, key: value})

    def test_calendar_checks_aggregate_consistency(self):
        data = copy.deepcopy(dashboard.read("calendar"))
        data["years"][-1]["contributions"] += 1
        with self.assertRaises(ValueError):
            dashboard.validate_calendar(data)

    def test_activity_card_is_one_row_of_true_totals(self):
        data = dashboard.read("calendar")
        svg = dashboard.render_calendar(data, dashboard.THEMES["dark"])
        self.assertIn(f'{data["years"][-1]["contributions"]:,}', svg)
        self.assertIn(f'>{sum(data["daily"][-28:]):,}<', svg)
        self.assertIn(f'>{sum(1 for c in data["daily"] if c)}<', svg)
        self.assertLess(int(ET.fromstring(svg).get("height")), 200)
