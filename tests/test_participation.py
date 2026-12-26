import datetime
import unittest
from unittest.mock import patch, MagicMock
import research

class ParticipationTests(unittest.TestCase):
    def setUp(self):
        research.FETCH_CACHE.clear()
        research.FETCH_FINAL_URL.clear()
        self.now=datetime.datetime(2026,12,26)

    def test_reported_legacy_portal_item(self):
        bad=dict(id="12g-68832",title="Lingener Sterntaler Gewinnspiel: ein Jahr Mietwagen im Seat Ibiza gewinnen",url="https://www.12gewinn.de/gewinnspiel/68832-lingener-sterntaler-gewinnspiel",end="2026-12-30")
        ok=dict(id="another",title="Lingener Sterntaler online 2027",url="https://www.lingener-sterntaler.de/online",end="2027-12-30")
        blocks={}
        self.assertEqual(research.filter_participation([bad,ok],blocks,self.now),[ok])
        self.assertIn(bad["url"],blocks)

    def test_terms_button_is_not_a_portal_fallback(self):
        x={"url":"https://www.12gewinn.de/gewinnspiel/123"}
        research.update_participation_link(x,'<a href="https://organizer.de/teilnahme%62edingungen">Jetzt kostenlos teilnehmen</a>',x["url"],extra=True)
        self.assertTrue(x.get("participationIssue"))
        self.assertEqual(research.filter_participation([x],{},self.now),[])

    def test_real_link_and_separate_terms(self):
        html='<a href="https://organizer.de/teilnahmebedingungen">Teilnahmebedingungen</a><a href="https://organizer.de/gewinnspiel">Jetzt teilnehmen</a>'
        self.assertEqual(research.participation_links(html,"https://www.12gewinn.de/gewinnspiel/123"),("https://organizer.de/gewinnspiel",None))

    def test_http_redirect_to_terms(self):
        u="https://organizer.de/gewinnspiel"
        response=MagicMock()
        response.geturl.return_value="https://organizer.de/teilnahmebedingungen"
        response.read.return_value=b"<h1>Gewinnspiel</h1>"
        with patch("urllib.request.urlopen") as mock:
            mock.return_value.__enter__.return_value=response
            html=research.get(u)
            self.assertTrue(research.page_participation(html,u))
            self.assertEqual(research.get(u),html)
            self.assertEqual(mock.call_count,1)

    def test_terms_title_and_newsletter_not_participation(self):
        html='<title>Teilnahmebedingungen zum Gewinnspiel</title><form id="newsletter"><input type="email" name="email"></form>'
        self.assertTrue(research.page_participation(html,"https://organizer.de/info"))

    def test_physical_requirement_and_free_alternative(self):
        u="https://organizer.de/gewinnspiel"
        html="<h1>Gewinnspiel</h1><p>Für die Teilnahme musst du deinen Glückscode eingeben. Du findest ihn auf dem Rubbellos.</p>"
        self.assertTrue(research.page_participation(html,u))
        self.assertFalse(research.page_participation(html+"<p>Alternativ kostenlos per E-Mail teilnehmen.</p>",u))
        self.assertFalse(research.page_participation("<p>Aktionscode eingeben: SOMMER</p>",u))

    def test_article_search_form_and_valid_contest_form(self):
        u="https://organizer.de/gewinnspiel"
        article='<h1>Ein Artikel über Gewinnspiele</h1><p>Teilnahmeschluss 30.12.2026</p><form id="searchform"><input type="search" name="s"></form>'
        self.assertTrue(research.page_participation(article,u,require_evidence=True))
        form='<h1>Gewinnspiel</h1><form id="gewinnspiel"><input name="vorname"><input type="email" name="email"><label>Newsletter optional</label><button>Teilnehmen</button></form><a href="/teilnahmebedingungen">Teilnahmebedingungen</a>'
        self.assertFalse(research.page_participation(form,u,require_evidence=True))

    def test_rediscovery_and_expiry(self):
        x={"url":"https://directory.example/contest/42","participationIssue":"Redirect auf Rechtstext"}
        blocks={}
        self.assertEqual(research.filter_participation([x],blocks,self.now),[])
        fresh={"url":x["url"]}
        next_day=self.now+datetime.timedelta(days=1)
        persisted=research.current_participation_blocks({"participationBlocks":blocks},next_day)
        self.assertEqual(research.filter_participation([fresh],persisted,next_day),[])
        self.assertEqual(persisted,blocks)
        later=self.now+datetime.timedelta(days=8)
        self.assertEqual(research.filter_participation([fresh],research.current_participation_blocks({"participationBlocks":blocks},later),later),[fresh])


    def test_extract_exact_public_email_participation(self):
        u="https://organizer.example/koro"
        html='<h2>Verlosung</h2><p>Koro verlost eine Geschenkbox. Schreib uns eine E-Mail an <a href="mailto:geniesserinnen@genussmaenner.de">geniesserinnen@genussmaenner.de</a> mit den Betreff “Verlosung Koro Festive-Season-Geschenkbox”. Die Verlosung endet am 10.01.2027.</p>'
        expected=dict(to="geniesserinnen@genussmaenner.de",subject="Verlosung Koro Festive-Season-Geschenkbox",source=u)
        self.assertEqual(research.extract_email_participation(html,u),expected)
        self.assertFalse(research.page_participation(html,u,require_evidence=True))
        self.assertEqual(research.explicit_deadline("Die Verlosung endet am 10.01.2027.",self.now),datetime.date(2027,1,10))

    def test_email_instructions_reject_contact_and_conflicts(self):
        u="https://organizer.example/contest"
        contact='<h1>Gewinnspiel</h1><p>Schreib uns bei Fragen eine E-Mail an kontakt@example.org.</p>'
        self.assertIsNone(research.extract_email_participation(contact,u))
        conflict='<p>Gewinnspiel: Sende eine E-Mail an a@example.org oder b@example.org.</p>'
        self.assertIsNone(research.extract_email_participation(conflict,u))
        mismatch='<p>Gewinnspiel: Sende eine E-Mail an <a href="mailto:a@example.org?subject=Falsch">a@example.org</a> mit Betreff „Richtig“.</p>'
        self.assertIsNone(research.extract_email_participation(mismatch,u))
        self.assertIsNone(research.extract_email_participation(mismatch,"https://organizer.example/teilnahmebedingungen"))
        self.assertIsNone(research.extract_email_participation(mismatch,"https://gewinnspielchecker.de/gewinnspiel/abc-42/"))

    def test_email_subject_from_mailto_or_separate_line(self):
        u="https://organizer.example/contest"
        html='<p>Gewinnspiel: Sende eine E-Mail an <a href="mailto:preis@example.org?subject=Gr%C3%BC%C3%9Fe%20%26%20Gewinn">uns</a>.</p>'
        self.assertEqual(research.extract_email_participation(html,u)["subject"],"Grüße & Gewinn")
        html='<h2>Verlosung</h2><p>Schicke eine E-Mail an preis@example.org.</p><p>Betreff: „Exakter Betreff“</p>'
        self.assertEqual(research.extract_email_participation(html,u)["subject"],"Exakter Betreff")
        html='<p>Gewinnspiel: Schicke eine E-Mail an preis@example.org.</p>'
        self.assertEqual(research.extract_email_participation(html,u)["subject"],"")

if __name__=="__main__":
    unittest.main()
