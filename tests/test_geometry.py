#!/usr/bin/env python3
"""Regression tests for survey geometry normalization and build invariants."""
from __future__ import annotations

import importlib.util
import json
import math
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


build = load_module("survey_build", ROOT / "scripts" / "build.py")
prepare = load_module("survey_prepare", ROOT / "scripts" / "prepare_footprints.py")
validate = load_module("survey_validate", ROOT / "scripts" / "validate.py")


class MocTests(unittest.TestCase):
    def test_ascii_moc_accepts_standard_prefixes(self) -> None:
        cells = prepare.parse_ascii_moc(b"2/0-2,4\n s3/5-6\n")
        self.assertEqual(cells, {64, 65, 66, 68, 261, 262})

    def test_uniq_encoding_matches_ivoa_examples(self) -> None:
        self.assertEqual(prepare.uniq_from_order_ipix(0, 0), 4)
        self.assertEqual(prepare.uniq_from_order_ipix(0, 11), 15)
        self.assertEqual(prepare.uniq_from_order_ipix(1, 0), 16)
        self.assertEqual(prepare.uniq_from_order_ipix(2, 0), 64)
        self.assertEqual(prepare.uniq_from_order_ipix(3, 0), 256)
        self.assertEqual(prepare.uniq_to_order_ipix(8518), (5, 4422))

    def test_moc_to_mask_preserves_coarse_cells(self) -> None:
        mask = prepare.moc_to_mask({prepare.uniq_from_order_ipix(0, 0)}, nside=2)
        self.assertEqual(mask.dtype, np.dtype(bool))
        self.assertEqual(int(mask.sum()), 4)
        self.assertTrue(mask[:4].all())

    def test_moc_to_mask_preserves_fine_cells(self) -> None:
        mask = prepare.moc_to_mask({prepare.uniq_from_order_ipix(3, 20)}, nside=2)
        self.assertEqual(int(mask.sum()), 1)
        self.assertTrue(mask[1])

    def test_ascii_moc_parses_bare_pixels_after_order_header(self) -> None:
        # Bare integers after order/ belong to that order (IVOA MOC 2.0 EBNF).
        uniq = prepare.parse_ascii_moc(b"s1/3 12-14 21\n2/5 9-11\n")
        expected = {
            prepare.uniq_from_order_ipix(1, p) for p in (3, 12, 13, 14, 21)
        } | {
            prepare.uniq_from_order_ipix(2, p) for p in (5, 9, 10, 11)
        }
        self.assertEqual(uniq, expected)

    def test_ascii_moc_trailing_order_terminator_adds_no_pixels(self) -> None:
        # Exact example from IVOA MOC 2.0 REC section 4.3.2.
        uniq = prepare.parse_ascii_moc(b"1/1 2 4 2/12-14 21 23 25 8/")
        expected = {
            prepare.uniq_from_order_ipix(1, p) for p in (1, 2, 4)
        } | {
            prepare.uniq_from_order_ipix(2, p) for p in (12, 13, 14, 21, 23, 25)
        }
        self.assertEqual(uniq, expected)

    def test_json_sfmoc_extracts_only_spatial_s_blocks(self) -> None:
        payload = [
            {"f": {"0": [0, 1]}, "s": {"3": [5, 6]}},
            {"f": {"0": []}, "s": {"3": [7], "8": []}},
        ]
        orders = prepare.parse_orders_payload(payload)
        self.assertEqual(set(orders), {3})
        self.assertEqual(orders[3].tolist(), [5, 6, 7])

    def test_orders_sky_fraction_handles_zero_start_interval(self) -> None:
        fraction = prepare.orders_sky_fraction({0: np.array([0, 1], dtype=np.int64)})
        self.assertAlmostEqual(fraction, 2.0 / 12.0, places=10)
        single = prepare.orders_sky_fraction({1: np.array([3], dtype=np.int64)})
        self.assertAlmostEqual(single, 1.0 / 48.0, places=10)

    def test_polygon_groups_are_simple_rings_in_closed_l_strip(self) -> None:
        # Northern Galactic cap b > 30° drawn on a closed [-180, 180] grid.
        lon = np.linspace(-180.0, 180.0, 361)
        lat = np.linspace(-90.0, 90.0, 181)
        lon_g, lat_g = np.meshgrid(lon, lat)
        grid = (lat_g > 30.0)
        grid[:, -1] = grid[:, 0]
        groups, outers = prepare.extract_polygon_groups(grid, apply_closing=False, min_hole_area=0.5)
        self.assertTrue(groups)
        self.assertEqual(len(groups), len(outers))
        for g in groups:
            if not g.get("allsky"):
                ring = g["outer"]
                self.assertGreaterEqual(len(ring), 3)
                for l, b in ring:
                    self.assertGreaterEqual(l, -180.0)
                    self.assertLessEqual(l, 180.0)
                    self.assertGreaterEqual(b, -90.0)
                    self.assertLessEqual(b, 90.0)


