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

    def test_heat_levels_split_active_days_at_quartiles(self):
        level = dashboard.heat_levels([0, 1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual([level(v) for v in (0, 1, 2, 3, 4, 5, 6, 7, 8)], [0, 1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual(dashboard.heat_levels([0, 0])(0), 0)

    def test_calendar_draws_one_cell_per_day_and_marks_the_month_in_progress(self):
        data = dashboard.read("calendar")
        svg = dashboard.render_calendar(data, dashboard.THEMES["dark"])
        cells = ET.fromstring(svg).findall('.//{http://www.w3.org/2000/svg}rect[@width="14"]')
        self.assertEqual(len(cells), len(data["daily"]) + 5)  # plus the five legend squares
        self.assertIn('fill="none"', svg)
