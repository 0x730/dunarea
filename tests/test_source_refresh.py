"""Contracts for absent publications, catalog rollover and expired inputs."""

import hashlib
import os
import tempfile
import unittest
from datetime import date
from unittest import mock
from urllib.parse import urlparse

import anomalii
import connectors as C
import romania
import server


class Today(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 30)


def uncached(key, ttl, fetch, **kwargs):
    return {"data": fetch(), "stale": False, "cache_age_s": 0}


class SourceRefreshTests(unittest.TestCase):
    def setUp(self):
        for patch in (mock.patch.object(C, "date", Today),
                      mock.patch.object(C, "cached", side_effect=uncached),
                      mock.patch.object(C, "daily_snapshot")):
            patch.start()
            self.addCleanup(patch.stop)
        anomalii._track_reset()
        self.addCleanup(anomalii._track_reset)

    @staticmethod
    def post(day="2026-12-11", text="Proiect de monitorizare pe Dunăre"):
        return {"date": day + "T12:00:00", "title": {"rendered": "Comunicat"},
                "link": "https://rowater.ro/comunicat/", "content": {"rendered": text}}

    def test_quiet_anar_window_is_not_a_failed_fetch_or_observation(self):
        for posts in ([], [self.post()]):
            with self.subTest(count=len(posts)), mock.patch.object(C, "http_json", return_value=posts):
                d = server.api_anar_resources({})
                self.assertEqual(d["status"], "no_bulletin")
                self.assertFalse(d["available"] or d["current"] or d["stale"])
                self.assertIsNone(d["age_days"])
                self.assertNotIn("reservoirs", d)
        C.daily_snapshot.assert_not_called()

    def test_invalid_or_incomplete_anar_response_does_not_clear_incident(self):
        for value in (None, {}, [{}], [self.post("not-a-date")], [self.post()] * 100,
                      [{**self.post(), "content": {}}]):
            with self.subTest(value=str(value)[:55]), mock.patch.object(C, "http_json", return_value=value):
                with self.assertRaises(RuntimeError):
                    C.anar_water_resources()
        with mock.patch.object(C, "http_json", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                C.anar_water_resources()
        C.daily_snapshot.assert_not_called()

    def test_future_and_expired_anar_cannot_be_current(self):
        body = "Coeficientul de umplere în principalele 40 de lacuri este 65%"
        real, future = self.post("2026-12-16", body), self.post("2026-12-31", body)
        parsed = C._parse_anar_water_resources_posts([future, real], Today.today())
        self.assertEqual(parsed["published"], "2026-12-16")
        self.assertTrue(parsed["current"])
        for day, stale in [("2026-12-31", False), ("2026-12-16", True), ("2026-12-15", False)]:
            hit = {"data": {**parsed, "published": day}, "stale": stale}
            with mock.patch.object(C, "cached", return_value=hit):
                self.assertFalse(C.anar_water_resources()["data"]["current"])

    def test_supply_assessment_requires_an_explicit_unambiguous_statement(self):
        purpose = "pentru alimentarea în sistem centralizat"
        decline = "rezervele de apă sunt în scădere"
        for wording, expected in (
                ("volumul de apă este suficient", True),
                ("volumul de apă este insuficient", False),
                ("volumul de apă nu este suficient", False),
                ("volumul de apă nu este încă suficient", False),
                (f"volumul de apă fiind suficient {purpose}", True),
                ("volumul de apă fiind suficient pentru asigurarea fără restricții "
                 "a alimentării cu apă în sistem centralizat", True),
                (f"volumul de apă nefiind suficient {purpose}", False),
                ("rezervele de apă sunt insuficiente", False),
                (decline, None),
                (f"{decline}, dar volumul de apă este suficient {purpose}", True),
                ("volumul de apă nu este insuficient", None),
                ("nu se confirmă că volumul de apă este suficient", None),
                ("volumul de apă ar putea fi suficient", None),
                ("volumul de apă este suficient pentru irigații", None),
                (f"dacă se reduc consumurile, volumul de apă este suficient {purpose}", None),
                ("în unele localități, volumul de apă este insuficient", None),
                (f"volumul de apă este suficient {purpose}, dar în unele localități, "
                 "volumul de apă este insuficient", None),
                ("volumul de apă este insuficient. În alte localități este suficient", None),
                ("volumul de apă este suficient, dacă se reduc consumurile", None),
                ("volumul de apă este suficient. Volumul de apă este insuficient", None)):
            with self.subTest(wording=wording):
                body = f"În principalele 40 de lacuri, {wording}."
                d = C._parse_anar_water_resources_posts([self.post("2026-12-29", body)], Today.today())
                self.assertIs(d["reservoirs"]["sufficient_for_centralized_supply"], expected)
                report = romania.build_report({}, {}, {}, {}, {}, {}, "2026-12-30", water_resources=d)
                claim = next(c for c in report["claims"] if c["key"] == "romania_scope")
                self.assertIs("volume suficiente" in claim["conclusion"], expected is True)
                self.assertIs("volume insuficiente" in claim["conclusion"], expected is False)

    def test_assessment_is_bound_to_the_national_statement(self):
        national = "în principalele 40 de lacuri, volumul de apă este suficient"
        for body in (f"Dacă se reduc consumurile, {national}.",
                     f"Nu se poate confirma că {national}.",
                     f"Este fals că {national}.",
                     "În principalele 40 de lacuri, gradul de umplere este 62%. "
                     "În zona afectată, volumul de apă este insuficient.",
                     f"În caz de ploaie, {national}."):
            with self.subTest(body=body):
                d = C._parse_anar_water_resources_posts([self.post("2026-12-29", body)], Today.today())
                self.assertIsNone(d["reservoirs"]["sufficient_for_centralized_supply"])

    def test_pre_refresh_anar_assessment_is_not_reused(self):
        body = "În principalele 40 de lacuri, volumul de apă nefiind suficient."
        posts = [self.post("2026-12-29", body)]
        old = C._parse_anar_water_resources_posts(posts, Today.today())
        old["reservoirs"]["sufficient_for_centralized_supply"] = True

        def previous_cache(key, ttl, fetch):
            if key == "anar:water-resources:v1":
                return {"data": old, "stale": False, "cache_age_s": 1}
            return uncached(key, ttl, fetch)

        with mock.patch.object(C, "cached", side_effect=previous_cache), \
                mock.patch.object(C, "http_json", return_value=posts):
            out = server.api_anar_resources({})
            self.assertFalse(out["reservoirs"]["sufficient_for_centralized_supply"])

    def test_composed_water_report_expires_at_midnight_or_on_delivery_failure(self):
        for published, fallback, current in [("2026-12-16", False, True),
                                             ("2026-12-16", True, False),
                                             ("2026-12-15", False, False)]:
            water = {"current": True, "available": True, "published": published,
                     "reservoirs": {"fill_pct": 52, "volume_billion_m3": 2.4},
                     "restrictions": {"drinking_water": False}}
            before = romania.build_report({}, {}, {}, {}, {}, {}, "2026-12-29", water_resources=water)
            hit = {"data": before, "stale": fallback, "cache_age_s": 180}
            with self.subTest(published=published, fallback=fallback), \
                    mock.patch.object(C, "cached", return_value=hit), \
                    mock.patch.object(C, "copernicus_land_context", return_value={"data": {}}), \
                    mock.patch.object(C, "earthdata_satellite_catalog", return_value={"data": {}}), \
                    mock.patch.object(C, "entsoe_irongates", return_value={}), \
                    mock.patch.object(C, "grdc_series", return_value={}):
                out = server.api_romania({})
                claim = next(c for c in out["claims"] if c["key"] == "romania_scope")
                self.assertIs(out["water_resources"]["current"], current)
                self.assertEqual(out["water_resources"]["age_days"], 14 if published.endswith("16") else 15)
                self.assertEqual(claim["evidence"]["anar_water_resources"], out["water_resources"])
                self.assertIs("ANAR" in claim["conclusion"], current)
                self.assertIs("gradul curent" in " ".join(out["missing_for_national_verdict"]), not current)
                entry = next(s for s in server.api_missing_data({})["entries"] if s["id"] == "anar_reservoirs")
                self.assertEqual(entry["status"], "available" if current else "missing")
                self.assertTrue(before["water_resources"]["current"])

    def test_new_year_operational_notice_blocks_old_audit(self):
        page = ('<a href="https://nuclearelectrica.ro/ir/2027/01/new.pdf">'
                'Resincronizarea Unității 1 CNE Cernavodă</a>'
                '<a href="https://nuclearelectrica.ro/ir/2026/11/RC-U1-decalare.pdf">'
                'Reconectarea Unității 1 CNE Cernavodă</a>')
        with mock.patch.object(C, "http_get", return_value=page) as get:
            result = C.snn_cernavoda_status()["data"]
        self.assertEqual(result["latest_report"]["filename"], "new.pdf")
        self.assertTrue(result["needs_review"])
        get.assert_called_once()

    def test_snn_reviewed_schedule_does_not_establish_actual_operation(self):
        filename = "RC-U1-decalare.pdf"
        page = ('<a href="https://nuclearelectrica.ro/ir/wp-content/uploads/sites/3/2026/11/'
                + filename + '">Reconectarea Unității 1 CNE Cernavodă</a>')
        raw = b"reviewed schedule fixture"
        reviewed = C.SNN_AUDITED_CERNAVODA_REPORTS[filename]
        with mock.patch.dict(reviewed, sha256=hashlib.sha256(raw).hexdigest()), \
                mock.patch.object(C, "http_get", side_effect=[page, raw]):
            d = C.snn_cernavoda_status()["data"]
        self.assertFalse(d["needs_review"])
        self.assertFalse(d["status_available"])
        self.assertFalse(romania._snn_accepted(d, False, date(2026, 11, 12)))
        self.assertFalse(romania._snn_accepted({**d, "status_available": True}, False,
                                               date(2026, 11, 12)))
        self.assertIsNone(d["u2"])
        self.assertIsNone(d["water_related"])

    def test_catalog_timeout_leaves_headroom_for_browser_and_binary_reads(self):
        opener = mock.MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value = b"{}"
        with mock.patch.object(C.urllib.request, "build_opener", return_value=opener), \
                mock.patch.object(C, "_throttle"):
            C._hydroweb_get(C.HYDROWEB_STAC, "fixture")
            self.assertLessEqual(opener.open.call_args.kwargs["timeout"], 12)
            C._hydroweb_get(C.HYDROWEB_STAC, "fixture", raw=True)
            self.assertEqual(opener.open.call_args.kwargs["timeout"], 40)

    def test_old_station_flags_are_reevaluated_without_mutating_snapshot(self):
        def station(day):
            return {"data": day, "segment": "superior", "quality_flags": [],
                    "percentila_lunii": 8, "eligibila_detector": True, "vechime_zile": 1}
        stations = [station(day) for day in ("2026-11-25", "2026-11-24", "2026-12-31")]
        hit = {"data": {"activ": True, "statii": stations, "statii_eligibile": 3},
               "stale": False, "cache_age_s": 100}
        with mock.patch.object(C, "cached", return_value=hit), \
                mock.patch.object(C, "_hydroweb_key", return_value="fixture"):
            out = server.api_hydroweb({})
        self.assertEqual(out["statii_eligibile"], 1)
        self.assertEqual([s["eligibila_detector"] for s in out["statii"]], [True, False, False])
        self.assertEqual(out["statii"][0]["vechime_zile"], 35)
        self.assertEqual(stations[0]["vechime_zile"], 1)

    def test_failed_series_do_not_overwrite_last_hydroweb_measurements(self):
        feature = {"id": "R_DANUBE_DUNA_KM1600@catalog:v1",
                   "assets": {"data.txt": {"href": "https://hydroweb.next.theia-land.fr/data"}}}

        def provider(url, key, raw=False):
            if raw:
                raise TimeoutError
            return {"features": [feature]}

        with mock.patch.object(C, "_hydroweb_key", return_value="fixture"), \
                mock.patch.object(C, "_hydroweb_get", side_effect=provider):
            with self.assertRaises(RuntimeError):
                C.hydroweb_danube()
        C.daily_snapshot.assert_not_called()

    def test_stale_altimetry_cannot_support_a_current_signal(self):
        rows = [{"segment": k, "percentila_lunii": 5, "eligibila_detector": True}
                for k in ("superior", "mijlociu", "inferior")] * 2
        hit = {"data": {"activ": True, "statii": rows}, "stale": True}
        with mock.patch.object(C, "hydroweb_danube", return_value=hit):
            d = anomalii.satellite_check()
        self.assertFalse(d["poate_sustine_context"])
        self.assertIn("hydroweb", anomalii._tracked())

    def test_grace_fallback_is_tracked_in_budget(self):
        times = ["2025-01-01", "2026-01-01"]
        rain = {key: {"time": times, "precip": [1, 1]} for key, *_ in C.UPPER_BASIN_POINTS}
        grace = {"data": {"activ": True, "ultima": {"luna": "2025-08"}}, "stale": True}
        with mock.patch.object(C, "era5_upper_basin", return_value=rain), \
                mock.patch.object(C, "glofas_archive", return_value={"time": times, "discharge": [1, 1]}), \
                mock.patch.object(C, "hydroweb_gravimetry", return_value=grace), \
                mock.patch.object(anomalii, "date", Today):
            budget = anomalii.water_budget()
        self.assertEqual(budget["surse_din_cache"], ["gravimetrie"])
        self.assertTrue(budget["grace"]["stale"])

    def test_expired_derived_report_prevents_use_of_formerly_fresh_satellite_data(self):
        sat = {"poate_sustine_context": True, "status": "shadow_coerent", "mediana_pct": 8}
        grace = {"luna": "2025-08", "stale": False}
        with mock.patch.object(C, "cached", return_value={
                "data": {"satelit": sat, "grace": grace}, "stale": True}):
            self.assertFalse(server.api_anomalii({})["satelit"]["poate_sustine_context"])
            self.assertTrue(server.api_bilant_apa({})["grace"]["stale"])
        self.assertTrue(sat["poate_sustine_context"])
        self.assertFalse(grace["stale"])

    @staticmethod
    def snow(day="2026-12-29", host="thumbnails.dataspace.copernicus.eu"):
        return {"type": "Feature", "collection": C.CDSE_CONTEXT["snow"]["collection"],
                "id": "snow-a", "properties": {"datetime": day + "T04:36:41Z"},
                "assets": {"thumbnail": {"href": f"https://{host}/wms?LAYERS=/snow-a/snow.tiff"}}}

    def test_cdse_cutover_and_empty_primary_retry_same_query(self):
        current, successor = "stac.dataspace.copernicus.eu", "stac.opensearch.dataspace.copernicus.eu"
        for day, first in [(Today(2026, 12, 30), successor), (Today(2027, 1, 12), current)]:
            with self.subTest(day=day), mock.patch.object(Today, "today", return_value=day), \
                    mock.patch.object(C, "http_json", side_effect=[
                        {"type": "FeatureCollection", "features": []},
                        {"type": "FeatureCollection", "features": [self.snow()]}]) as get:
                d = C._cdse_latest_feature("snow", C.CDSE_CONTEXT["snow"])
                self.assertTrue(d["activ"])
                urls = [urlparse(call.args[0]) for call in get.call_args_list]
                self.assertEqual(urls[0].hostname, first)
                self.assertEqual({url.hostname for url in urls}, {successor, current})
                self.assertEqual(urls[0].query, urls[1].query)
                self.assertTrue(all(call.kwargs["timeout"] <= 9 for call in get.call_args_list))

    def test_bad_product_is_not_used_and_one_valid_layer_remains_visible(self):
        invalid = [self.snow("2026-12-31"), self.snow("2026-09-16"), {**self.snow(), "id": "snow-b"},
                   self.snow(host="example.org"), {**self.snow(), "collection": "other"}]
        for feature in invalid:
            with self.subTest(item=feature["properties"]), mock.patch.object(
                    C, "http_json", return_value={"type": "FeatureCollection", "features": [feature]}):
                with self.assertRaises(RuntimeError):
                    C.copernicus_land_context()
        with mock.patch.object(C, "http_json", side_effect=[
                {"type": "FeatureCollection", "features": [self.snow()]}, TimeoutError, TimeoutError]):
            data = C.copernicus_land_context()["data"]
        self.assertTrue(data["straturi"]["snow"]["activ"])
        self.assertFalse(data["straturi"]["soil"]["activ"])

    def test_no_recent_layers_and_expired_fallback_are_not_current_maps(self):
        with mock.patch.object(C, "http_json", return_value={"type": "FeatureCollection", "features": []}):
            self.assertFalse(server.api_copernicus_land({})["activ"])
        old = {"activ": True, "data": "2026-09-16", "thumbnail_url": "https://thumbnails.dataspace.copernicus.eu/wms"}
        hit = {"stale": True, "cache_age_s": 10000000, "data": old}
        with mock.patch.object(C, "cached", return_value=hit):
            d = server.api_copernicus_land({})
        self.assertTrue(d["stale"])
        self.assertFalse(d["activ"])
        self.assertFalse(d["straturi"]["snow"]["activ"])
        self.assertTrue(old["activ"])

    def test_map_cache_separates_same_day_products(self):
        layer = {"activ": True, "data": "2026-12-29", "id": "snow-a",
                 "thumbnail_url": "https://thumbnails.dataspace.copernicus.eu/wms?LAYERS=/snow-a/snow.tiff"}
        png = b"\x89PNG\r\n\x1a\n" + b"x" * 520
        with mock.patch.object(C, "copernicus_land_context", return_value={
                "data": {"straturi": {"snow": layer}}, "stale": False}), \
                mock.patch.object(C, "http_get", return_value=png):
            C.copernicus_land_map("snow")
            first = C.cached.call_args.args[0]
            layer.update(id="snow-b", thumbnail_url=layer["thumbnail_url"].replace("snow-a", "snow-b"))
            C.copernicus_land_map("snow")
            self.assertNotEqual(first, C.cached.call_args.args[0])
            with self.assertRaises(server.BadRequest):
                server.api_copernicus_land_map({"layer": ["snow"], "product": ["snow-a"]})
            self.assertEqual(C.http_get.call_count, 2)


class MapDeliveryTests(unittest.TestCase):
    def test_partial_catalog_failure_retries_without_refetching_good_layer(self):
        requests = []

        def latest(kind, spec, deadline):
            requests.append(kind)
            if requests == ["snow"]:
                raise TimeoutError
            return {"activ": True, "data": "2026-12-29", "id": kind}

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(C, "DB_PATH", os.path.join(tmp, "test.db")), \
                mock.patch.object(C, "_last_fail", {}), mock.patch.object(C, "date", Today), \
                mock.patch.object(C, "_cdse_latest_feature", side_effect=latest), \
                mock.patch.object(C.time, "time", return_value=1000) as clock:
            self.assertFalse(server.api_copernicus_land({})["straturi"]["snow"]["activ"])
            self.assertTrue(server.api_copernicus_land({})["straturi"]["soil"]["activ"])
            self.assertEqual(requests, ["snow", "soil"])
            clock.return_value += C.FAIL_BACKOFF_S + 1
            self.assertTrue(server.api_copernicus_land({})["straturi"]["snow"]["activ"])
            self.assertEqual(requests, ["snow", "soil", "snow"])

    def test_changed_product_and_failed_expired_image_have_distinct_http_errors(self):
        layer = {"activ": True, "id": "snow-a", "data": "2026-12-29",
                 "thumbnail_url": "https://thumbnails.dataspace.copernicus.eu/wms?LAYERS=/snow-a/snow.tiff"}
        png = b"\x89PNG\r\n\x1a\n" + b"x" * 520
        handler = server.Handler.__new__(server.Handler)
        handler.headers = {}
        handler._send = mock.Mock()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(C, "DB_PATH", os.path.join(tmp, "test.db")), \
                mock.patch.object(C, "_last_fail", {}), mock.patch.object(server.traceback, "print_exc"), \
                mock.patch.object(C, "copernicus_land_context", return_value={
                    "data": {"straturi": {"snow": layer}}, "stale": False}), \
                mock.patch.object(C, "http_get", side_effect=[png, TimeoutError]):
            self.assertEqual(C.copernicus_land_map("snow"), png)
            with C._db() as db:
                db.execute("UPDATE cache SET fetched_at = fetched_at - 43201")
            for product, expected in (("snow-b", 400), ("snow-a", 502)):
                with self.subTest(product=product):
                    handler.path = "/api/copernicus-land/map?layer=snow&product=" + product
                    handler.do_GET()
                    self.assertEqual(handler._send.call_args.args[0], expected)
