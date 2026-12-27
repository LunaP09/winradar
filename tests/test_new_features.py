import datetime
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import research

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime.datetime(2026,12,27)
        self.url="https://example.org/gewinnspiel"
        research.FETCH_FINAL_URL.clear()

    def test_explicit_facts(self):
        html="<h1>Gewinnspiel</h1><p>Ohne Kaufpflicht. Newsletter optional. Kein Kundenkonto erforderlich. Wohnsitz in Deutschland. Einmal pro Kalenderwoche. Jetzt sechs Fragen beantworten. Wir verlosen 10 Preise. Teilnahmeschluss: 31.01.2027.</p>"
        f=research.participation_facts(html,self.url,self.now)
        values={k:v["value"] for k,v in f["facts"].items()}
        self.assertEqual(values["purchase"],False)
        self.assertEqual(values["newsletter"],False)
        self.assertEqual(values["account"],False)
        self.assertEqual(values["germany"],True)
        self.assertEqual(values["frequency"],"calendarWeek")
        self.assertEqual(values["questions"],6)
        self.assertEqual(values["prizes"],10)
        self.assertEqual(f["deadline"],"2027-01-31")
        self.assertTrue(all(v["quote"] for v in f["facts"].values()))

    def test_unknown_conflicting_and_nonoriginal(self):
        html="<p>Teilnahme kostenlos. Registrieren. Newsletter abonnieren.</p>"
        self.assertNotIn("purchase",research.participation_facts(html,self.url,self.now)["facts"])
        self.assertNotIn("newsletter",research.participation_facts(html,self.url,self.now)["facts"])
        conflict=html+"<p>Ohne Kaufpflicht. Kaufpflicht besteht.</p>"
        self.assertNotIn("purchase",research.participation_facts(conflict,self.url,self.now)["facts"])
        self.assertIsNone(research.participation_facts(html,"https://example.org/teilnahmebedingungen",self.now))
        self.assertIsNone(research.participation_facts(html,"https://gewinnspielchecker.de/gewinnspiel/test",self.now))

    def test_targeted_run_preserves_feed(self):
        old={"items":[{"id":"a","url":"https://example.org/a","title":"A","end":"2027-01-20"}],"researchHistory":[{"updated":"2026-12-26"}]}
        hit={"id":"niche-123","url":"https://example.org/airwrap","title":"Dyson Airwrap gewinnen","end":"2027-01-10"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(research,"niche_search",return_value=[hit]):
            p=Path(tmp)/"giveaways.json"
            research.targeted_research(p,old,self.now,"Dyson Airwrap")
            data=json.loads(p.read_text())
            self.assertEqual({x["id"] for x in data["items"]},{"a","niche-123"})
            self.assertEqual(len(data["researchHistory"]),1)
            self.assertEqual(data["targetedSearch"]["new"],1)
            self.assertEqual(data["targetedSearch"]["query"],"Dyson Airwrap")


class SeasonalAndClosedTests(unittest.TestCase):
    def test_advent_series_not_generic_winter_contest(self):
        self.assertTrue(research.seasonal({"title":"Mathe im Advent 2026: 24 Aufgaben"}))
        self.assertTrue(research.seasonal({"title":"Physik im Advent 2026"}))
        self.assertFalse(research.seasonal({"title":"Weihnachtsgewinnspiel bis 10.01.2027"}))

    def test_explicit_closed_page_not_generic_mention(self):
        u="https://example.org/gewinnspiel"
        self.assertIn("ausdrücklich beendet",research.page_participation("<h1>Das Gewinnspiel ist bereits beendet</h1>",u))
        self.assertIn("ausdrücklich beendet",research.page_participation("<p>Das Gewinnspiel ist beendet.</p>",u))
        html="<h1>Neues Gewinnspiel</h1><p>Das Gewinnspiel ist beendet.</p><form id='gewinnspiel'><input name='vorname'><input type='email'></form>"
        self.assertFalse(research.page_participation(html,u,require_evidence=True))

if __name__=="__main__":
    unittest.main()