class CoordinateTests(unittest.TestCase):
    def test_galactic_center_conversion(self) -> None:
        lon, lat = build.equatorial_to_galactic(266.4051, -28.936175)
        self.assertLess(min(abs(lon), abs(lon - 360.0)), 0.02)
        self.assertLess(abs(lat), 0.02)

    def test_pleiades_conversion(self) -> None:
        lon, lat = build.equatorial_to_galactic(56.75, 24.1167)
        self.assertAlmostEqual(lon, 166.57, delta=0.02)
        self.assertAlmostEqual(lat, -23.52, delta=0.02)

    def test_manual_equatorial_circles_are_converted(self) -> None:
        survey = {"id": "test", "access": ["https://example.org/data"]}
        result = build.convert_manual(
            {"type": "circles", "frame": "equatorial", "circles": [[266.4051, -28.936175, 1.0]], "method": "official-boundary"},
            survey,
        )
        lon, lat, radius = result["circles"][0]
        self.assertEqual(result["frame"], "galactic")
        self.assertLess(min(abs(lon), abs(lon - 360.0)), 0.02)
        self.assertLess(abs(lat), 0.02)
        self.assertEqual(radius, 1.0)

    @staticmethod
    def _point_in_ring(lon: float, lat: float, ring: list) -> bool:
        inside = False
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i]
            xj, yj = ring[j]
            if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
                inside = not inside
            j = i
        return inside

    def test_equatorial_polygons_keep_absolute_ra_position(self) -> None:
        # Square at RA 100..110, Dec 10..20 must NOT be translated to RA ~ 0.
        groups, _ = build.equatorial_polygons_to_groups([[[100.0, 10.0], [110.0, 10.0], [110.0, 20.0], [100.0, 20.0], [100.0, 10.0]]])
        self.assertTrue(groups)
        target_l, target_b = build.equatorial_to_galactic(105.0, 15.0)
        wrong_l, wrong_b = build.equatorial_to_galactic(5.0, 15.0)

        def contained(lon: float, lat: float) -> bool:
            lon = ((lon + 180.0) % 360.0) - 180.0
            for g in groups:
                if g.get("allsky"):
                    continue
                if self._point_in_ring(lon, lat, g["outer"]) and not any(
                    self._point_in_ring(lon, lat, h) for h in (g.get("holes") or [])
                ):
                    return True
            return False

        self.assertTrue(contained(target_l, target_b))
        self.assertFalse(contained(wrong_l, wrong_b))


class BuildInvariantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.survey_payload = json.loads((DATA / "surveys.json").read_text(encoding="utf-8"))
        cls.surveys = cls.survey_payload["surveys"]
        cls.generated = json.loads((DATA / "footprints.json").read_text(encoding="utf-8"))
        cls.manual = json.loads((DATA / "manual_footprints.json").read_text(encoding="utf-8"))
        cls.footprints = build.resolve_footprints(cls.surveys, cls.generated, cls.manual)

    def test_every_published_survey_has_geometry(self) -> None:
        published = [survey for survey in self.surveys if survey.get("publicationState") != "draft"]
        missing = [survey["id"] for survey in published if survey["id"] not in self.footprints]
        self.assertEqual(missing, [])
        self.assertTrue(set(self.footprints).issubset({survey["id"] for survey in self.surveys}))

    def test_every_geometry_passes_validator(self) -> None:
        for survey_id, footprint in self.footprints.items():
            with self.subTest(survey=survey_id):
                self.assertEqual(validate.validate_geometry(footprint), [])

    def test_survey_precision_matches_resolved_geometry(self) -> None:
        methods = set(validate.VALID_METHODS)
        for survey in self.surveys:
            footprint = self.footprints.get(survey["id"])
            if not footprint:
                continue
            with self.subTest(survey=survey["id"]):
                self.assertIn(footprint.get("method"), methods)
                self.assertEqual(survey["mapPrecision"], footprint["method"])
                if footprint.get("note"):
                    self.assertEqual(survey["mapNote"], footprint["note"])

    def test_survey_ids_are_unique(self) -> None:
        ids = [survey["id"] for survey in self.surveys]
        self.assertEqual(len(ids), len(set(ids)))

    def test_common_acronyms_have_short_names(self) -> None:
        expected = {"sdss": "SDSS", "lamost": "LAMOST", "ogle": "OGLE"}
        by_id = {survey["id"]: survey for survey in self.surveys}
        for survey_id, short_name in expected.items():
            with self.subTest(survey=survey_id):
                self.assertEqual(by_id[survey_id].get("shortName"), short_name)

    def test_drafts_have_reasons(self) -> None:
        drafts = [survey for survey in self.surveys if survey.get("publicationState") == "draft"]
        for survey in drafts:
            with self.subTest(survey=survey["id"]):
                self.assertTrue(survey.get("draftReason"))

    def test_resolved_polygon_groups_stay_in_closed_l_strip(self) -> None:
        for survey_id, footprint in self.footprints.items():
            for g in footprint.get("polygonGroups") or []:
                rings = (g.get("holes") or []) + ([] if g.get("allsky") else [g.get("outer")])
                for ring in rings:
                    if not ring:
                        continue
                    for lon, lat in ring:
                        with self.subTest(survey=survey_id):
                            self.assertGreaterEqual(lon, -180.0)
                            self.assertLessEqual(lon, 180.0)
                            self.assertGreaterEqual(lat, -90.0)
                            self.assertLessEqual(lat, 90.0)


class FootprintFrameAndExtractionTests(unittest.TestCase):
    def test_sample_grid_uses_galactic_frame_not_raw_ra_dec(self) -> None:
        import healpy as hp
        from astropy.coordinates import SkyCoord
        import astropy.units as u

        nside = prepare.TARGET_NSIDE
        mask = np.zeros(hp.nside2npix(nside), dtype=bool)
        gc = SkyCoord(0.0 * u.deg, 0.0 * u.deg, frame="galactic").icrs
        mask[hp.ang2pix(nside, gc.ra.deg, gc.dec.deg, nest=True, lonlat=True)] = True
        grid = prepare.sample_grid(mask)
        lons = np.linspace(-180.0, 180.0, grid.shape[1])
        lats = np.linspace(-90.0, 90.0, grid.shape[0])
        # Node nearest to (l=0, b=0) must be True; anti-centre (l=180, b=0) must be False.
        col_gc = int(np.argmin(np.abs(lons - 0.0)))
        row_gc = int(np.argmin(np.abs(lats - 0.0)))
        self.assertTrue(bool(grid[row_gc, col_gc]))
        col_anti = int(np.argmin(np.abs(lons - 179.0)))
        self.assertFalse(bool(grid[row_gc, col_anti]))

    def test_c_shaped_boundary_touching_all_edges_is_not_allsky(self) -> None:
        lon = np.linspace(-180.0, 180.0, 721)
        lat = np.linspace(-90.0, 90.0, 361)
        L, B = np.meshgrid(lon, lat)
        # Cutout touches l=-180 edge over b in [-40, 90]: outer contour touches all four
        # bbox sides yet encloses only ~94% of the chart rectangle, not the whole sky.
        grid = ~((L < -150.0) & (B > -40.0))
        grid[:, -1] = grid[:, 0]
        groups, _ = prepare.extract_polygon_groups(grid, apply_closing=False, eps=0.2)
        self.assertTrue(groups)
        self.assertFalse(any(g.get("allsky") for g in groups))
        iou, drawn_frac = prepare.groups_containment_metrics(groups, grid, sample_n=30000)
        self.assertGreater(iou, 0.97)
        self.assertAlmostEqual(drawn_frac, float(grid[:, :-1].mean()), delta=0.03)


