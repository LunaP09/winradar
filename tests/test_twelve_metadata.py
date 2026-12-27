import datetime
import unittest
from unittest.mock import patch
import research

URL="https://www.12gewinn.de/gewinnspiel/72721-solte-studios-hochzeitslocation"
TARGET="https://soltestudios.de/pages/gewinnspiel"
NOW=datetime.datetime(2026,12,26)

def facts(name,prize,value):
    return f"<dl><div><dt>Veranstalter</dt><dd><a>{name}</a></dd></div><div><dt>Hauptgewinn</dt><dd>{prize}</dd></div><dt>Gewinnwert</dt><dd>{value}</dd><dt>Einsendeschluss</dt><dd><time datetime='2027-01-31'>31.01.2027</time></dd></dl>"
RECOMMENDATION='<article data-contest-id="4" data-contest-card data-contest-recommended="true"><h2><a href="/gewinnspiel/4-krombacher">Krombacher</a></h2>'+facts("Krombacher","Schlitten","7.500 €")+'<a href="https://krombacher.example/contest">Jetzt teilnehmen</a><p>Richtige Antwort: falsch</p></article>'
DETAIL='<article data-contest-id="72721" data-contest-detail><h1>sôltē Studios verlost Hochzeitslocation</h1>'+facts("sôltē Studios","Hochzeitslocation","6.930 €")+f'<a href="{TARGET}">Jetzt kostenlos teilnehmen ↗️</a>'

class MetadataTests(unittest.TestCase):
    def test_exact_article_only_and_nested_recommendations(self):
        html=RECOMMENDATION+DETAIL+RECOMMENDATION+'</article>'+RECOMMENDATION
        body=research.scoped_twelve_detail(html,URL,"72721")
        self.assertNotIn("Krombacher",body)
        self.assertIsNone(research.extract_answer(body))
        p=research.ContestFacts();p.feed(body)
        self.assertEqual(p.metadata(),{"organizer":"sôltē Studios","prize":"Hochzeitslocation","prizeValue":"6.930 €"})
        self.assertEqual(research.participation_links(body,URL,extra=True)[0],TARGET)
        self.assertIsNone(research.scoped_twelve_detail(html,URL,"4"))
        self.assertIsNone(research.scoped_twelve_detail(RECOMMENDATION,URL,"72721"))

    def test_list_cards_are_bound_to_matching_id_and_title(self):
        card='<article data-contest-id="72721" data-contest-card><h2><a href="'+URL+'">sôltē Studios: Hochzeit gewinnen</a></h2>'+facts("sôltē Studios","Hochzeitslocation","6.930 €")+'</article>'
        mismatched=card.replace('data-contest-id="72721"','data-contest-id="123"')
        html='<h2>Alle aktuellen Gewinnspiele</h2>'+RECOMMENDATION+mismatched+card
        result=research.parse_twelve_cards(html,"https://www.12gewinn.de/gewinnspiele",NOW)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["id"],"12g-72721")
        self.assertEqual(result[0]["title"],"sôltē Studios: Hochzeit gewinnen")
        self.assertEqual(result[0]["prize"],"Hochzeitslocation")
        self.assertEqual(result[0]["metadataSchema"],research.TWELVE_METADATA_SCHEMA)

    def test_old_schema_not_reused_even_if_robots_fail(self):
        old={"id":"12g-72721","title":"Gewinnspiel","url":URL,"directUrl":TARGET,"detailSchema":8,"detailChecked":"2026-12-26","prize":"Schlitten","organizer":"Krombacher","prizeValue":"7.500 €","answer":"falsch","answerSource":URL,"conditionsSchema":2}
        x=dict(old)
        with patch.object(research,"get",side_effect=OSError):
            with self.assertRaises(OSError): research.enrich_twelve([x],NOW,[old])
        self.assertEqual(x["directUrl"],TARGET)
        for k in ("prize","organizer","prizeValue","answer","conditionsSchema"): self.assertNotIn(k,x)
        self.assertTrue(x["needsReview"])
        with patch.object(research,"get",side_effect=lambda u: "User-agent: *\nAllow: /" if u.endswith("robots.txt") else RECOMMENDATION+DETAIL+'</article>'+RECOMMENDATION),patch("time.sleep"):
            research.enrich_twelve([x],NOW,[old])
        self.assertEqual(x["detailSchema"],9)
        self.assertEqual(x["prize"],"Hochzeitslocation")
        self.assertEqual(x["directUrl"],TARGET)
        self.assertNotIn("answer",x)

class TwelveLinkTests(unittest.TestCase):
    def test_exact_cta_even_without_article(self):
        html='<main><a data-klick="72721" href="'+TARGET+'">Jetzt kostenlos teilnehmen <span>↗</span></a><a data-klick="4" href="https://other.example/contest">Jetzt teilnehmen</a></main>'
        self.assertEqual(research.twelve_cta(html,URL,"72721"),TARGET)
        self.assertIsNone(research.twelve_cta(html,URL,"4"))
        self.assertIsNone(research.twelve_cta(html.replace('data-klick="72721"','data-klick="3"'),URL,"72721"))
        self.assertIsNone(research.twelve_cta(html+'<a data-klick="72721" href="https://other.example/contest">Zum Gewinnspiel</a>',URL,"72721"))
        x={"id":"12g-72721","title":"Test","url":URL}
        with patch.object(research,"get",side_effect=lambda u: "User-agent: *\nAllow: /" if u.endswith("robots.txt") else html),patch("time.sleep"):
            research.enrich_twelve([x],NOW,[])
        self.assertEqual(x["directUrl"],TARGET)
        self.assertEqual(x["directLinkSchema"],research.LINK_SCHEMA)
        self.assertEqual(x["twelveLinkAttempted"],NOW.isoformat())
    def test_unattempted_missing_links_first(self):
        a={"id":"a","url":URL,"end":"2027-01-01"}
        b={"id":"b","url":URL,"end":"2027-02-01"}
        c={"id":"c","url":URL,"directUrl":TARGET}
        prior={"a":{**a,"twelveLinkAttempted":NOW.isoformat()}}
        self.assertEqual(sorted([c,a,b],key=lambda x:research.twelve_priority(x,prior)),[b,a,c])

if __name__=="__main__": unittest.main()
