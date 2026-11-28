import json, re, datetime, urllib.request, urllib.parse, urllib.robotparser
from pathlib import Path
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
SOURCE="https://gewinnspielchecker.de/kostenlose-gewinnspiele/"
AGENT="WinRadarResearch/0.3"
class Cards(HTMLParser):
 def __init__(self): super().__init__(); self.cards=[]; self.card=None; self.heading=False
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=="article" and "karte" in a.get("class","").split():
   self.card={"attrs":a,"title":"","href":"","text":""}
  if self.card is None: return
  if tag=="h3" and "titel" in a.get("class","").split(): self.heading=True
  if tag=="a" and self.heading:
   self.card["href"]=a.get("href",""); self.card["title"]=a.get("title","")
  if "data-frist" in a: self.card["deadline"]=a["data-frist"]
 def handle_data(self,t):
  if self.card is not None: self.card["text"]+=t+" "
 def handle_endtag(self,tag):
  if tag=="h3": self.heading=False
  if tag=="article" and self.card is not None: self.cards.append(self.card); self.card=None
def parse(html,now):
 p=Cards(); p.feed(html); out=[]
 for c in p.cards:
  a=c["attrs"]; title=c["title"]; ident=a.get("data-id","")
  if not ident.isdigit() or not title or a.get("data-kauf")!="nein" or "de" not in re.split(r"[,;\s]+",a.get("data-laender","")): continue
  if a.get("data-ampel")!="g": continue
  if re.search(r"instagram|facebook|tiktok|werbeeinwilligung|adresshändler|freunde markieren|story teilen|account folgen",a.get("data-suche","")+" "+c["text"],re.I): continue
  try: end=datetime.datetime.fromisoformat(c["deadline"].replace("Z","+00:00")).astimezone(ZoneInfo("Europe/Berlin"))
  except (KeyError,ValueError,OverflowError): continue
  if end<now: continue
  u=urllib.parse.urljoin(SOURCE,c["href"])
  if urllib.parse.urlsplit(u).netloc!="gewinnspielchecker.de" or not urllib.parse.urlsplit(u).path.startswith("/gewinnspiel/"): continue
  out.append(dict(id="gsc-"+ident,title=title,url=u,end=end.date().isoformat(),daily=a.get("data-taeglich")=="ja",source=SOURCE,review="Laut Quelle kostenlos und für Deutschland; Veranstalterbedingungen prüfen"))
 print("Cards:",len(p.cards),"Accepted:",len(out))
 return list({x["id"]:x for x in out}.values())
def get(u):
 req=urllib.request.Request(u,headers={"User-Agent":AGENT})
 with urllib.request.urlopen(req,timeout=25) as f: return f.read(4000000).decode("utf-8","replace")
if __name__=="__main__":
 robots=urllib.robotparser.RobotFileParser(); robots.set_url(urllib.parse.urljoin(SOURCE,"/robots.txt")); robots.parse(get(robots.url).splitlines())
 if not robots.can_fetch(AGENT,SOURCE): raise RuntimeError("Source disallows crawling")
 now=datetime.datetime.now(ZoneInfo("Europe/Berlin")); items=parse(get(SOURCE),now)
 if not items: raise RuntimeError("No matching cards; keeping existing feed")
 path=Path("giveaways.json"); old=json.loads(path.read_text()); manual=[x for x in old["items"] if not x.get("id","").startswith("gsc-")]
 path.write_text(json.dumps({"updated":now.isoformat(),"items":manual+items},ensure_ascii=False,indent=2))