class TemplateMatrixTests(unittest.TestCase):
    def test_frontend_equat_to_galactic_matrix_matches_astropy(self) -> None:
        import re

        html = (ROOT / "scripts" / "template.html").read_text(encoding="utf-8")
        m = re.search(r"function equatToGalactic\(ra, dec\)\s*\{(.*?)\n\s*\}", html, re.S)
        self.assertIsNotNone(m, "equatToGalactic function not found in template.html")
        body = m.group(1)
        coeffs: list[float] = []
        for var in ("xg", "yg", "zg"):
            line_m = re.search(rf"const {var}\s*=\s*([^;]+);", body)
            self.assertIsNotNone(line_m, f"Missing {var} assignment")
            expr = line_m.group(1)
            # Parse 'a * x - b * y + c * z' after removing spaces (split on +/- boundaries).
            cleaned = expr.replace(" ", "")
            parts = re.split(r"(?=[+-])", cleaned)
            vals = []
            for part in parts:
                if not part:
                    continue
                val = float(part.split("*")[0])
                vals.append(val)
            self.assertEqual(len(vals), 3, f"Unexpected term count for {var}: {parts}")
            coeffs.extend(vals)
        m_front = np.array(coeffs, dtype=float).reshape(3, 3)
        m_back = np.asarray(prepare.gal_to_icrs_matrix(), dtype=float).T
        max_diff = float(np.max(np.abs(m_front - m_back)))
        self.assertLess(max_diff, 1e-12, f"Frontend equatToGalactic matrix differs from astropy matrix by {max_diff}")


class MetadataSpecAndTapTests(unittest.TestCase):
    def test_validate_metadata_rules_pass_on_all_real_surveys(self) -> None:
        surveys = json.loads((DATA / "surveys.json").read_text(encoding="utf-8"))["surveys"]
        all_errors = []
        for survey in surveys:
            all_errors.extend(validate.validate_metadata_rules(survey))
        self.assertEqual(all_errors, [])

    def test_metadata_rules_detect_regressions(self) -> None:
        base = {
            "id": "synthetic",
            "publicationState": "published",
            "regionType": "wide-field",
            "unitNote": "AB mag",
            "depth": {"g": 24.5},
            "resolution": {"FWHM": "1.0″"},
        }
        self.assertEqual(validate.validate_metadata_rules(base), [])
        bad_d = dict(base, depth={"深度口径说明": "随条件变化"})
        self.assertTrue(any("depth" in e for e in validate.validate_metadata_rules(bad_d)))
        bad_tpl = dict(base, depth={"x": "事件/暂现源巡天的灵敏度以触发阈值表示"})
        self.assertTrue(any("generic template" in e for e in validate.validate_metadata_rules(bad_tpl)))
        bad_r = dict(base, resolution={"分辨率说明": "见官方文档"})
        self.assertTrue(any("resolution" in e for e in validate.validate_metadata_rules(bad_r)))
        no_unit = dict(base, unitNote="")
        self.assertTrue(any("unitNote" in e for e in validate.validate_metadata_rules(no_unit)))
        bad_dialect = dict(base, tap={
            "endpoint": "https://datalab.noirlab.edu/tap", "sync": "https://datalab.noirlab.edu/tap/sync",
            "table": "t.t", "adql": "SELECT ra FROM t.t WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', 1, 2, 0.1)) = 1",
            "verifiedOn": "2026-12-22", "service": "datalab",
        })
        self.assertTrue(any("q3c_radial_query" in e for e in validate.validate_metadata_rules(bad_dialect)))

    def test_doi_name_and_unit_band_regression_guards(self) -> None:
        base = {
            "id": "synthetic", "publicationState": "published", "regionType": "wide-field",
            "bandGroup": ["radio"], "unitNote": "流量密度单位 mJy/beam",
            "depth": {"rms": "0.2 mJy/beam"}, "resolution": {"FWHM": "30″"},
            "sources": ["https://doi.org/10.1093/mnras/sty089"],
        }
        self.assertEqual(validate.validate_metadata_rules(base), [])
        bad_un = dict(base, unitNote="波长单位 Å 或 nm；选源星等不等于单谱探测极限")
        self.assertTrue(any("unitNote phrase" in e for e in validate.validate_metadata_rules(bad_un)))
        bad_doi = dict(base, sources=base["sources"] + ["https://doi.org/10.1051/0004-6361/202038879"])
        self.assertTrue(any("wrong/unregistered DOI" in e for e in validate.validate_metadata_rules(bad_doi)))
        bad_404_doi = dict(base, access=["https://doi.org/10.71621/n9hd-sj09"])
        self.assertTrue(any("wrong/unregistered DOI" in e for e in validate.validate_metadata_rules(bad_404_doi)))
        bad_name = dict(base, name="Southern External Galaxy Infrared Milky Way Survey")
        self.assertTrue(any("wrong survey full name" in e for e in validate.validate_metadata_rules(bad_name)))


