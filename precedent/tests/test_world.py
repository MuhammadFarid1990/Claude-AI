"""World: country list and map data, FRED lookup through MCP, 'not available', stale flags, cards."""
import json
import unittest

from tests.test_agent import FAKE_ENV  # sets test env vars
from world import catalog, views


class WorldTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.C = catalog.countries()

    def test_country_list_and_map(self):
        self.assertGreater(len(self.C), 240)
        self.assertEqual(self.C["JPN"].iso2, "JP")
        self.assertIn("Korea", self.C["KOR"].variants)
        topo = json.loads((catalog.HERE / "assets" / "countries-110m.json").read_text())
        ids = {g.get("id") for g in topo["objects"]["countries"]["geometries"]}
        self.assertTrue(all(c.numeric in ids for c in self.C.values() if c.on_map))
        self.assertEqual(catalog.flag("JP"), "🇯🇵")

    def test_title_must_name_the_country(self):
        self.assertTrue(catalog._names_country("Interest Rates ... for Japan", self.C["JPN"]))
        self.assertFalse(catalog._names_country("Interest Rates ... for Japan", self.C["DEU"]))
        self.assertTrue(catalog._names_country("Unemployment Rate for Korea", self.C["KOR"]))

    def test_japan_found_and_remembered(self):
        d = catalog.load(self.C["JPN"], FAKE_ENV)
        self.assertEqual(d.catalog["unemp"]["series_id"], "LRHUTTTTJPM156S")
        self.assertEqual(d.catalog["core"]["series_id"], "")
        self.assertFalse(catalog.stale(d.catalog["growth"]))  # annual data dated last year is current
        k = {x.key: x for x in views.kpis(d, "1Y")}
        self.assertIn("latest", k["unemp"].delta)
        self.assertEqual(k["spread"].label, "10y minus short rate")
        self.assertEqual(catalog.coverage()["JPN"], 5)
        self.assertIn("LRHUTTTTJPM156S", catalog.all_series_ids())

    def test_not_available_and_stale(self):
        d = catalog.load(self.C["DEU"], FAKE_ENV)
        self.assertTrue(catalog.stale(d.catalog["short"]))
        k = {x.key: x for x in views.kpis(d, "1Y")}
        self.assertEqual(k["unemp"].delta, views.NA)
        self.assertIn("no newer data on FRED", k["short"].delta)
        rows = {r["Indicator"]: r for r in views.sources(d)}
        self.assertEqual(rows["Unemployment rate"]["Status"], views.NA)

    def test_charts(self):
        d = catalog.load(self.C["JPN"], FAKE_ENV)
        for rng in ("1M", "5Y", "20Y"):
            self.assertEqual(set(views.charts(d, rng)), {"labor", "inflation", "rates", "growth"})


if __name__ == "__main__":
    unittest.main()
