"""اختبارات LEO PREDICT — كلها على بيانات حقيقية أو حالات حقيقية، بدون شبكة."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
os.environ.setdefault("DATABASE_PATH", os.path.join(tempfile.gettempdir(), "leo_test.db"))

from engines.football import Match, fit_model, poisson_probability, predict  # noqa: E402
from engines.tennis import EloTable, elo_expected_score, predict_upcoming  # noqa: E402


class TestFootballEngine(unittest.TestCase):
    def test_poisson_zero(self):
        self.assertAlmostEqual(poisson_probability(0, 0), 1.0)

    def test_model_on_real_season(self):
        """نموذج حقيقي على موسم إنجليزي كامل من الملفات المخزنة."""
        path = os.path.join(BASE, "data", "fixtures", "39_2022.json")
        with open(path, encoding="utf-8") as fh:
            items = json.load(fh)["response"]
        matches = []
        for i in items:
            if i["fixture"]["status"]["short"] != "FT":
                continue
            matches.append(
                Match(
                    datetime.fromisoformat(i["fixture"]["date"].replace("Z", "+00:00")),
                    i["teams"]["home"]["id"],
                    i["teams"]["away"]["id"],
                    i["goals"]["home"],
                    i["goals"]["away"],
                )
            )
        self.assertGreater(len(matches), 300)
        params = fit_model(matches)
        self.assertIsNotNone(params)
        self.assertGreater(params.n_matches, 300)
        self.assertGreater(params.mu, 0.5)
        self.assertGreater(params.home_adv, 1.0)  # أفضلية الأرض موجبة في الواقع

        home_id = matches[-1].home_id
        away_id = matches[-1].away_id
        pred = predict(params, home_id, away_id)
        self.assertIsNotNone(pred)
        total = sum(pred["probs"].values())
        self.assertAlmostEqual(total, 1.0, places=6)
        for key in ("home", "draw", "away"):
            self.assertGreater(pred["probs"][key], 0.0)
            self.assertLess(pred["probs"][key], 1.0)

    def test_unknown_team_returns_none(self):
        """لو الفريق مش موجود في النموذج، مفيش توقع (مفيش تخمين)."""
        matches = []
        for i in range(30):
            matches.append(Match(datetime(2024, 1, 1, tzinfo=timezone.utc).replace(day=1 + (i % 28)), 1, 2, 2, 1))
            matches.append(Match(datetime(2024, 2, 1, tzinfo=timezone.utc).replace(day=1 + (i % 28)), 2, 1, 1, 1))
        params = fit_model(matches)
        self.assertIsNone(predict(params, 1, 999))


class TestTennisEngine(unittest.TestCase):
    def test_elo_equal(self):
        self.assertAlmostEqual(elo_expected_score(1500, 1500), 0.5)

    def test_insufficient_data_no_prediction(self):
        """لاعب مبارياته قليلة = مفيش توقع خالص."""
        table = EloTable()
        table.update("a", "b", "Hard")
        self.assertIsNone(predict_upcoming(table, "a", "b", "Hard"))
        self.assertIsNone(predict_upcoming(table, "a", "unknown", "Hard"))

    def test_prediction_after_enough_matches(self):
        table = EloTable()
        for _ in range(8):
            table.update("a", "b", "Hard")
        pred = predict_upcoming(table, "a", "b", "Hard")
        self.assertIsNotNone(pred)
        self.assertGreater(pred["a"], 0.5)
        self.assertAlmostEqual(pred["a"] + pred["b"], 1.0, places=6)


class TestCards(unittest.TestCase):
    def test_football_card_renders(self):
        from cards.render import render_football_card

        png = render_football_card(
            league_name="الدوري المصري الممتاز",
            home_name="الأهلي",
            away_name="الزمالك",
            kickoff_text="اليوم 20:00",
            probs={"home": 0.42, "draw": 0.28, "away": 0.30},
            lambda_home=1.35,
            lambda_away=1.10,
            data_note="اختبار",
        )
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertGreater(len(png), 20000)


class TestPromoAndPublish(unittest.TestCase):
    def setUp(self):
        from data import store

        store.init_db()
        self.store = store

    def test_env_promo_on_and_off(self):
        self.store.sync_env_promo("LEO70", True, 70)
        codes = {p["code"]: p for p in self.store.list_promos()}
        self.assertIn("LEO70", codes)
        self.assertEqual(codes["LEO70"]["active"], 1)
        self.assertEqual(codes["LEO70"]["value"], 70)

        self.store.sync_env_promo("LEO70", False, 70)
        codes = {p["code"]: p for p in self.store.list_promos()}
        self.assertEqual(codes["LEO70"]["active"], 0)

    def test_publish_blocked_when_disabled(self):
        from services import publisher

        self.store.set_setting("publish_enabled", "0")
        self.store.save_prediction(
            {
                "fixture_id": "test:1",
                "sport": "football",
                "kickoff": "2024-12-01T15:00:00+00:00",
                "league_name": "اختبار",
                "home_name": "أ",
                "away_name": "ب",
                "p_home": 0.4,
                "p_draw": 0.3,
                "p_away": 0.3,
                "pick": "home",
                "pick_confidence": 0.4,
                "status": "draft",
            }
        )
        pred = [p for p in self.store.predictions_by_status("draft", limit=50) if p["fixture_id"] == "test:1"][0]
        res = publisher.publish(pred["id"])
        self.assertFalse(res["ok"])
        self.assertIn("النشر متوقف", res["error"])

    def test_publish_blocked_without_approval(self):
        from services import publisher

        self.store.set_setting("publish_enabled", "1")
        self.store.set_setting("review_required", "1")
        pred = [p for p in self.store.predictions_by_status("draft", limit=50) if p["fixture_id"] == "test:1"][0]
        res = publisher.publish(pred["id"])
        self.assertFalse(res["ok"])
        self.assertIn("موافقة", res["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

class TestBotEntrypoint(unittest.TestCase):
    def test_main_guard_is_last(self):
        """حارس __main__ لازم يبقى آخر حاجة في bot.py — أي def بعده مش موجود وقت التشغيل."""
        import ast

        path = os.path.join(BASE, "bot.py")
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        last = tree.body[-1]
        self.assertIsInstance(last, ast.If, "آخر عنصر في bot.py مش حارس __main__")
        test = last.test
        self.assertIsInstance(test, ast.Compare)
        names = [n.id for n in ast.walk(last) if isinstance(n, ast.Name)]
        self.assertIn("main", names)