class FrontendJsFunctionTests(unittest.TestCase):
    @staticmethod
    def _extract_fn(src: str, name: str) -> str:
        start = src.find(f"function {name}(")
        assert start >= 0, f"function {name} not found in template"
        b0 = src.find("{", start)
        depth = 0
        i = b0
        while i < len(src):
            ch = src[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[start:i + 1]
            i += 1
        raise AssertionError(f"unbalanced braces for {name}")

    @classmethod
    def _node_harness_code(cls) -> str:
        html = (ROOT / "scripts" / "template.html").read_text(encoding="utf-8")
        js = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
        # Pure formatting span (const PRETTY_SPEC_KEYS .. before accessModeBadges) is DOM-free; verify guard
        pp = js.find("PRETTY_SPEC_KEYS =")
        i0 = js.rfind("const", 0, pp) if pp >= 0 else js.find("function prettySpecKey(")
        i1 = js.find("function accessModeBadges(")
        assert i0 >= 0 and i1 > i0
        span = js[i0:i1]
        assert "document." not in span and "window." not in span
        coord_fns = "\n".join(cls._extract_fn(js, n) for n in (
            "equatToGalactic", "parseCoordinateValue", "parseCoordinatesInput", "finalizeParsedPair"
        ))
        surveys = json.loads((DATA / "surveys.json").read_text(encoding="utf-8"))["surveys"]
        minimal = [
            {"id": s["id"], "publicationState": s["publicationState"], "depth": s.get("depth"), "resolution": s.get("resolution")}
            for s in surveys
        ]
        inputs = [
            "83.6332 +22.0145",
            "05:34:31.968 +22:00:52.2",
            "05h34m31.968s +22d00m52.2s",
            "05 34 31.968 +22 00 52.2",
            "83.6332, +22.0145",
        ]
        harness = f"""
const DEG = Math.PI / 180;
const RAD = 180 / Math.PI;
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const esc = (s) => String(s);
{span}
{coord_fns}
const SURVEYS = {json.dumps(minimal, ensure_ascii=False)};
const INPUTS = {json.dumps(inputs, ensure_ascii=False)};
const parsed = INPUTS.map((s) => parseCoordinatesInput(s, "equatorial"));
const ref = equatToGalactic(83.6332, 22.0145);
const galDecimal = parseCoordinatesInput("184.557 -5.784", "galactic");
const negDec = parseCoordinateValue("-05d23m28s", false);
const headlines = SURVEYS.map((s) => headlineSpecText(s));
process.stdout.write(JSON.stringify({{ parsed, ref, galDecimal, negDec, headlines, ids: SURVEYS.map((s) => s.id) }}));
"""
        return harness

    def test_coordinate_formats_and_headline_strings(self) -> None:
        code = self._node_harness_code()
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
                f.write(code)
                tmp_path = f.name
            proc = subprocess.run(["node", tmp_path], capture_output=True, text=True, timeout=60)
        finally:
            if tmp_path:
                Path(tmp_path).unlink(missing_ok=True)
        self.assertEqual(proc.returncode, 0, f"Node harness failed:\n{proc.stderr}")
        out = json.loads(proc.stdout)

        # 5 equivalent equatorial string formats for Crab direction -> galactic [l, b]
        ref_l, ref_b = out["ref"]
        self.assertEqual(len(out["parsed"]), 5)
        for pair in out["parsed"]:
            self.assertIsNotNone(pair, "parseCoordinatesInput returned null for valid format")
            dl = (pair[0] - ref_l + 180.0) % 360.0 - 180.0
            self.assertLess(abs(dl), 1e-4, f"l mismatch: {pair} vs {out['ref']}")
            self.assertLess(abs(pair[1] - ref_b), 1e-4, f"b mismatch: {pair} vs {out['ref']}")
        self.assertLess(abs(out["galDecimal"][0] - 184.557), 1e-6)
        self.assertLess(abs(out["galDecimal"][1] - (-5.784)), 1e-6)
        self.assertLess(abs(out["negDec"] - (-(5 + 23 / 60 + 28 / 3600))), 1e-6)

        published_ids = {
            s["id"] for s in json.loads((DATA / "surveys.json").read_text(encoding="utf-8"))["surveys"]
            if s["publicationState"] != "draft"
        }
        self.assertEqual(len(out["headlines"]), len(out["ids"]))
        for hid, text in zip(out["ids"], out["headlines"]):
            with self.subTest(survey=hid):
                self.assertIsInstance(text, str)
                self.assertNotIn("undefined", text)
                self.assertNotIn("NaN", text)
                self.assertNotIn("[object Object]", text)
                self.assertLessEqual(len(text), 90)
                if hid in published_ids:
                    self.assertTrue(text.strip(), f"empty headline for published {hid}")


    def test_round6_responsive_wrap_css_present(self) -> None:
        html = (ROOT / "scripts" / "template.html").read_text(encoding="utf-8")
        self.assertIn(".step-list { min-width: 0; grid-template-columns: minmax(0, 1fr); }", html)
        self.assertIn(".callout li, .callout p", html)
        self.assertIn(".detail-title-row h1 { font-size: clamp(26px, 9vw, 40px); }", html)

    def test_mobile_nav_visibility_scroll_lock_and_resize_reset(self) -> None:
        html = (ROOT / "scripts" / "template.html").read_text(encoding="utf-8")
        self.assertIn(".btn.menu-toggle { display: none; }", html)
        pre_mobile = html.split("@media (max-width: 920px)", 1)[0]
        self.assertNotIn("body.menu-open { overflow: hidden; }", pre_mobile)
        mobile_block = html.split("@media (max-width: 920px)", 1)[1].split("@media (max-width: 680px)", 1)[0]
        self.assertIn("body.menu-open { overflow: hidden; }", mobile_block)
        self.assertIn(".btn.menu-toggle { display: inline-flex; }", mobile_block)
        self.assertIn("@media (min-width: 921px)", html)
        self.assertIn("window.matchMedia(\"(max-width: 920px)\")", html)
        self.assertIn('mobileNavMedia.addEventListener("change"', html)
        self.assertIn("if (!nav || !mobileNavMedia.matches)", html)

    def test_map_click_handled_before_button_guard(self) -> None:
        html = (ROOT / "scripts" / "template.html").read_text(encoding="utf-8")
        start = html.index('document.addEventListener("click", async (event) => {')
        handler_head = html[start:start + 3600]
        self.assertIn('event.target.closest("svg[data-interactive-map]")', handler_head)
        map_idx = handler_head.index('event.target.closest("svg[data-interactive-map]")')
        guard_idx = handler_head.index("if (!target) return;")
        self.assertLess(map_idx, guard_idx, "Map click handler must run before button/link early return")


if __name__ == "__main__":
    unittest.main(verbosity=2)
