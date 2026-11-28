import json, re, datetime, urllib.request, urllib.parse, urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo
SOURCE="https://gewinnspielchecker.de/kostenlose-gewinnspiele/"
AGENT="WinRadarResearch/0.1"
class Links(HTMLParser):
 def __init__(self): super().__init__(); self.links=[]; self.href=None; self.parts=[]
 def handle_starttag(self,tag,attrs):
  if tag=="a": self.href=dict(attrs).get("href"); self.parts=[]
 def handle_data(self,data):
  if self.href: self.parts.append(data)
 def handle_endtag(self,tag):
  if tag=="a" and self.href:
   self.links.append((urllib.parse.urljoin(SOURCE,self.href)," ".join(self.parts).strip())); self.href=None
def get(u):
 req=urllib.request.Request(u,headers={"User-Agent":AGENT})
 with urllib.request.urlopen(req,timeout=25) as f: return f.read(3000000).decode("utf-8","replace")
robots=urllib.robotparser.RobotFileParser()
robots.set_url(urllib.parse.urljoin(SOURCE,"/robots.txt"))
robots.parse(get(robots.url).splitlines())
if not robots.can_fetch(AGENT,SOURCE): raise RuntimeError("Source disallows crawling")
p=Links(); p.feed(get(SOURCE))
# Discovery only: no inferred eligibility, dates or social requirements.
links=[{"title":t,"url":u} for u,t in p.links if t and urllib.parse.urlsplit(u).netloc==urllib.parse.urlsplit(SOURCE).netloc and re.search(r"gewinnspiel|verlosung",u,re.I)]
Path("discovery.json").write_text(json.dumps({"updated":datetime.datetime.now(ZoneInfo("Europe/Berlin")).isoformat(),"source":SOURCE,"candidates":list({x["url"]:x for x in links}.values())},ensure_ascii=False,indent=2))
