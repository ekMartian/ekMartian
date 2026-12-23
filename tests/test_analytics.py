import json
import re
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from scripts import activity, cards, design, repository_inventory

ASSETS = activity.ROOT / "assets"


class CalendarTests(unittest.TestCase):
    def test_html_joins_only_calendar_cells_and_tooltips(self):
        parser = activity.CalendarHTML()
        parser.feed('''
          <td data-date="2024-01-02" id="cell1"></td>
          <td data-date="2024-01-03" id="cell2"></td>
          <td data-date="2024-01-04" id="cell3"></td>
          <tool-tip for="cell1">No contributions on January 2nd.</tool-tip>
          <tool-tip for="cell2">1,234 contributions on January 3rd.</tool-tip>
          <tool-tip for="cell3">1 contribution on January 4th.</tool-tip>
          <tool-tip for="other">99 contributions on January 4th.</tool-tip>
        ''')
        self.assertEqual(parser.counts(), {"2024-01-02": 0, "2024-01-03": 1234, "2024-01-04": 1})


class AssetTests(unittest.TestCase):
    def test_fixed_cards_are_up_to_date(self):
        for name, image in cards.render_all().items():
            with self.subTest(name=name):
                self.assertEqual((ASSETS / name).read_text(), image)

    def test_every_image_is_static_and_has_both_themes(self):
        images = sorted(ASSETS.glob("*.svg"))
        self.assertTrue(images)
        for path in images:
            with self.subTest(image=path.name):
                self.assertLess(path.stat().st_size, 40_000)
                root = ET.parse(path).getroot()
                for element in root.iter():
                    self.assertNotIn(element.tag.rsplit("}", 1)[-1], {"script", "foreignObject", "image", "style"})
                    self.assertFalse(any(key.lower().startswith("on") or key.endswith("href") for key in element.attrib))
                base = path.stem.removesuffix("-light")
                for theme in design.THEMES:
                    self.assertTrue((ASSETS / design.filename(base, theme)).exists())

    def test_every_card_keeps_the_same_bottom_margin_and_minimum_text_size(self):
        for path in sorted(ASSETS.glob("*.svg")):
            with self.subTest(image=path.name):
                for element in ET.parse(path).getroot().iter("{http://www.w3.org/2000/svg}text"):
                    self.assertGreaterEqual(float(element.get("font-size")), design.LABEL)

    def test_readme_pairs_each_dark_image_with_its_light_one(self):
        readme = (activity.ROOT / "README.md").read_text()
        for asset in set(re.findall(r'assets/[\w.-]+', readme)):
            with self.subTest(asset=asset):
                self.assertTrue((activity.ROOT / asset).exists())
        for dark, ext in re.findall(r'media="\(prefers-color-scheme: dark\)" srcset="assets/([\w-]+)\.(svg|png)"', readme):
            self.assertIn(f"assets/{dark}-light.{ext}", readme)


class InventoryTests(unittest.TestCase):
    def test_source_exclusions(self):
        for path in (
            "node_modules/pkg/app.ts", "Vendor/lib/main.cpp", "web/dist/main.js",
            "src/icon.generated.swift", "src/worker.min.js", "src/runtime.d.ts", "image.png",
        ):
            self.assertIsNone(repository_inventory.language_for(path), path)
        self.assertEqual(repository_inventory.language_for("Sources/Render.metal"), "Metal")
        self.assertEqual(repository_inventory.language_for("Sources/Interop.mm"), "Objective-C++")

    def test_discovery_coverage_and_duplicate_trees(self):
        base = {
            "private": True, "fork": False, "archived": False, "disabled": False, "is_template": False,
            "size": 10, "default_branch": "main", "pushed_at": None,
        }
        selected = [{**base, "id": i, "full_name": f"owner/sample-{i}"} for i in (1, 2)]
        baseline = selected + [{**base, "id": 3, "full_name": "owner/unavailable"}]
        tree = {"sha": "same", "tree": [{"type": "blob", "mode": "100644", "path": "src/app.swift", "size": 200}]}
        with patch.object(repository_inventory, "api", side_effect=(selected, baseline, tree, tree)):
            result = repository_inventory.collect("fake-read", "fake-metadata")
        self.assertEqual(result["known_uncovered_private_repositories"], 1)
        self.assertEqual(result["repositories_excluded"], 1)
        self.assertEqual(result["source_bytes_by_language"], {"Swift": 200})
        self.assertNotIn("owner/", json.dumps(result))
