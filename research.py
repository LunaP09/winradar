import json, re, datetime, urllib.request, urllib.parse, urllib.robotparser, hashlib
from pathlib import Path
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
SOURCE="https://gewinnspielchecker.de/kostenlose-gewinnspiele/"
AGENT="WinRadarResearch/0.2"
class Page(HTMLParser):
 def __init__(self): super().__init__(); self.cards=[]; self.card=None; self.anchor=None; self.heading=False
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=="h3":
   self.heading=True; self.card={"title":"","text":"","links":[]}; self.cards.append(self.card)
  if tag=="a" and self.card is not None: self.anchor=[a.get("href",""),""]
 def handle_data(self,t):
  if self.card is not None:
   self.card["text"]+=t+" "
   if self.heading: self.card["title"]+=t
   if self.anchor is not None: self.anchor[1]+=t
 def handle_endtag(self,tag):
  if tag=="h3": self.heading=False
  if tag=="a" and self.anchor is not None:
   self.card["links"].append(self.anchor); self.anchor=None
def get(u):
 req=urllib.request.Request(u,headers={"User-Agent":AGENT})
 with urllib.request.urlopen(req,timeout=25) as f: return f.read(4000000).decode("utf-8","replace")
def parse(html,today):
 p=Page(); p.feed(html); out=[]
 for c in p.cards:
  t=c["text"]; title=c["title"].strip()
  if not title or re.search(r"instagram|facebook|tiktok|folgen|teilen|markieren|abo nötig|ampel rot|adresshändler",t,re.I): continue
  m=re.search(r"bis\s*(\d{1,2})\.(\d{1,2})\.(?:\s*(20\d{2}))?",t,re.I)
  if not m: continue
  try:
   year=int(m[3] or today.year); end=datetime.date(year,int(m[2]),int(m[1]))
   if not m[3] and today.month==12 and end.month==1: end=end.replace(year=year+1)
  except ValueError: continue
  if end<today: continue
  links=[urllib.parse.urljoin(SOURCE,h) for h,label in c["links"] if re.search(r"zur teilnahme|zum gewinnspiel|details\s*ansehen",label,re.I) and h]
  links=[u for u in links if urllib.parse.urlsplit(u).scheme=="https"]
  if not links: continue
  detail=next((u for h,label in c["links"] if re.search(r"details\s*ansehen",label,re.I) for u in [urllib.parse.urljoin(SOURCE,h)] if urllib.parse.urlsplit(u).scheme=="https"),None)
  u=detail or links[0]
  if u==SOURCE or urllib.parse.urlsplit(u).path=="/": continue
  uid="gsc-"+hashlib.sha256(u.encode()).hexdigest()[:24]
  out.append(dict(id=uid,title=title,url=u,end=end.isoformat(),daily=bool(re.search(r"heute teilgenommen|täglich",t,re.I)),source=SOURCE,review="Quellenangabe: kostenlos, Deutschland; weitere Bedingungen selbst prüfen"))
 return list({x["id"]:x for x in out}.values())
if __name__=="__main__":
 robots=urllib.robotparser.RobotFileParser(); robots.set_url(urllib.parse.urljoin(SOURCE,"/robots.txt")); robots.parse(get(robots.url).splitlines())
 if not robots.can_fetch(AGENT,SOURCE): raise RuntimeError("Source disallows crawling")
 now=datetime.datetime.now(ZoneInfo("Europe/Berlin")); html=get(SOURCE); items=parse(html,now.date())
 print("Downloaded bytes:",len(html),"Matched contests:",len(items))
 if not items:
  Path("source-debug.html").write_text(html)
  print("Heading count:",len(re.findall(r"<h[1-6]\\b",html,re.I)))
 if not items: raise RuntimeError("No matching cards; keeping existing feed")
 path=Path("giveaways.json"); old=json.loads(path.read_text()); manual=[x for x in old["items"] if not x.get("id","").startswith("gsc-")]
 path.write_text(json.dumps({"updated":now.isoformat(),"items":manual+items},ensure_ascii=False,indent=2))
