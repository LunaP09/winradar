import datetime
import io
import unittest
from unittest.mock import patch, Mock
import urllib.error
import research

SCM_SOURCE="https://www.12gewinn.de/gewinnspiel/70850-scm-verlagsgruppe-bestseller-verlosung-monatlich-ein-buch-gewinnen"
SCM_URL="https://www.scm-shop.de/aktuelles/gewinnspiele/bestseller-verlosung"
GSC_SOURCE="https://gewinnspielchecker.de/gewinnspiel/salomon-skischuh-bootfitting-sport-conrad-7130/"
GATEWAY="https://gewinnspielchecker.de/go/7130/"
HTML='<a href="/go/999/">Zur Teilnahme bei anderer Firma</a><a href="/go/7130/">Zur Teilnahme bei Sport Conrad</a>'

class DirectLinkTests(unittest.TestCase):
    def setUp(self):
        research.FETCH_FINAL_URL.clear()

    def test_scms_public_cta_with_emoji(self):
        x={"id":"12g-70850","url":SCM_SOURCE}
        research.update_participation_link(x,f'<a href="{SCM_URL}">Jetzt kostenlos teilnehmen ↗️</a>',SCM_SOURCE,extra=True)
        self.assertEqual(x["directUrl"],SCM_URL)
        self.assertEqual(x["directLinkSchema"],research.LINK_SCHEMA)

    def test_verified_scm_repair_does_not_override_real_link(self):
        x={"id":"12g-70850","url":SCM_SOURCE}
        research.verified_link_repairs([x])
        self.assertEqual(x["directUrl"],SCM_URL)
        x["directUrl"]="https://example.com/new-contest"
        research.verified_link_repairs([x])
        self.assertEqual(x["directUrl"],"https://example.com/new-contest")

    def test_gateway_must_match_source_and_id(self):
        self.assertEqual(research.gsc_gateway(HTML,GSC_SOURCE,"gsc-7130"),GATEWAY)
        self.assertIsNone(research.gsc_gateway(HTML,GSC_SOURCE,"gsc-12"))
        self.assertIsNone(research.gsc_gateway(HTML,"https://other.example/contest","gsc-7130"))
        self.assertIsNone(research.gsc_gateway('<a href="/go/7130/?next=https://evil.example">Zur Teilnahme bei Sport Conrad</a>',GSC_SOURCE,"gsc-7130"))

    def test_robot_denied_retains_observed_but_unverified_gateway(self):
        x={"id":"gsc-7130","url":GSC_SOURCE}
        robots=Mock();robots.can_fetch.return_value=False
        with patch.object(research,"gateway_target") as resolve:
            research.update_participation_link(x,HTML,GSC_SOURCE,robots=robots)
            resolve.assert_not_called()
        self.assertEqual(x["redirectUrl"],GATEWAY)
        self.assertNotIn("directUrl",x)

    def test_resolved_gateway_and_terms_rejection(self):
        robots=Mock();robots.can_fetch.return_value=True
        for target in ("https://organizer.example/contest","https://organizer.example/teilnahmebedingungen"):
            x={"id":"gsc-7130","url":GSC_SOURCE}
            with patch.object(research,"gateway_target",return_value=target):
                research.update_participation_link(x,HTML,GSC_SOURCE,robots=robots)
            self.assertEqual(x["directUrl"],target)
            self.assertEqual(bool(x.get("participationIssue")),"teilnahmebedingungen" in target)
        x={"id":"gsc-7130","url":GSC_SOURCE}
        research.update_participation_link(x,HTML+'<a href="https://organizer.example/teilnahmebedingungen">Zur Teilnahme</a>',GSC_SOURCE)
        self.assertNotIn("redirectUrl",x)
        self.assertTrue(x.get("participationIssue"))

    def test_only_inspects_gateway_http_location(self):
        err=urllib.error.HTTPError(GATEWAY,302,"Found",{"Location":"https://organizer.example/contest"},io.BytesIO())
        opener=Mock();opener.open.side_effect=err
        with patch("urllib.request.build_opener",return_value=opener):
            self.assertEqual(research.gateway_target(GATEWAY),"https://organizer.example/contest")
        self.assertEqual(opener.open.call_count,1)

    def test_missing_direct_links_first(self):
        a={"id":"a","url":"https://example.com/a"}
        b={"id":"b","url":"https://example.com/b"}
        prior={"a":{**a,"directUrl":"https://official.example/contest"},"b":b}
        self.assertEqual(sorted([a,b],key=lambda x:research.link_priority(x,prior,"detailChecked")),[b,a])

class EmbeddedFormTests(unittest.TestCase):
    def test_burda_form_is_participation_evidence(self):
        article="https://www.freundin.de/lifestyle/gewinnspiele/test"
        form="https://cdn.leadgen.burda.com/campaign/5628/5628_plain.html"
        html=f'<iframe id="hbmlg-campaign-iframe-5628" src="{form}"></iframe>'
        self.assertEqual(research.embedded_form(html,article),{"source":article,"url":form})
        self.assertEqual(research.page_participation(html,article,True),"")
        row={"url":article}
        research.update_embedded_form(row,html,article)
        self.assertEqual(row["url"],article)
        self.assertEqual(row["embeddedForm"]["url"],form)
        self.assertIsNone(research.embedded_form(html.replace("cdn.leadgen.burda.com","cdn.leadgen.burda.com.evil.example"),article))
        self.assertIsNone(research.embedded_form(html.replace("5628_plain","123_plain"),article))
        self.assertIsNone(research.embedded_form(html.replace("hbmlg-campaign-iframe-5628","ads"),article))
        self.assertIsNone(research.embedded_form(html+html.replace("5628_plain","123_plain").replace("campaign/5628","campaign/123"),article))
        fresh={"url":article}
        research.carry_embedded_form(fresh,row)
        self.assertEqual(fresh["embeddedForm"],row["embeddedForm"])
        different={"url":"https://example.org/other"}
        research.carry_embedded_form(different,row)
        self.assertNotIn("embeddedForm",different)

if __name__=="__main__":
    unittest.main()
