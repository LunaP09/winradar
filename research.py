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
  if not ident.isdigit() or not title or a.get("data-kauf","").lower() in ("ja","yes","1") or "de" not in re.split(r"[,;\s]+",a.get("data-laender","")): continue
  instagram=bool(re.search(r"instagram",title+" "+a.get("data-suche","")+" "+c["text"],re.I))
  if a.get("data-ampel") in ("r","rot","red"): continue
  review=a.get("data-ampel")!="g" or a.get("data-kauf")!="nein"
  if re.search(r"abo nötig|kaufbeleg|sammelpostkarten|kaufaktion",c["text"],re.I): continue
  if re.search(r"werbeeinwilligung|adresshändler",a.get("data-suche","")+" "+c["text"],re.I): continue
  if not instagram and re.search(r"freunde markieren|story teilen|account folgen",a.get("data-suche","")+" "+c["text"],re.I): continue
  if re.search(r"instagram|facebook|tiktok",a.get("data-suche","")+" "+c["text"],re.I): review=True
  try: end=datetime.datetime.fromisoformat(c["deadline"].replace("Z","+00:00")).astimezone(ZoneInfo("Europe/Berlin"))
  except (KeyError,ValueError,OverflowError):
   if not re.search(r"frist:\s*laufend",c["text"],re.I): continue
   end=None; review=True
  if end is not None and end<now: continue
  u=urllib.parse.urljoin(SOURCE,c["href"])
  if urllib.parse.urlsplit(u).netloc!="gewinnspielchecker.de" or not urllib.parse.urlsplit(u).path.startswith("/gewinnspiel/"): continue
  out.append(dict(id="gsc-"+ident,title=title,url=u,end=end.date().isoformat() if end else "",daily=a.get("data-taeglich")=="ja",source=SOURCE,instagram=instagram,needsReview=review or instagram,review="Kaufpflicht oder weitere Bedingungen noch prüfen" if review else "Laut Quelle kostenlos und für Deutschland; Veranstalterbedingungen prüfen"))
 print("Cards:",len(p.cards),"Accepted:",len(out))
 return list({x["id"]:x for x in out}.values())
class AnswerPage(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]; self.skip=0; self.links=[]; self.link=None
 def handle_starttag(self,tag,attrs):
  if tag=="a": self.link=[dict(attrs).get("href",""),""]
  if tag in ("script","style"): self.skip+=1
  if tag in ("p","div","li","dt","dd","br","h2","h3","section","strong"): self.parts.append("\n")
 def handle_endtag(self,tag):
  if tag=="a" and self.link is not None: self.links.append(self.link); self.link=None
  if tag in ("script","style"): self.skip=max(0,self.skip-1)
  if tag in ("p","div","li","dt","dd","h2","h3","section"): self.parts.append("\n")
 def handle_data(self,t):
  if not self.skip:
   self.parts.append(t)
   if self.link is not None: self.link[1]+=t
def usable_answer(a):
 return bool(a and len(a)<=250 and not re.search(r"eintragen|abstimmen|mitmachen|teilnehmen|kommentieren|newsletter|motiv zusammensetzen|aufdeckspiel|online.?spiel|pers\.?\s*antwort|lösungen verlinkt|unbekannt|nicht bekannt|selbst lösen|folgt|gesucht|\?",a,re.I))
def extract_answer(html):
 p=AnswerPage(); p.feed(html)
 lines=[" ".join(x.split()) for x in "".join(p.parts).splitlines() if x.strip()]
 for i,line in enumerate(lines):
  m=re.fullmatch(r"(?:richtige antwort|gewinnspiellösung|lösungswort|lösung des gewinnspiels)\s*:\s*(.{1,120})",line,re.I)
  if m:
   answer=m[1].strip()
   if usable_answer(answer): return answer
  elif re.fullmatch(r"(?:richtige antwort|gewinnspiellösung|lösungswort|lösung des gewinnspiels)\s*:?",line,re.I) and i+1<len(lines) and usable_answer(lines[i+1]) and len(lines[i+1])<=120:
   return lines[i+1]
 return None
def warning_title(title):
 return bool(re.search(r"fake[\s-]*gewinnspiel|gewinnspiel[\s-]*(?:betrug|masche)|(?:warnung|warnung vor|vorsicht|betrug|faktencheck|abzocke).{0,80}(?:gewinnspiel|verlosung)|(?:gewinnspiel|verlosung).{0,80}(?:gefälscht|betrügerisch|fake|abzocke)|gewinnspiele im (?:januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)|gewinnspielübersicht",title or "",re.I))
def terms_link(u):
 return bool(re.search(r"teilnahme[-_ ]?bedingungen|gewinnspiel[-_ ]?bedingungen|terms[-_/]?and[-_/]?conditions|terms[-_/]of[-_/]entry|conditions[-_/]of[-_/]participation|(?:^|[/#?&=_-])(?:agb|impressum|datenschutz)(?:$|[/#?&=_.-])",urllib.parse.unquote(u or ""),re.I))
def seasonal(x):
 return bool(re.search(r"adventskalender|adventsgewinnspiel|weihnachtskalender|mathe im advent|physik im advent|advent\s*[-–·]",x.get("title",""),re.I) or "gute-adventskalender.de" in x.get("source",""))
def advent_active(now):
 return (11,15)<= (now.month,now.day) <= (12,24)
PORTAL_HOSTS=("gewinnspielchecker.de","12gewinn.de","gewinnspielverzeichnis.de","gute-adventskalender.de","gewinnhai.de","gewinnguide.de","gewinnspiele-markt.de")
CTA=re.compile(r"(?:jetzt\s+)?(?:kostenlos\s+)?(?:teilnehmen|mitmachen|zum gewinnspiel|zur teilnahme|zum veranstalter|direkt zum gewinnspiel|direkt zum veranstalter|zum teilnahmeformular|gewinnspiel öffnen)(?:\s*[→»↗])?",re.I)
LINK_SCHEMA=2
def cta_label(label):
 return " ".join(label.replace("\ufe0f","").replace("\ufe0e","").replace("↗"," ↗").split())
def is_participation_cta(label,base,extra=False):
 label=cta_label(label)
 return bool(CTA.fullmatch(label) or (extra and re.fullmatch(r"(?:jetzt kostenlos teilnehmen|direkt zum veranstalter|direkt zum gewinnspiel)(?:\s*[→»↗])?",label,re.I)) or (urllib.parse.urlsplit(base).hostname=="gewinnspielchecker.de" and re.fullmatch(r"zur teilnahme bei .{2,180}",label,re.I)))

def gsc_gateway(html,base,ident):
 # Only copy an actual participation anchor belonging to this exact listing.
 if not re.fullmatch(r"gsc-\d+",ident or "") or urllib.parse.urlsplit(base).hostname!="gewinnspielchecker.de": return None
 p=AnswerPage(); p.feed(html)
 for href,label in p.links:
  if not is_participation_cta(label,base): continue
  try:
   u=urllib.parse.urljoin(base,href); q=urllib.parse.urlsplit(u)
   if q.scheme=="https" and q.netloc=="gewinnspielchecker.de" and q.path=="/go/"+ident[4:]+"/" and not q.query and not q.fragment: return u
  except ValueError: continue
 return None

class NoFollow(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl): return None

def gateway_target(u):
 # Inspect the public redirect without loading or submitting the destination.
 try:
  request=urllib.request.Request(u,headers={"User-Agent":AGENT})
  with urllib.request.build_opener(NoFollow()).open(request,timeout=15): return None
 except urllib.error.HTTPError as e:
  if e.code not in (301,302,303,307,308): return None
  location=e.headers.get("Location")
  if not location: return None
  try:
   target=urllib.parse.urljoin(u,location); q=urllib.parse.urlsplit(target)
   if q.scheme in ("https","http") and q.hostname and not q.username and not q.password and not portal_url(target): return target
  except ValueError: pass
 except (OSError,ValueError): pass
 return None

def portal_url(u):
 try:
  h=urllib.parse.urlsplit(u or "").hostname or ""
  return any(h==b or h.endswith("."+b) for b in PORTAL_HOSTS)
 except ValueError: return False

def known_participation_issue(x):
 # Reported 2026 campaign: a physical scratch card is required. Do not ban the organizer.
 if x.get("id")=="12g-68832" or (str(x.get("end") or "2026").startswith("2026") and re.search(r"lingener[\s_-]+sterntaler"," ".join(str(x.get(k,"")) for k in ("title","url","directUrl")),re.I)):
  return "Lingener Sterntaler 2026: Glückscode vom Rubbellos erforderlich"
 if any(terms_link(x.get(k)) for k in ("url","directUrl")):
  return "Teilnahmelink führt zu Teilnahmebedingungen oder Rechtstext"
 return ""

def participation_links(html,base,extra=False):
 p=AnswerPage(); p.feed(html)
 invalid=None
 for href,label in p.links:
  if not is_participation_cta(label,base,extra): continue
  try:
   u=urllib.parse.urljoin(base,href); q=urllib.parse.urlsplit(u); h=q.hostname or ""
  except ValueError: continue
  if q.scheme!="https" or not h or q.username or q.password: continue
  if terms_link(u):
   invalid=u; continue
  if portal_url(u) or any(h==b or h.endswith("."+b) for b in ("google.com","doubleclick.net")) or h==urllib.parse.urlsplit(base).hostname: continue
  return u,None
 return None,invalid

def direct_link(html,base):
 return participation_links(html,base)[0]

def update_participation_link(x,html,base,extra=False,robots=None):
 if terms_link(FETCH_FINAL_URL.get(base,base)):
  x["participationIssue"]="Quellseite leitet zu Teilnahmebedingungen weiter"
  return
 direct,invalid=participation_links(html,base,extra)
 gateway=gsc_gateway(html,base,x.get("id",""))
 if direct:
  x["directUrl"]=direct
  x.pop("redirectUrl",None)
 elif gateway and not invalid:
  x["redirectUrl"]=gateway
  if robots is not None and robots.can_fetch(AGENT,gateway):
   target=gateway_target(gateway)
   if target:
    x["directUrl"]=target
    if terms_link(target): x["participationIssue"]="Weiterleitung führt zu Teilnahmebedingungen"
    else: x.pop("redirectUrl",None)
 elif invalid:
  # Do not silently fall back to the directory that led to the terms.
  x["participationIssue"]="Teilnahme-Schaltfläche führt nur zu Rechtstext"
  x["directUrl"]=invalid
  x.pop("redirectUrl",None)
 if x.get("directUrl") and not terms_link(x["directUrl"]):
  x["directLinkSchema"]=LINK_SCHEMA
 x["linkExtractionSchema"]=LINK_SCHEMA


# Campaign iframe links are kept separate from the article / canonical contest URL.
# Only a known public form host and its exact campaign-specific path are accepted.
class EmbeddedFormPage(HTMLParser):
 def __init__(self):
  super().__init__(); self.forms=[]
 def handle_starttag(self,tag,attrs):
  if tag!="iframe": return
  a=dict(attrs)
  if not re.fullmatch(r"hbmlg-campaign-iframe-\d+",a.get("id") or "") and "hbmlg-campaign-iframe" not in (a.get("class") or "").split(): return
  self.forms.extend(a.get(k) for k in ("src","data-src","data-lazy-src") if a.get(k))
def embedded_form(html,source):
 if not source or portal_url(source) or terms_link(source): return None
 p=EmbeddedFormPage(); p.feed(html)
 found=set()
 for raw in p.forms:
  try:
   u=urllib.parse.urljoin(source,raw); q=urllib.parse.urlsplit(u)
   if q.scheme=="https" and q.netloc=="cdn.leadgen.burda.com" and not q.query and not q.fragment and re.fullmatch(r"/campaign/(\d+)/\1_plain\.html",q.path): found.add(u)
  except ValueError: continue
 if len(found)==1: return {"source":source,"url":found.pop()}
 return None
def update_embedded_form(x,html,source):
 info=embedded_form(html,source)
 if info: x["embeddedForm"]=info
 elif x.get("embeddedForm",{}).get("source")==source: x.pop("embeddedForm",None)
def carry_embedded_form(x,prev):
 source=x.get("directUrl") or x.get("url")
 info=prev.get("embeddedForm")
 if isinstance(info,dict) and info.get("source")==source and "embeddedForm" not in x: x["embeddedForm"]=info

class ParticipationPage(HTMLParser):
 def __init__(self):
  super().__init__(); self.headings=[]; self.heading=None; self.form=None; self.forms=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag in ("title","h1"): self.heading=""
  if tag=="form": self.form=[str(a.get("id") or ""),str(a.get("class") or ""),str(a.get("action") or "")]; self.fields=0
  if self.form is not None and tag in ("input","textarea","select") and a.get("type","").lower() not in ("hidden","submit","button","reset","search"):
   self.fields+=1
   self.form.extend(str(a.get(k) or "") for k in ("type","name","id","placeholder","aria-label","autocomplete"))
 def handle_data(self,t):
  if self.heading is not None: self.heading+=t
  if self.form is not None: self.form.append(t)
 def handle_endtag(self,tag):
  if tag in ("title","h1") and self.heading is not None:
   self.headings.append(" ".join(self.heading.split())); self.heading=None
  if tag=="form" and self.form is not None:
   if self.fields: self.forms.append(" ".join(self.form))
   self.form=None

def participation_form(page):
 return any(re.search(r"gewinnspiel|verlosung|teilnahme|contest|sweepstake|lösungswort|quiz|vorname|nachname|first.?name|last.?name|geburtsdatum",f,re.I) and not re.search(r"suchformular|searchform|cookie|login",f,re.I) and (not re.search(r"newsletter",f,re.I) or re.search(r"gewinnspiel|verlosung|contest|sweepstake|lösungswort|quiz",f,re.I)) for f in page.forms)


# E-mail participation is extracted only from a contest-specific instruction.
# Do not mistake an imprint, newsletter address or generic contact mail for an entry.
EMAIL_ADDRESS=re.compile(r"(?<![\w.+-])[A-Za-z0-9.!#$%&'*+/=?^_~-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}\b")
EMAIL_INTENT=re.compile(r"(?:schreib\w*|schick\w*|send\w*|mail\w*|sende\w*).{0,110}(?:e[-‑– ]?mail|nachricht|antwort|lösungswort)|(?:teilnahm\w*|einsend\w*|mitmach\w*|antwort|lösungswort).{0,120}(?:per e[-‑– ]?mail|via e[-‑– ]?mail|an\s+\S+@)|(?:per|via)\s+e[-‑– ]?mail.{0,50}(?:teilnehmen|mitmachen|einsenden)",re.I)
EMAIL_CONTEST=re.compile(r"gewinnspiel|verlos\w*|teilnahm\w*|einsend\w*|lösungswort|gewinnspielfrage|preisfrage|zu gewinnen",re.I)
def email_clean(s):
 return " ".join(str(s or "").replace("\u00ad","").replace("\u200b","").split())
def valid_email(s):
 return bool(isinstance(s,str) and len(s)<=254 and EMAIL_ADDRESS.fullmatch(s) and not re.search(r"[\r\n,;]",s))
def valid_subject(s):
 return isinstance(s,str) and len(s)<=180 and not re.search(r"[\x00-\x1f\x7f]",s)
class EmailInstructionBlocks(HTMLParser):
 BLOCKS={"p","div","li","section","article","header","footer","h1","h2","h3","h4","td","br"}
 def __init__(self):
  super().__init__(); self.blocks=[]; self.text=[]; self.mail=[]; self.skip=0
 def flush(self):
  t=email_clean("".join(self.text))
  if t or self.mail: self.blocks.append((t,self.mail))
  self.text=[]; self.mail=[]
 def handle_starttag(self,tag,attrs):
  if tag in ("script","style","noscript"): self.skip+=1
  if self.skip:return
  if tag in self.BLOCKS:self.flush()
  if tag=="a":
   href=dict(attrs).get("href","") or ""
   if href.lower().startswith("mailto:"):
    try:
     u=urllib.parse.urlsplit(href)
     address=urllib.parse.unquote(u.path)
     subjects=urllib.parse.parse_qs(u.query,keep_blank_values=True).get("subject",[])
     if valid_email(address) and len(subjects)<=1 and (not subjects or valid_subject(subjects[0])):
      self.mail.append((address,email_clean(subjects[0]) if subjects else ""))
    except ValueError:pass
 def handle_endtag(self,tag):
  if tag in ("script","style","noscript"):self.skip=max(0,self.skip-1)
  if not self.skip and tag in self.BLOCKS:self.flush()
 def handle_data(self,t):
  if not self.skip:self.text.append(t)
def quoted_mail_subject(text):
 # A quoted subject is literal; do not generate one from a prize/title.
 for m in re.finditer(r"\b(?:betreff(?:zeile)?|stichwort)\s*(?:lautet|ist|[:=])?\s*[„“\"»«‚']([^„“”\"»«‘’'\r\n]{1,180})[“”\"»«‘’']",text,re.I):
  value=email_clean(m[1])
  if value and valid_subject(value):return value
 m=re.fullmatch(r"(?:betreff(?:zeile)?|stichwort)\s*:\s*(.{1,180})",text,re.I)
 if m:
  value=email_clean(m[1]).strip("„“”\"»«")
  if value and valid_subject(value):return value
 return ""
def extract_email_participation(html,source):
 if not source or portal_url(source) or terms_link(source):return None
 p=EmailInstructionBlocks();p.feed(html);p.flush()
 candidates=[]
 for i,(text,links) in enumerate(p.blocks):
  if not EMAIL_INTENT.search(text):continue
  # The nearest short heading can establish that this is the contest section.
  prev=p.blocks[i-1][0] if i else ""
  if not (EMAIL_CONTEST.search(text) or len(prev)<=100 and EMAIL_CONTEST.search(prev)):continue
  if re.search(r"(?:bei|für|mit) fragen|datenschutzanfragen|widerruf|newsletter (?:abmelden|bestellen)",text,re.I) and not re.search(r"teilnehmen|mitmachen|einsenden|betreff|stichwort|verlos",text,re.I):continue
  addresses={a.lower():a for a in EMAIL_ADDRESS.findall(text) if valid_email(a)}
  for address,_ in links:addresses[address.lower()]=address
  if len(addresses)!=1:continue
  to=next(iter(addresses.values()))
  subject=quoted_mail_subject(text)
  if not subject and i+1<len(p.blocks) and re.match(r"^(?:betreff(?:zeile)?|stichwort)\s*:",p.blocks[i+1][0],re.I):
   subject=quoted_mail_subject(p.blocks[i+1][0])
  link_subjects={s for a,s in links if a.lower()==to.lower() and s}
  if len(link_subjects)>1 or subject and link_subjects and subject not in link_subjects:continue
  if not subject and link_subjects:subject=next(iter(link_subjects))
  candidates.append({"to":to,"subject":subject,"source":source})
 unique={(x["to"].lower(),x["subject"]):x for x in candidates}
 return next(iter(unique.values())) if len(unique)==1 else None
def update_email_participation(x,html,source):
 x.pop("emailParticipation",None)
 x["emailSchema"]=1
 info=extract_email_participation(html,source)
 if info:x["emailParticipation"]=info

def page_participation(html,u,require_evidence=False):
 final=FETCH_FINAL_URL.get(u,u)
 if terms_link(final) or terms_link(u): return "Originalseite führt zu Teilnahmebedingungen oder Rechtstext"
 page=ParticipationPage(); page.feed(html)
 p=AnswerPage(); p.feed(html); body=" ".join(" ".join(p.parts).split())
 form=participation_form(page) or bool(embedded_form(html,u))
 heading_terms=any(re.match(r"^(?:(?:allgemeine|offizielle|besondere)\s+)?(?:teilnahmebedingungen|gewinnspielbedingungen|terms\s+(?:and|&)\s+conditions|datenschutz(?:erklärung)?|impressum|agb)\b",h,re.I) for h in page.headings)
 # A normal participation page may contain a separate terms section or a legal footer.
 if heading_terms and not form: return "Originalseite enthält nur Teilnahmebedingungen oder Rechtstext"
 # Require explicit evidence of a mandatory offline/product proof, not a mere mention.
 code=r"(?:glückscode|gewinncode|aktionscode|produktcode|teilnahmecode|kaufbeleg|kassenbon|rubbellos|losnummer)"
 required=bool(re.search(r"(?:"+code+r").{0,55}(?:erforderlich|notwendig|eingeben|hochladen|benötigt|vorweisen)|(?:benötig(?:st|t|en)|brauch(?:st|t|en)|erforderlich|nur mit|unter angabe|durch eingabe|mit einem gültigen).{0,55}"+code,body,re.I))
 alternative=bool(re.search(r"(?:ohne|kein(?:e|en)?)\s+(?:einen?\s+)?"+code+r"|"+code+r"\s+(?:ist\s+)?(?:optional|nicht erforderlich|nicht notwendig)|(?:alternativ|wahlweise).{0,80}(?:kostenlos|ohne kauf|per e-mail|onlineformular)",body,re.I))
 offline=bool(re.search(r"kaufbeleg|kassenbon|rubbellos|losnummer|produktcode|auf (?:der|dem) (?:verpackung|produkt)|(?:beim|nach dem) kauf|im (?:geschäft|markt|laden)|(?:teilnehmenden|beteiligten) (?:geschäften|händlern|stellen)",body,re.I))
 # A code freely supplied on a website is not itself an offline barrier.
 if required and offline and not alternative: return "Teilnahme nur mit Code, Los oder Kaufbeleg"
 cta=False; legal_cta=False
 for href,label in p.links:
  if not href or not CTA.fullmatch(" ".join(label.split())): continue
  try:
   target=urllib.parse.urljoin(final,href)
   if terms_link(target): legal_cta=True; continue
   if href!="#" and target!=final and urllib.parse.urlsplit(target).scheme in ("https","http"): cta=True
  except ValueError: continue
 email=bool(extract_email_participation(html,final) or re.search(r"(?:einsend|teilnahm|mitmach|antwort|lösungswort).{0,130}(?:per e-mail|an [\w.+-]+@[\w.-]+\.[a-z]{2,})",body,re.I))
 if legal_cta and not (form or cta or email): return "Teilnahme-Schaltfläche führt nur zu Rechtstext"
 # Do not keep demonstrably closed contest pages merely because a portal
 # has a later date. A heading is stronger evidence than a generic footer.
 closed_heading=any(re.match(r"^(?:(?:dieses|das)\s+)?(?:gewinnspiel|verlosung)\s+(?:(?:ist|wurde)\s+)?(?:bereits\s+)?(?:beendet|abgelaufen|geschlossen)\b|^teilnahme (?:ist )?nicht mehr möglich\b",h,re.I) for h in page.headings)
 closed_text=bool(re.search(r"(?:^|[.!?]\s+)(?:dieses|das) (?:gewinnspiel|verlosung) (?:ist|wurde) (?:bereits )?(?:beendet|abgelaufen|geschlossen)[.!?]",body,re.I))
 if closed_heading or closed_text and not (form or cta or email): return "Originalseite: Gewinnspiel ausdrücklich beendet"
 if require_evidence and not (form or cta or email): return "Keine konkrete Online-Teilnahme erkennbar"
 return ""

def block_key(x):
 return x.get("url") or x.get("id") or ""

def current_participation_blocks(old,now):
 # Keep a time-bounded record so rediscovery cannot resurrect a confirmed bad link.
 result={}
 for key,record in (old.get("participationBlocks") or {}).items():
  try:
   if datetime.date.fromisoformat(record["until"])>=now.date(): result[key]=record
  except (TypeError,KeyError,ValueError): pass
 return result

def filter_participation(items,blocks,now):
 kept=[]
 for x in items:
  key=block_key(x)
  issue=known_participation_issue(x) or x.get("participationIssue")
  if issue:
   # Fresh evidence extends the block; a cached block by itself never does.
   blocks[key]={"reason":issue,"until":(now.date()+datetime.timedelta(days=7)).isoformat()}
  if issue or key in blocks: continue
  kept.append(x)
 return kept

def assess_conditions(html,x):
 p=AnswerPage(); p.feed(html)
 body=" ".join(" ".join(p.parts).split())
 # Require affirmative evidence; absence of a restriction is not proof.
 free=bool(re.search(r"teilnahme (?:ist )?kostenlos|ohne kauf(?:pflicht)?|kein kauf erforderlich",body,re.I))
 de=bool(re.search(r"wohnsitz (?:in|innerhalb) (?:der bundesrepublik )?deutschland|teilnahmeberechtigt.{0,100}wohnsitz.{0,30}deutschland",body,re.I))
 no_news=bool(re.search(r"ohne newsletter(?:-abo)?|kein newsletter erforderlich|newsletter.{0,25}freiwillig",body,re.I))
 social=bool(re.search(r"instagram|facebook|tiktok",x.get("title",""),re.I))
 risk=bool(re.search(r"(?<!kein )kauf erforderlich|kaufbeleg hochladen|freunde markieren|beitrag teilen|(?:uns|unserem account) folgen|nur für (?:österreich|die schweiz)",body,re.I))
 if free and de and not social and not risk:
  x.update(needsReview=False,review="Quelle bestätigt kostenlose Teilnahme, Wohnsitz Deutschland",conditionsSchema=2)
 else:
  x.update(needsReview=True,review="Teilnahmebedingungen nicht vollständig bestätigt",conditionsSchema=2)
  if risk: x["review"]="Mögliche Teilnahmebeschränkung gefunden; Bedingungen prüfen"
TWELVE_VERIFIED_LINKS={
 "12g-72917": [
  "https://www.12gewinn.de/gewinnspiel/72917-wetteronline-wintergewinnspiel-reise-im-wert-von-5-000-euro-gewinnen",
  "2027-02-28",
  "https://www.wetteronline.de/wetterticker/filmreife-momente-gesucht-mach-mit-beim-wintergewinnspiel--6c64021b-b8d9-4c45-9eb8-44676bd46621"
 ],
 "12g-72730": [
  "https://www.12gewinn.de/gewinnspiel/72730-eatsmarter-gewinnspiel-mutti-tellerset-im-wert-von-310-euro-gewinnen",
  "2027-02-28",
  "https://eatsmarter.de/gewinnspiele/tomate-ist-nicht-gleich-tomate-der-produkt-check"
 ],
 "12g-67682": [
  "https://www.12gewinn.de/gewinnspiel/67682-promodirekt-gewinnspiel-ipad-und-kopfhorer-gewinnen",
  "2027-02-28",
  "https://www.promodirekt.at/gewinnspiel2026/"
 ],
 "12g-64908": [
  "https://www.12gewinn.de/gewinnspiel/64908-connect-professional-gewinnspiel-acer-notebook-travelmate-p6-gewinnen",
  "2027-02-28",
  "https://www.connect-professional.de/markt/leserumfrage-connect-professional-405682.html"
 ],
 "12g-72275": [
  "https://www.12gewinn.de/gewinnspiel/72275-ostsee-holstein-tourismus-verlost-reisegutschein-fur-eine-winterauszeit-an-der-ostsee",
  "2027-02-28",
  "https://wintermagazin.ostsee-sh.de/de/2026-2027/gewinnspiel"
 ]
}

def verified_link_repairs(items):
 for x in items:
  known=TWELVE_VERIFIED_LINKS.get(x.get('id'))
  if known and x.get('url')==known[0] and x.get('end')==known[1] and not x.get('directUrl') and not x.get('participationIssue'):
   x['directUrl']=known[2]
   x['directLinkSchema']=LINK_SCHEMA
  # User confirmed autofill works when this exact published iframe is opened directly.
  article="https://www.freundin.de/lifestyle/gewinnspiele/perwoll-renew-7-mydays-gutschein-gewinnen"
  if x.get("id")=="12g-71376" and x.get("url")=="https://www.12gewinn.de/gewinnspiel/71376-freundin-gewinnspiel-perwoll-renew-7-und-mydays-gutschein-uber-300-euro-gewinnen" and x.get("end")=="2027-01-07" and not x.get("directUrl") and not x.get("participationIssue"):
   x["directUrl"]=article
   x["directLinkSchema"]=LINK_SCHEMA
  if (x.get("directUrl") or x.get("url"))==article and not x.get("participationIssue") and "embeddedForm" not in x:
   x["embeddedForm"]={"source":article,"url":"https://cdn.leadgen.burda.com/campaign/5628/5628_plain.html"}
  if x.get("id")=="12g-70850" and x.get("url")=="https://www.12gewinn.de/gewinnspiel/70850-scm-verlagsgruppe-bestseller-verlosung-monatlich-ein-buch-gewinnen" and not x.get("directUrl") and not x.get("participationIssue"):
   # Source anchor publicly verified on 2026-12-26; never overwrite a later extracted target.
   x["directUrl"]="https://www.scm-shop.de/aktuelles/gewinnspiele/bestseller-verlosung"
   x["directLinkSchema"]=LINK_SCHEMA

  if x.get("id")=="gsc-6413" and x.get("url")=="https://gewinnspielchecker.de/gewinnspiel/koro-festive-season-box-6413/" and x.get("end")=="2027-01-10" and not x.get("participationIssue") and not x.get("directUrl"):
   # Explicit participation instructions verified on the original page and user screenshot.
   x["directUrl"]="https://www.geniesserinnen.de/winterueberraschung-von-koro/"
   x["directLinkSchema"]=LINK_SCHEMA
   x["emailParticipation"]={"to":"geniesserinnen@genussmaenner.de","subject":"Verlosung Koro Festive-Season-Geschenkbox","source":x["directUrl"]}
def link_priority(x,prior,checked_field):
 prev=prior.get(x.get("id"),{})
 if prev.get("url")!=x.get("url"): prev={}
 return (bool(prev.get("directUrl") or prev.get("redirectUrl")),prev.get("linkExtractionSchema")==LINK_SCHEMA,prev.get(checked_field,""),x.get("end") or "9999")
def enrich(items,robots,now):
 import time
 old=json.loads(Path("giveaways.json").read_text())
 prior={x.get("id"):x for x in old.get("items",[]) if x.get("id")}
 checked=0
 for x in sorted(items,key=lambda x: link_priority(x,prior,"linkChecked")):
  prev=prior.get(x["id"],{})
  if prev.get("url")!=x.get("url"): prev={}
  for k in ("directUrl","redirectUrl","directLinkSchema","linkExtractionSchema","answer","answerSource","answerChecked","linkChecked"):
   if prev.get(k): x[k]=prev[k]
  if prev.get("linkChecked")==now.date().isoformat() and prev.get("conditionsSchema")==2 and prev.get("linkExtractionSchema")==LINK_SCHEMA:
   for k in ("needsReview","review","conditionsSchema"):
    if k in prev: x[k]=prev[k]
   for k in ("answer","answerSource","answerChecked"):
    if k in prev: x[k]=prev[k]
   continue
  if checked>=72 or not robots.can_fetch(AGENT,x["url"]): continue
  try:
   checked+=1
   html=get(x["url"]); answer=extract_answer(html)
   assess_conditions(html,x)
   update_participation_link(x,html,x["url"],robots=robots)
   x["linkChecked"]=now.date().isoformat()
   x["answerChecked"]=now.date().isoformat()
   if answer: x.update(answer=answer,answerSource=x["url"],answerKind="published")
  except Exception as e: print("Answer lookup failed:",x["id"],type(e).__name__)
  time.sleep(1)
def quiz_details(html,x):
 if is_calendar(x): return
 p=AnswerPage(); p.feed(html)
 lines=[" ".join(v.split()) for v in "".join(p.parts).splitlines() if v.strip()]
 questions=[]
 for i,line in enumerate(lines):
  m=re.fullmatch(r"(?:Gewinnspielfrage|Quizfrage|Preisfrage|Frage)\s*:\s*(.{5,220}\?)",line,re.I)
  if m: questions.append(m[1])
  elif re.fullmatch(r"Gewinnspielfrage|Quizfrage|Preisfrage",line,re.I) and i+1<len(lines) and lines[i+1].endswith("?") and len(lines[i+1])<=220: questions.append(lines[i+1])
 if len(set(questions))!=1: return
 question=questions[0]; x["question"]=question
 if x.get("answer"): return
 # Only deterministic arithmetic; never evaluate arbitrary source code.
 m=re.fullmatch(r"(?:Wie viel ist|Was ergibt|Was ist)\s+(\d{1,5})\s*([+×*−-])\s*(\d{1,5})\s*\?",question,re.I)
 if m:
  a,b=int(m[1]),int(m[3])
  result=a+b if m[2]=="+" else a*b if m[2] in ("×","*") else a-b
  x.update(answer=str(result),answerKind="suggestion",answerSource=x.get("directUrl") or x["url"])
 
# Evidence is only extracted from the fetched original, not from search snippets
# or unrelated portal cards. Unknown/conflicting values are intentionally absent.
def participation_facts(html,source,now):
 if not source or portal_url(source) or terms_link(source) or terms_link(FETCH_FINAL_URL.get(source,source)): return None
 p=AnswerPage(); p.feed(html)
 body=" ".join(" ".join(p.parts).split())
 page=ParticipationPage(); page.feed(html)
 evidence={}
 def record(key,value,pattern):
  match=re.search(pattern,body,re.I)
  if match:
   if key in evidence and evidence[key]["value"]!=value: evidence[key]={"value":None}
   elif key not in evidence: evidence[key]={"value":value,"quote":match.group(0)[:200]}
 # Explicit conditions only; avoid generic footer text, optional subscriptions and login links.
 for key,yes,no in (
  ("purchase",r"(?:Teilnahme (?:ist )?nur (?:mit|nach) (?:einem )?Kauf|für die Teilnahme (?:ist )?(?:ein )?Kauf erforderlich|(?<!keine )Kaufpflicht besteht|Kaufbeleg hochladen)",r"(?:kein Kauf erforderlich|keine Kaufpflicht besteht|ohne Kaufpflicht|Teilnahme ohne Kauf|Teilnahme (?:ist )?nicht an (?:einen )?Kauf gebunden)"),
  ("newsletter",r"(?:Teilnahme (?:ist )?nur (?:mit|bei) (?:einem )?Newsletter(?:-Abo)?|(?<!kein )Newsletter(?:-Abo)? (?:ist )?(?:Teilnahmevoraussetzung|verpflichtend|erforderlich)|für die Teilnahme (?:musst du|müssen Sie) (?:den |unseren )?Newsletter abonnieren)",r"(?:kein Newsletter(?:-Abo)? erforderlich|Newsletter(?:-Abo)? (?:ist )?(?:freiwillig|optional|nicht erforderlich)|Teilnahme ohne Newsletter)"),
  ("account",r"(?:Teilnahme (?:ist )?nur (?:mit|für) (?:einem )?(?:Kundenkonto|registrierte[nr]? (?:Nutzer|Kunden))|(?<!kein )(?<!keine )(?:Kundenkonto|Registrierung) (?:ist )?(?:Teilnahmevoraussetzung|erforderlich)|für die Teilnahme (?:musst du|müssen Sie) (?:dich |sich )?registrieren)",r"(?:kein Kundenkonto erforderlich|keine Registrierung erforderlich|Teilnahme ohne (?:Registrierung|Kundenkonto)|Registrierung (?:ist )?nicht erforderlich)"),
  ("desktop",r"(?:Teilnahme (?:ist )?nur (?:am|auf dem|über einen) (?:Desktop|PC|Computer)|Gewinnspiel (?:ist )?nur (?:am|auf dem) (?:Desktop|PC|Computer) (?:nutzbar|verfügbar|möglich))",r"(?:Teilnahme (?:auch )?(?:per|mit dem|am) Smartphone möglich|Teilnahme (?:auch )?mobil möglich)"),
 ):
  record(key,True,yes); record(key,False,no)
 record("germany",True,r"(?:Wohnsitz (?:in|innerhalb) (?:der Bundesrepublik )?Deutschland|Teilnahmeberechtigt sind[^.!?]{0,80}(?:in Deutschland wohnhaft|aus Deutschland))")
 record("germany",False,r"(?:Teilnahme (?:ist )?nur (?:aus|in) (?:Österreich|der Schweiz) möglich|Teilnahmeberechtigt sind ausschließlich Personen mit Wohnsitz in (?:Österreich|der Schweiz))")
 for value,pattern in (
  ("calendarDay",r"(?:einmal|1\s*mal)\s+(?:pro (?:Kalender)?tag|täglich)|(?:Teilnahme|mitmachen)\s+(?:ist\s+)?(?:einmal\s+)?täglich\s+möglich"),
  ("rolling24",r"(?:einmal|erneut|wieder)\s+(?:alle|nach|je)\s*24\s*Stunden|(?:alle|nach)\s+24\s*Stunden\s+(?:erneut\s+)?(?:teilnehmen|mitmachen)|(?:eine Teilnahme|1 Teilnahme)\s+pro\s+24\s*Stunden"),
  ("calendarWeek",r"(?:einmal|eine Teilnahme|1 Teilnahme)\s+pro\s+Kalenderwoche"),
  ("rolling7",r"(?:einmal|erneut|wieder)\s+(?:alle|nach)\s+(?:7|sieben)\s+Tagen?"),
  ("calendarMonth",r"(?:einmal|eine Teilnahme|1 Teilnahme)\s+pro\s+Kalendermonat"),
  ("once",r"(?:pro Person|je Person)\s+(?:ist\s+)?(?:nur\s+)?(?:eine Teilnahme|eine einmalige Teilnahme)\s+(?:erlaubt|möglich|zulässig)|(?:Teilnahme|mitmachen)\s+(?:ist\s+)?nur einmal\s+(?:möglich|erlaubt|zulässig)"),
 ): record("frequency",value,pattern)
 m=re.search(r"\b(\d{1,4})\s+(?:Gewinner(?:innen)?|Preise)\s+(?:werden (?:ausgelost|verlost)|zu gewinnen|gewinnen)\b|\b(?:wir verlosen|es gibt)\s+(\d{1,4})\s+(?:Preise|Gewinne)\b",body,re.I)
 if m:
  n=int(m[1] or m[2])
  if n>0: evidence["prizes"]={"value":n,"quote":m[0][:200]}
 m=re.search(r"\b(\d{1,2}|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn)\s+(?:Gewinnspiel[- ]?|Quiz[- ]?|Preis[- ]?)?Fragen\s+(?:richtig\s+)?beantworten\b",body,re.I)
 if m:
  n=int(m[1]) if m[1].isdigit() else {"zwei":2,"drei":3,"vier":4,"fünf":5,"sechs":6,"sieben":7,"acht":8,"neun":9,"zehn":10}[m[1].lower()]
  if 0<n<=50: evidence["questions"]={"value":n,"quote":m[0][:200]}
 record("regional",True,r"(?:Teilnahmeberechtigt sind ausschließlich Personen mit Wohnsitz in (?:Augsburg|Schwaben|Bayern)|Gewinn (?:muss|ist) (?:in|vor Ort in) [A-Za-zÄÖÜäöüß -]{2,50} (?:abgeholt werden|abzuholen)|nur Selbstabholung)")
 method="email" if extract_email_participation(html,source) else "form" if participation_form(page) or embedded_form(html,source) else "unknown"
 deadline=explicit_deadline(body,now)
 return {"schema":1,"source":source,"checkedAt":now.isoformat(),"method":method,"deadline":deadline.isoformat() if deadline else "", "facts":{k:v for k,v in evidence.items() if v.get("value") is not None}}

def verify_originals(items,old,now):
 import time
 prior={x.get("id"):x for x in old}
 robots_cache={}
 checked=0
 today=now.date().isoformat()
 for x in sorted(items,key=lambda x: (not bool(re.search(r"(?:freundin|instyle|elle|harpersbazaar|esquire)\.de/",str(x.get("directUrl") or x.get("url")))) or bool(prior.get(x.get("id"),{}).get("embeddedForm")),prior.get(x.get("id"),{}).get("participationSchema")==1,prior.get(x.get("id"),{}).get("originalChecked",""))):
  u=x.get("directUrl") or x.get("url")
  if not u or portal_url(u) or x.get("instagram"): continue
  q=urllib.parse.urlsplit(u)
  if q.scheme!="https" or not q.hostname or q.username or q.password: continue
  if q.hostname in ("gewinnspielchecker.de","www.12gewinn.de","12gewinn.de"): continue
  prev=prior.get(x.get("id"),{})
  carry_embedded_form(x,prev)
  if (prev.get("directUrl") or prev.get("url"))==u and isinstance(prev.get("qualityFacts"),dict) and prev["qualityFacts"].get("source")==u and "qualityFacts" not in x:
   x["qualityFacts"]=prev["qualityFacts"]
  if (prev.get("directUrl") or prev.get("url"))==u and isinstance(prev.get("emailParticipation"),dict) and prev["emailParticipation"].get("source")==u:
   x["emailParticipation"]=prev["emailParticipation"]
   if prev.get("emailSchema")==1:x["emailSchema"]=1
  if (prev.get("directUrl") or prev.get("url"))==u and prev.get("originalChecked")==today and prev.get("participationSchema")==1 and prev.get("emailSchema")==1 and isinstance(prev.get("qualityFacts"),dict):
   for k in ("qualityFacts","originalChecked","originalReview","originalVerified","participationSchema","participationIssue","answer","answerSource","answerKind","question","emailParticipation","emailSchema"):
    if k in prev: x[k]=prev[k]
   if prev.get("originalVerified"): x["needsReview"]=False
   continue
  if checked>=24: continue
  page_attempted=False
  try:
   origin=q.scheme+"://"+q.netloc
   if origin not in robots_cache:
    rp=urllib.robotparser.RobotFileParser(); rp.set_url(origin+"/robots.txt")
    rp.parse(get(rp.url).splitlines()); robots_cache[origin]=rp
   if not robots_cache[origin].can_fetch(AGENT,u): continue
   checked+=1
   page_attempted=True
   html=get(u); p=AnswerPage(); p.feed(html)
   x["participationSchema"]=1
   update_embedded_form(x,html,u)
   update_email_participation(x,html,u)
   issue=page_participation(html,u,require_evidence=str(x.get("id","")).startswith(("orig-","niche-")))
   if issue:
    x["participationIssue"]=issue
    time.sleep(1)
    continue
   body=" ".join(" ".join(p.parts).split())
   facts=participation_facts(html,u,now)
   if facts: x["qualityFacts"]=facts
   deadline=explicit_deadline(body,now)
   if deadline and deadline<now.date():
    x["qualityRejected"]="Originalseite: Teilnahmefrist abgelaufen"
   elif deadline and x.get("end") and deadline.isoformat()!=x["end"]:
    x["end"]=deadline.isoformat(); x["needsReview"]=True
   probe={**x}; assess_conditions(html,probe)
   form_page=ParticipationPage(); form_page.feed(html); form=participation_form(form_page) or bool(x.get("embeddedForm"))
   risk=bool(re.search(r"teilnahme (?:erfolgt )?ausschließlich (?:über|per) (?:whatsapp|instagram|facebook)|kostenpflichtige (?:sms|hotline)|kaufbeleg hochladen",body,re.I))
   x["originalChecked"]=today
   x["originalVerified"]=bool((form or x.get("emailParticipation")) and not risk and not probe["needsReview"])
   x["originalReview"]="Originalseite geprüft; Bedingungen vollständig bestätigt" if x["originalVerified"] else "Originalseite geprüft; Bedingungen noch offen"
   if x["originalVerified"]: x["needsReview"]=False
   elif risk or not (form or x.get("emailParticipation")):
    x["needsReview"]=True
    if not risk: x["originalReview"]="Originalseite geprüft; konkrete Online-Teilnahme nicht erkannt"
   a=extract_answer(html)
   if a: x.update(answer=a,answerSource=u,answerKind="published")
   quiz_details(html,x)
  except Exception as e:
   if isinstance(e,urllib.error.HTTPError) and e.code in (404,410) and page_attempted:
    x["brokenDirectUrl"]=u
   x.pop("qualityFacts",None)
   x["originalReview"]="Originalseite derzeit nicht erreichbar oder nicht prüfbar"
   x["needsReview"]=True
   x["originalVerified"]=False
   print("Original verification unavailable",type(e).__name__)
  time.sleep(1)
 print("Original pages checked:",checked)

def is_calendar(x):
 return bool(x.get("daily") or re.search(r"adventskalender|adventsgewinnspiel|weihnachtskalender",x.get("title",""),re.I))

def daily_details(items,old,now):
 import time
 today=now.date().isoformat()
 prior={x.get("id"):x for x in old}
 candidates=[x for x in items if is_calendar(x)]
 for x in candidates:
  for k in ("answer","answerSource","answerKind","question","dailyPrize","dailyDate"):
   x.pop(k,None)
  prev=prior.get(x.get("id"),{})
  if prev.get("dailyDate")==today and prev.get("directUrl")==x.get("directUrl"):
   for k in ("answer","answerSource","answerKind","question","dailyPrize","dailyDate"):
    if k in prev: x[k]=prev[k]
  x["dailyAttempt"]=prev.get("dailyAttempt","")
 if now.month!=12: return
 checked=0
 for x in sorted(candidates,key=lambda x:x.get("dailyAttempt","")):
  if x.get("dailyDate")==today and x.get("dailyPrize") and x.get("answer"): continue
  try:
   if (now-datetime.datetime.fromisoformat(x["dailyAttempt"])).total_seconds()<3600: continue
  except (ValueError,TypeError,KeyError): pass
  u=x.get("directUrl")
  if not u or checked>=24: continue
  q=urllib.parse.urlsplit(u)
  if q.scheme!="https" or not q.hostname or q.username or q.password: continue
  checked+=1
  x["dailyAttempt"]=now.isoformat()
  try:
   rp=urllib.robotparser.RobotFileParser(); rp.set_url(q.scheme+"://"+q.netloc+"/robots.txt")
   rp.parse(get(rp.url).splitlines())
   if not rp.can_fetch(AGENT,u): continue
   html=get(u); issue=page_participation(html,u)
   if issue:
    x["participationIssue"]=issue; continue
   p=AnswerPage(); p.feed(html)
   lines=[" ".join(v.split()) for v in "".join(p.parts).splitlines() if v.strip()]
   # Require the date and explicit prize/answer label on the same line.
   date=rf"(?:{now.day}\.\s*Dezember|0?{now.day}\.12\.{now.year}|{today})"
   for line in lines:
    m=re.fullmatch(date+r"\s*[:–-]\s*(?:Tagesgewinn|Heutiger Gewinn|Gewinn des Tages)\s*:\s*(.{3,180})",line,re.I)
    if m: x.update(dailyPrize=m[1],dailyDate=today)
    m=re.fullmatch(date+r"\s*[:–-]\s*(?:Richtige Antwort|Lösungswort|Gewinnspiellösung)\s*:\s*(.{1,120})",line,re.I)
    if m and usable_answer(m[1]): x.update(answer=m[1],answerSource=u,answerKind="published",dailyDate=today)
  except Exception as e: print("Daily detail unavailable",type(e).__name__)
  finally: time.sleep(1)
 print("Daily pages checked:",checked,"dated prizes:",sum(bool(x.get("dailyPrize")) for x in candidates))

FETCH_CACHE={}
FETCH_FINAL_URL={}
def get(u):
 if u in FETCH_CACHE: return FETCH_CACHE[u]
 req=urllib.request.Request(u,headers={"User-Agent":AGENT})
 with urllib.request.urlopen(req,timeout=25) as f:
  FETCH_FINAL_URL[u]=f.geturl()
  body=f.read(4000000).decode("utf-8","replace")
 FETCH_CACHE[u]=body
 return body
class Twelve(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]; self.link=None; self.links=[]; self.headings=[]; self.heading=None
 def handle_starttag(self,t,attrs):
  a=dict(attrs)
  if t in ("h2","h3"): self.heading=""
  if t=="a": self.link=[a.get("href",""),""]
  if t in ("h2","h3","article","div","p","dt","dd","li"): self.parts.append("\n")
 def handle_data(self,t):
  self.parts.append(t)
  if self.heading is not None: self.heading+=t
  if self.link is not None: self.link[1]+=t
 def handle_endtag(self,t):
  if t in ("h2","h3") and self.heading is not None:
   self.headings.append((len("".join(self.parts)),self.heading.strip())); self.heading=None
  if t=="a" and self.link is not None:
   self.links.append((len("".join(self.parts)),*self.link)); self.link=None
TWELVE_METADATA_SCHEMA=1
TWELVE_DETAIL_SCHEMA=9

def twelve_id(url):
 q=urllib.parse.urlsplit(url)
 m=re.match(r"^/gewinnspiel/(\d+)(?:-|/|$)",q.path)
 return m[1] if m and q.hostname in ("www.12gewinn.de","12gewinn.de") else None

class ContestArticles(HTMLParser):
 """Collect only explicitly identified contest articles, never adjacent recommendations."""
 def __init__(self):
  super().__init__(convert_charrefs=False); self.articles=[]; self.depth=0; self.attrs={}; self.parts=[]
 def handle_starttag(self,tag,attrs):
  if tag=="article":
   if not self.depth: self.attrs=dict(attrs); self.parts=[]
   self.depth+=1
  if self.depth==1: self.parts.append(self.get_starttag_text())
 def handle_startendtag(self,tag,attrs):
  if self.depth==1: self.parts.append(self.get_starttag_text())
 def handle_endtag(self,tag):
  if not self.depth: return
  if self.depth==1: self.parts.append("</"+tag+">")
  if tag=="article":
   self.depth-=1
   if not self.depth:
    self.articles.append((self.attrs,"".join(self.parts)))
 def handle_data(self,t):
  if self.depth==1: self.parts.append(t)
 def handle_entityref(self,t): self.handle_data("&"+t+";")
 def handle_charref(self,t): self.handle_data("&#"+t+";")

class ContestFacts(HTMLParser):
 def __init__(self):
  super().__init__(); self.capture=None; self.parts=[]; self.title=""; self.href=""; self.label=""; self.facts={}; self.main_prize=False; self.prize=""
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=="p": self.main_prize="main-prize" in a.get("class","").split()
  if tag in ("h1","h2","dt","dd") or (tag=="strong" and self.main_prize):
   if self.capture is None: self.capture=tag; self.parts=[]
  if tag=="a" and self.capture=="h2": self.href=a.get("href","")
 def handle_data(self,t):
  if self.capture: self.parts.append(t)
 def handle_endtag(self,tag):
  if tag=="p": self.main_prize=False
  if self.capture!=tag: return
  v=" ".join("".join(self.parts).split())
  self.capture=None
  if tag in ("h1","h2") and not self.title: self.title=v
  elif tag=="dt": self.label=v
  elif tag=="dd" and self.label:
   # Conflicting labels are not evidence; do not choose the last occurrence.
   self.facts[self.label]=v if self.label not in self.facts or self.facts[self.label]==v else ""
   self.label=""
  elif tag=="strong" and not self.prize: self.prize=v
 def metadata(self):
  return {k:v[:250] for k,v in (("organizer",self.facts.get("Veranstalter","")),("prize",self.facts.get("Hauptgewinn","") or self.prize),("prizeValue",self.facts.get("Gewinnwert",""))) if v}

def scoped_twelve_detail(html,url,ident):
 p=ContestArticles(); p.feed(html)
 if twelve_id(url)!=ident: return None
 matches=[body for attrs,body in p.articles if attrs.get("data-contest-id")==ident and "data-contest-detail" in attrs]
 return matches[0] if len(matches)==1 else None

def parse_twelve_cards(html,source,now):
 p=ContestArticles(); p.feed(html); out=[]
 for attrs,body in p.articles:
  ident=attrs.get("data-contest-id","")
  if not ident.isdigit() or "data-contest-card" not in attrs or attrs.get("data-contest-recommended")=="true": continue
  facts=ContestFacts(); facts.feed(body)
  u=urllib.parse.urljoin(source,facts.href)
  if not facts.title or twelve_id(u)!=ident: continue
  page=AnswerPage(); page.feed(body); text=" ".join(" ".join(page.parts).split())
  if re.search(r"nur mit Kauf|(?<!keine )(?<!ohne )Kaufpflicht",text,re.I) or (re.search(r"Pflicht-Follow",text,re.I) and not re.search(r"instagram",text,re.I)): continue
  try: end=datetime.datetime.strptime(facts.facts.get("Einsendeschluss",""),"%d.%m.%Y").date()
  except ValueError: continue
  if end<now.date(): continue
  out.append(dict(id="12g-"+ident,title=facts.title,url=u,end=end.isoformat(),daily=False,instagram=bool(re.search(r"instagram",text,re.I)),needsReview=True,source=source,review="Wohnsitz und Teilnahmebedingungen noch prüfen",metadataSchema=TWELVE_METADATA_SCHEMA,**facts.metadata()))
 return out

def sanitize_twelve(x):
 if not str(x.get("id","")).startswith("12g-") or x.get("metadataSchema")==TWELVE_METADATA_SCHEMA: return x
 # The former page-wide extraction could pick facts from another contest.
 for k in ("organizer","prize","prizeValue","conditionsSchema"): x.pop(k,None)
 if x.get("answerSource")==x.get("url"):
  for k in ("answer","answerSource","answerKind"): x.pop(k,None)
 x.update(needsReview=True,review="Gewinnspieldaten werden erneut geprüft")
 return x

def twelve(now):
 base="https://www.12gewinn.de"; robots=urllib.robotparser.RobotFileParser(); robots.set_url(base+"/robots.txt"); robots.parse(get(robots.url).splitlines())
 out={}
 pages=["/kostenlose-gewinnspiele","/gewinnspiele","/gewinnspiele-ohne-newsletter"]
 if advent_active(now): pages.append("/adventskalender-gewinnspiele")
 seen=set()
 for page in pages:
  if page in seen or len(seen)>=16: continue
  seen.add(page)
  source=base+page
  if not robots.can_fetch(AGENT,source): continue
  try: html=get(source)
  except Exception as e: print("12Gewinn page unavailable",source,type(e).__name__); continue
  nav=AnswerPage(); nav.feed(html)
  for href,label in nav.links:
   q=urllib.parse.urlsplit(urllib.parse.urljoin(source,href))
   if q.hostname!="www.12gewinn.de" or not re.fullmatch(r"/(?:kostenlose-gewinnspiele|adventskalender-gewinnspiele|gewinnspiele|gewinnspiele-ohne-newsletter)(?:/seite/\d+)?/?",q.path): continue
   if not (re.fullmatch(r"\s*(?:\d+|weiter|nächste(?: seite)?|»|›)\s*",label,re.I) or re.search(r"(?:^|&)(?:page|seite|p)=\d+(?:&|$)",q.query)): continue
   target=q.path+("?" + q.query if q.query else "")
   if target not in pages and len(pages)<16: pages.append(target)
  for x in parse_twelve_cards(html,source,now): out[x["id"]]=x
 print("12Gewinn candidates:",len(out))
 return list(out.values())

class TwelveCTA(HTMLParser):
 """Extract a public CTA explicitly bound to the exact 12Gewinn listing ID."""
 def __init__(self,ident):
  super().__init__(); self.ident=ident; self.current=None; self.links=[]
 def handle_starttag(self,tag,attrs):
  if tag=="a":
   a=dict(attrs)
   self.current=[a.get("href",""),""] if a.get("data-klick")==self.ident else None
 def handle_data(self,t):
  if self.current is not None: self.current[1]+=t
 def handle_endtag(self,tag):
  if tag=="a" and self.current is not None: self.links.append(self.current); self.current=None
def twelve_cta(html,source,ident):
 if twelve_id(source)!=ident: return None
 p=TwelveCTA(ident); p.feed(html)
 found=set()
 for href,label in p.links:
  if not is_participation_cta(label,source,True): continue
  try:
   u=urllib.parse.urljoin(source,href); q=urllib.parse.urlsplit(u)
   if q.scheme=="https" and q.hostname and not q.username and not q.password and not portal_url(u) and not terms_link(u) and not any(q.hostname==h or q.hostname.endswith("."+h) for h in ("google.com","doubleclick.net","facebook.com","x.com","wa.me")): found.add(u)
  except ValueError: continue
 return next(iter(found)) if len(found)==1 else None
def twelve_priority(x,prior):
 prev=prior.get(x.get("id"),{})
 if prev.get("url")!=x.get("url"): prev={}
 return (bool(x.get("directUrl") or prev.get("directUrl")),prev.get("twelveLinkAttempted",""),prev.get("detailSchema")==TWELVE_DETAIL_SCHEMA,x.get("end") or "9999")
def enrich_twelve(items,now,old):
 import time
 prior={x.get("id"):x for x in old}
 for x in items: sanitize_twelve(x)
 robots=urllib.robotparser.RobotFileParser(); robots.set_url("https://www.12gewinn.de/robots.txt"); robots.parse(get(robots.url).splitlines())
 checked=0
 for x in sorted(items,key=lambda x: twelve_priority(x,prior)):
  if not x.get("id","").startswith("12g-"): continue
  prev=prior.get(x["id"],{})
  if prev.get("url")!=x.get("url"): prev={}
  if prev.get("twelveLinkAttempted"): x["twelveLinkAttempted"]=prev["twelveLinkAttempted"]
  if prev.get("directUrl") and (prev.get("directLinkSchema")==LINK_SCHEMA or prev.get("detailSchema") in (8,TWELVE_DETAIL_SCHEMA)):
   x.setdefault("directUrl",prev["directUrl"])
   x["directLinkSchema"]=LINK_SCHEMA
  if prev.get("metadataSchema")==TWELVE_METADATA_SCHEMA and x.get("metadataSchema")!=TWELVE_METADATA_SCHEMA:
   for k in ("title","organizer","prize","prizeValue","metadataSchema"):
    if k in prev: x[k]=prev[k]
  if prev.get("detailSchema")==TWELVE_DETAIL_SCHEMA:
   for k in ("detailSchema","detailChecked","needsReview","conditionsSchema","review","daily","excluded","answerKind","answer","answerSource","linkExtractionSchema"):
    if k in prev: x[k]=prev[k]
   if x.get("directUrl") and prev.get("detailChecked")==now.date().isoformat() and prev.get("linkExtractionSchema")==LINK_SCHEMA: continue
  if checked>=60 or not robots.can_fetch(AGENT,x["url"]): continue
  checked+=1
  try:
   x["twelveLinkAttempted"]=now.isoformat()
   full_html=get(x["url"])
   if twelve_id(FETCH_FINAL_URL.get(x["url"],x["url"]))!=x["id"][4:]: continue
   direct=twelve_cta(full_html,x["url"],x["id"][4:])
   if direct:
    x["directUrl"]=direct
    x["directLinkSchema"]=LINK_SCHEMA
    x["linkExtractionSchema"]=LINK_SCHEMA
   html=scoped_twelve_detail(full_html,x["url"],x["id"][4:])
   if not html: continue
   facts=ContestFacts(); facts.feed(html)
   if not facts.title: continue
   x.update(title=facts.title,metadataSchema=TWELVE_METADATA_SCHEMA,detailSchema=TWELVE_DETAIL_SCHEMA,detailChecked=now.date().isoformat())
   x.update(facts.metadata())
   if not direct: update_participation_link(x,html,x["url"],extra=True)
   assess_conditions(html,x)
   a=extract_answer(html)
   if a: x.update(answer=a,answerSource=x["url"],answerKind="published")
   if re.search(r"täglich(?:e|en)? (?:gewinnspiele|gewinnchancen|preise)|jeden tag ein türchen",x["title"],re.I): x["daily"]=True
  except Exception as e: print("12Gewinn detail:",type(e).__name__)
  finally: time.sleep(1)
 print("12Gewinn details checked:",checked,"direct links:",sum(bool(x.get("directUrl")) for x in items))

def advent_table(now):
 import hashlib
 source="https://www.gute-adventskalender.de/adventskalender-gewinnspiele/"
 robots=urllib.robotparser.RobotFileParser(); robots.set_url(urllib.parse.urljoin(source,"/robots.txt")); robots.parse(get(robots.url).splitlines())
 if not robots.can_fetch(AGENT,source): return []
 class Rows(HTMLParser):
  def __init__(self): super().__init__(); self.rows=[]; self.row=None; self.cell=None
  def handle_starttag(self,t,a):
   if t=="tr": self.row=[]
   if t=="td" and self.row is not None: self.cell=["",[]]
   if t=="a" and self.cell is not None: self.cell[1].append(dict(a).get("href",""))
  def handle_data(self,t):
   if self.cell is not None: self.cell[0]+=t+" "
  def handle_endtag(self,t):
   if t=="td" and self.cell is not None and self.row is not None: self.row.append(self.cell); self.cell=None
   if t=="tr" and self.row is not None: self.rows.append(self.row); self.row=None
 p=Rows(); p.feed(get(source)); out=[]
 for row in p.rows:
  if len(row)<5: continue
  title=row[0][0].strip(); period=row[1][0]; method=row[3][0]
  dates=re.findall(r"(\d{1,2})\s*\.\s*(\d{1,2})\s*\.",period)
  if len(dates)<2 or "2026" not in period or not title: continue
  if re.search(r"kaufpflicht|mit kauf|kassenbon|markieren|teilen|folgen",method,re.I): continue
  try:
   start=datetime.date(2026,int(dates[0][1]),int(dates[0][0])); end=datetime.date(2026,int(dates[-1][1]),int(dates[-1][0]))
  except ValueError: continue
  if not start<=now.date()<=end: continue
  links=[urllib.parse.urljoin(source,u) for cell in row[-2:] for u in cell[1]]
  links=[u for u in links if urllib.parse.urlsplit(u).scheme=="https" and urllib.parse.urlsplit(u).hostname not in (None,"www.gute-adventskalender.de","gute-adventskalender.de")]
  if not links: continue
  u=links[0]; ident="gad-"+hashlib.sha256(u.encode()).hexdigest()[:20]
  out.append(dict(id=ident,title=title,url=u,end=end.isoformat(),daily=bool(re.search(r"täglich",method,re.I)),source=source,needsReview=True,review="Adventskalender-Verzeichnis: Teilnahmebedingungen und Wohnsitz beim Veranstalter prüfen"))
 print("Advent table candidates:",len(out)); return out

def directory(now):
 import hashlib
 source="https://www.gewinnspielverzeichnis.de/aktuelle_gewinnspiele.html"
 robots=urllib.robotparser.RobotFileParser(); robots.set_url(urllib.parse.urljoin(source,"/robots.txt")); robots.parse(get(robots.url).splitlines())
 if not robots.can_fetch(AGENT,source): return []
 p=Twelve(); p.feed(get(source)); body="".join(p.parts); last=0; out=[]
 for pos,href,label in p.links:
  if not re.search(r"zum gewinnspiel",label,re.I): continue
  block=body[last:pos]; last=pos
  m=re.search(r"Einsendeschluss\s*:?\s*(\d{2}\.\d{2}\.\d{4})",block)
  prize=re.search(r"Preis:\s*([^\n]+)",block)
  if not m or not prize: continue
  end=datetime.datetime.strptime(m[1],"%d.%m.%Y").date()
  if end<now.date(): continue
  if re.search(r"Kaufpflicht|Kaufbeleg",block,re.I): continue
  if not re.search(r"instagram",block,re.I) and re.search(r"Freunde markieren|Story teilen|Account folgen",block,re.I): continue
  u=urllib.parse.urljoin(source,href)
  if urllib.parse.urlsplit(u).scheme not in ("https","http"): continue
  title=prize[1].strip()[:250]
  ident="gsv-"+hashlib.sha256((u+"|"+title).encode()).hexdigest()[:20]
  x=dict(id=ident,title=title,prize=title,url=u,end=end.isoformat(),daily=False,source=source,needsReview=True,review="Teilnahmebedingungen beim Veranstalter prüfen")
  a=re.search(r"Lösungsvorschlag:\s*([^\n]+)",block)
  if a and usable_answer(a[1].strip()): x.update(answer=a[1].strip(),answerSource=source,answerKind="suggestion")
  out.append(x)
 print("Directory candidates:",len(out)); return out

SOURCE_RUN={}
def explicit_deadline(body,now):
 months={"januar":1,"februar":2,"märz":3,"april":4,"mai":5,"juni":6,"juli":7,"august":8,"september":9,"oktober":10,"november":11,"dezember":12}
 prefix=r"(?:teilnahmeschluss|einsendeschluss|aktionsende|enddatum|teilnahmefrist|(?:gewinnspiel|verlosung)\s+endet|teilnahme\s+(?:ist\s+)?(?:möglich\s+)?bis|mitmachen\s+bis)\s*(?:ist|am|:|bis|zum|\s)*"
 dates=set()
 for m in re.finditer(prefix+r"(\d{1,2})\.\s*(\d{1,2}|"+ "|".join(months)+r")\.?\s*(20\d{2})",body,re.I):
  try: dates.add(datetime.date(int(m[3]),int(m[2]) if m[2].isdigit() else months[m[2].lower()],int(m[1])))
  except ValueError: pass
 for m in re.finditer(prefix+r"(20\d{2})-(\d{2})-(\d{2})",body,re.I):
  try: dates.add(datetime.date(int(m[1]),int(m[2]),int(m[3])))
  except ValueError: pass
 return next(iter(dates)) if len(dates)==1 else None

def original_sources(now, discovered=()):
 import hashlib,time
 out=[]
 for source,organizer,pattern in (
  ("https://www.fantasy.de/aktionen-events/aktuelle-programm-aktionen","Radio Fantasy",r"^/aktionen-events/aktuelle-programm-aktionen/[^/]+"),
  ("https://www.br.de/radio/bayern1/","Bayern 1",r"^/radio/bayern1/[^/]*(?:gewinnspiel|verlosung)[^/]*"),
  ("https://www.radioarabella.de/","Radio Arabella",r"^/[^/]*(?:gewinnspiel|verlosung)[^/]*"),
  ("https://www.rockantenne.de/aktionen/","ROCK ANTENNE",r"^/aktionen/[^/]+"),
  ("https://www.fuersie.de/gewinnspiele","FÜR SIE",r"^/.*(?:gewinnspiel|verlosung)[^/]*"),
  ("https://www.essen-und-trinken.de/gewinnspiele","essen & trinken",r"^/.*(?:gewinnspiel|verlosung)[^/]*"),
  ("https://www.freundin.de/lifestyle/gewinnspiele","freundin",r"^/lifestyle/gewinnspiele/[^/]+"),
  ("https://buechermenschen.de/gewinnspiel/","büchermenschen",r"^/gewinnspiel/[^/]+"),
  ("https://www.antenne.de/programm/aktionen/","ANTENNE BAYERN",r"^/programm/aktionen/[^/]+"),
  ("https://www.starradio.bayern/winzone/","Star Radio Bayern",r"^/winzone/[^/]+"),
 )+tuple(discovered):
  metric=SOURCE_RUN[source]={"status":"started","links":0,"checked":0,"accepted":0}
  try:
   robots=urllib.robotparser.RobotFileParser(); robots.set_url(urllib.parse.urljoin(source,"/robots.txt")); robots.parse(get(robots.url).splitlines())
   if not robots.can_fetch(AGENT,source): metric["status"]="robots_denied"; continue
   p=AnswerPage(); p.feed(get(source)); links={}
   for href,label in p.links:
    u=urllib.parse.urljoin(source,href); q=urllib.parse.urlsplit(u)
    if q.scheme!="https" or q.hostname!=urllib.parse.urlsplit(source).hostname or not re.match(pattern,q.path): continue
    u=urllib.parse.urlunsplit((q.scheme,q.netloc,q.path,"",""))
    label=" ".join(label.split())
    if len(label)>12 and len(label)<250 and "teilnahmebedingungen" not in label.lower(): links.setdefault(u,label)
   metric["links"]=len(links)
   for u,title in list(links.items())[:(3 if (source,organizer,pattern) in discovered else 8)]:
    if not robots.can_fetch(AGENT,u): continue
    try:
     metric["checked"]+=1
     time.sleep(1); html=get(u); p=AnswerPage(); p.feed(html); body=" ".join(" ".join(p.parts).split())
     if page_participation(html,u,require_evidence=True):
      metric["noParticipation"]=metric.get("noParticipation",0)+1; continue
     if re.search(r"leider zu spät|gewinnspiel ist abgelaufen|kaufbeleg hochladen|kostenpflichtige hotline|freunde markieren|beitrag teilen",body,re.I): continue
     end=explicit_deadline(body,now)
     if not end:
      metric["noDeadline"]=metric.get("noDeadline",0)+1; continue
     if end<now.date():
      metric["expired"]=metric.get("expired",0)+1; continue
     email_info=extract_email_participation(html,u)
     if not email_info and not re.search(r"formular|online teilnehmen|online mitmachen|jetzt mitmachen|jetzt teilnehmen|hier teilnehmen|hier mitmachen",body,re.I) and not re.search(r"<form\b",html,re.I) and not embedded_form(html,u):
      metric["noParticipation"]=metric.get("noParticipation",0)+1; continue
     if re.search(r"teilnahme (?:erfolgt )?ausschließlich (?:über|per) (?:whatsapp|instagram)|live im radio mitspielen",body,re.I): continue
     x=dict(id="orig-"+hashlib.sha256(u.encode()).hexdigest()[:20],title=title,url=u,directUrl=u,organizer=organizer,end=end.isoformat(),daily=False,source=source,needsReview=True,review="Originalquelle: Teilnahmebedingungen prüfen")
     update_embedded_form(x,html,u)
     update_email_participation(x,html,u)
     facts=participation_facts(html,u,now)
     if facts:x["qualityFacts"]=facts
     a=extract_answer(html)
     if a: x.update(answer=a,answerSource=u,answerKind="published")
     out.append(x); metric["accepted"]+=1
    except Exception as e: print("Original detail unavailable",type(e).__name__)
   metric["status"]="completed"
  except Exception as e:
   metric["status"]=type(e).__name__
   print("Original source unavailable",organizer,type(e).__name__)
 print("Original source candidates:",len(out))
 return out

def more_directories(now):
 import hashlib
 out={}
 for source in ("https://www.gewinnhai.de/gewinnspiele","https://www.gewinnhai.de/kostenlose-gewinnspiele","https://gewinnguide.de/gewinnspiele/","https://www.gewinnspiele-markt.de/aktuelle-gewinnspiele.html"):
  try:
   robots=urllib.robotparser.RobotFileParser(); robots.set_url(urllib.parse.urljoin(source,"/robots.txt")); robots.parse(get(robots.url).splitlines())
   if not robots.can_fetch(AGENT,source): continue
   p=Twelve(); p.feed(get(source)); body="".join(p.parts)
   for j,(pos,title) in enumerate(p.headings):
    endpos=p.headings[j+1][0]-len(p.headings[j+1][1]) if j+1<len(p.headings) else len(body)
    block=body[pos:endpos]; title=re.sub(r"^\d+\.\s*|\s+Anzeige$","",title).strip()
    if len(title)<12 or not re.search(r"gewinn|verlos|advent",title,re.I): continue
    if re.search(r"Kaufbeleg nötig|Teilnahme\s*Kauf\b|Loskauf|kostenpflichtig|Kaufpflicht",block,re.I): continue
    dates=re.findall(r"(?:Enddatum|Teilnahmeschluss|Einsendeschluss|bis|–)\s*:?\s*(\d{1,2}\.\d{1,2}\.\d{4})",block,re.I)
    end=explicit_deadline(block,now)
    if not end and dates and len(set(dates))==1:
     try: end=datetime.datetime.strptime(dates[0],"%d.%m.%Y").date()
     except ValueError: pass
    if not end: continue
    if end<now.date(): continue
    links=[]
    for offset,href,label in p.links:
     if not pos<=offset<=endpos or not re.search(r"details|zum gewinnspiel|teilnehmen",label,re.I): continue
     u=urllib.parse.urljoin(source,href); q=urllib.parse.urlsplit(u)
     if q.scheme=="https" and q.hostname and not q.username and not q.password and u!=source: links.append(u)
    if not links: continue
    u=links[0]; ident="extra-"+hashlib.sha256((source+"|"+title+"|"+u).encode()).hexdigest()[:20]
    if any(v["url"]==u and v["end"]==end.isoformat() for v in out.values()): continue
    x=dict(id=ident,title=title,url=u,end=end.isoformat(),daily=False,source=source,needsReview=True,instagram=bool(re.search(r"instagram",title,re.I)),review="Neue Quelle: Teilnahmebedingungen prüfen")
    span=re.search(r"(\d{1,2})\.(\d{1,2})\.\s*[–-]\s*\d{1,2}\.\d{1,2}\.(\d{4})",block)
    if span:
     try: x["start"]=datetime.date(int(span[3]),int(span[2]),int(span[1])).isoformat()
     except ValueError: pass
    out[ident]=x
   print("Extra directory",source,"cumulative",len(out))
  except Exception as e: print("Extra directory unavailable",source,type(e).__name__)
 return list(out.values())

def enrich_extra(items, old, now):
 prior={x.get("id"):x for x in old if x.get("id")}
 checked=0
 robots_cache={}
 for x in sorted((v for v in items if v.get("id","").startswith("extra-")),key=lambda v:prior.get(v["id"],{}).get("extraChecked","")):
  prev=prior.get(x["id"],{})
  if prev.get("url")==x.get("url"):
   for k in ("directUrl","directLinkSchema","linkExtractionSchema","extraChecked","answer","answerSource","review","needsReview"):
    if k in prev: x[k]=prev[k]
  if checked>=20 or (x.get("extraChecked")==now.date().isoformat() and x.get("linkExtractionSchema")==LINK_SCHEMA): continue
  u=x.get("url","")
  try:
   q=urllib.parse.urlsplit(u)
   if q.scheme!="https" or not q.hostname or q.username or q.password: continue
   if q.hostname not in ("www.gewinnhai.de","gewinnhai.de","gewinnguide.de","www.gewinnguide.de","www.gewinnspiele-markt.de","gewinnspiele-markt.de"):
    x["directUrl"]=u
    continue
   checked+=1
   origin=q.scheme+"://"+q.netloc
   if origin not in robots_cache:
    robot=urllib.robotparser.RobotFileParser()
    robot.set_url(origin+"/robots.txt")
    robot.parse(get(robot.url).splitlines())
    robots_cache[origin]=robot
   if not robots_cache[origin].can_fetch(AGENT,u): continue
   html=get(u)
   update_participation_link(x,html,u,extra=True,robots=robots_cache[origin])
   x["extraChecked"]=now.date().isoformat()
  except Exception as e:
   print("Extra detail unavailable",type(e).__name__)
 print("Extra details checked:",checked)

NICHE_BLOCKED=("gewinnspielchecker.de","12gewinn.de","gewinnhai.de","gewinnspiele-markt.de","gewinnspielverzeichnis.de","gute-adventskalender.de","gewinnguide.de","gewinnspiele.de","gewinnspiel.de","instagram.com","facebook.com","pinterest.com","tiktok.com")
def niche_url(u):
 try:
  q=urllib.parse.urlsplit(u); host=q.hostname or ""
  return q.scheme=="https" and bool(re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}",host,re.I)) and q.port in (None,443) and not q.username and not q.password and not any(host==d or host.endswith("."+d) for d in NICHE_BLOCKED)
 except ValueError: return False

def niche_search(now, old, health, targeted=""):
 import os, hashlib
 key=os.environ.get("TAVILY_API_KEY")
 if not key:
  health["Tavily"]="API-Key fehlt"
  return []
 month=now.strftime("%Y-%m")
 budget=old.get("nicheBudget",{})
 if budget.get("month")!=month: budget={"month":month,"used":0}
 old["nicheBudget"]=budget
 slot=now.strftime("%Y-%m-%d")+"-"+str(now.hour//8)
 if budget.get("used",0)>=900:
  health["Tavily"]="Monatsbudget ausgeschöpft"; return []
 if not targeted and budget.get("slot")==slot:return []
 if not targeted:budget["slot"]=slot
 queries=[
  '"wir verlosen" "Teilnahmeschluss" Augsburg Schwaben',
  '"zu gewinnen" "Einsendeschluss" Manufaktur Onlineshop',
  '"wir verlosen" "Teilnahmeschluss" Stadtmagazin',
  '"Gewinnspiel" "Einsendeschluss" Kundenmagazin',
  '"Gewinnspiel" "Teilnahmeschluss" Tourismus Ferienregion',
  '"wir verlosen" "Gewinnspiel" Hofladen Einzelhandel',
  '"unter allen Einsendungen" "Gewinnspiel" E-Mail',
  '"wir verlosen" "Einsendeschluss" Verlag',
  '"Gewinnspiel" "Teilnahmeschluss" Lokalradio Bayern',
  '"Gewinnspiel" "Selbstabholung" "Teilnahmeschluss"',
  '"Gewinnspiel" "Teilnahmeschluss" Katzenmagazin Tierbedarf',
  '"wir verlosen" "Einsendeschluss" Heimtier Fachmagazin',
  '"Gewinnspiel" "Einsendeschluss" Fachzeitschrift Verband',
  '"Gewinnspiel" "Einsendeschluss" Augsburg Verein Stadtteil',
  '"verlosen" "Teilnahmeschluss" Blog Buchhandlung',
  '"Gewinnspiel" "Teilnahmeschluss" kleiner Onlineshop Kreativ',
  '"Gewinnspiel" "Einsendeschluss" regional Museum Kultur',
  '"wir verlosen" "Teilnahmeschluss" lokale Zeitung Schwaben',
  '"Gewinnspiel" "Einsendeschluss" Haushaltsgeräte Fachhandel',
  '"Verlosung" "Teilnahmeschluss" Familienmagazin']
 out=[]; seen=set(); checked=0; rejected=0
 offset=(now.day*3+now.hour//8)*3 % len(queries)
 months=("Januar","Februar","März","April","Mai","Juni","Juli","August","September","Oktober","November","Dezember")
 for query in ([targeted+' "Gewinnspiel" "Teilnahmeschluss"',targeted+' "wir verlosen" "Einsendeschluss"'] if targeted else (queries+queries)[offset:offset+3]):
  if budget["used"]>=900: break
  budget["used"]+=1
  try:
   payload=json.dumps({"query":query if targeted else query+" "+months[now.month-1]+" "+str(now.year),"search_depth":"basic","max_results":15,"include_answer":False,"include_raw_content":False,"exclude_domains":list(NICHE_BLOCKED)}).encode()
   req=urllib.request.Request("https://api.tavily.com/search",data=payload,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
   with urllib.request.urlopen(req,timeout=20) as response: data=json.load(response)
   query_checked=0
   for result in data.get("results",[]):
    u=result.get("url","")
    if not niche_url(u) or u in seen: continue
    seen.add(u)
    title=result.get("title","").strip(); body=result.get("content","")
    if not title or warning_title(title) or terms_link(u) or re.search(r"seite\s+\d+|gewinnspielübersicht|alle gewinnspiele|gewinnspielportal",title,re.I): continue
    if not re.search(r"gewinnspiel|verlos|zu gewinnen",title+" "+body,re.I): continue
    if checked>=18 or query_checked>=6: continue
    checked+=1; query_checked+=1
    try:
     robot=urllib.robotparser.RobotFileParser()
     robot.set_url(urllib.parse.urljoin(u,"/robots.txt"))
     try: robot.parse(get(robot.url).splitlines())
     except urllib.error.HTTPError as e:
      if e.code!=404: raise
      robot.allow_all=True
     if not robot.can_fetch(AGENT,u): continue
     html=get(u); p=AnswerPage(); p.feed(html); body=" ".join(" ".join(p.parts).split())
     if page_participation(html,u,require_evidence=True):
      rejected+=1; continue
    except Exception as e:
     print("Niche page unavailable:",type(e).__name__); continue
    end=explicit_deadline(body,now)
    email_info=extract_email_participation(html,u)
    if not end or end<now.date() or not (email_info or re.search(r"teilnehmen|mitmachen|einsenden|teilnahmeformular|einsendung",body,re.I)):
     rejected+=1; continue
    if re.search(r"kaufbeleg hochladen|(?<!keine )(?<!ohne )kaufpflicht|kostenpflichtige teilnahme|nur für (?:österreich|die schweiz)",body,re.I): continue
    if targeted:
     terms=[w for w in re.findall(r"[\w-]+",targeted.lower()) if len(w)>1]
     if not terms or not all(w in (title+" "+body).lower() for w in terms):continue
    page=ParticipationPage();page.feed(html)
    heading=next((h for h in page.headings if 8<=len(h)<=250 and re.search(r"gewinnspiel|verlos|gewinnen",h,re.I) and not warning_title(h)),None)
    if heading:title=heading
    ident="niche-"+hashlib.sha256(u.encode()).hexdigest()[:20]
    x=dict(id=ident,title=title,url=u,directUrl=u,end=end.isoformat(),daily=False,source="Tavily Nischenrecherche",needsReview=True,review="Originalseite geprüft; Teilnahmebedingungen noch nicht vollständig bestätigt")
    update_embedded_form(x,html,u)
    update_email_participation(x,html,u)
    facts=participation_facts(html,u,now)
    if facts:x["qualityFacts"]=facts
    if targeted:x["targetedQuery"]=targeted
    out.append(x)
  except Exception as e:
   health["Tavily"]="Suchfehler: "+type(e).__name__
   break
 health.setdefault("Tavily",str(len(out))+" Kandidaten; "+str(checked)+" Originalseiten geprüft; "+str(rejected)+" ohne eindeutige Frist/Teilnahme; "+str(budget["used"])+" Suchversuche im Monat")
 return out

def merge_candidates(existing, incoming):
 # Preserve legacy entries without IDs; never discard an entire source for one missing ID.
 merged={}
 for i,x in enumerate(existing+incoming):
  key=x.get("id") or ("legacy",x.get("url") or "",x.get("title") or "",x.get("end") or "")
  merged[key]=x
 return list(merged.values())

def source_statistics(items):
 # Derive the counter keys from the same mapping used to count them.
 # A new metric must never break publication of the collected contests.
 counters=(("review","needsReview"),("direct","directUrl"),("redirect","redirectUrl"),("answers","answer"),("verified","originalVerified"))
 stats={}
 for x in items:
  key=x.get("source") or "unknown"
  row=stats.setdefault(key,dict.fromkeys(("active",*(field for field,_ in counters)),0))
  row["active"]+=1
  for field,flag in counters:
   row[field]+=int(bool(x.get(flag)))
 return stats

def targeted_research(path,old,now,query):
 query=" ".join(query.split())
 if not 2<=len(query)<=100 or not re.fullmatch(r"[\wäöüÄÖÜß .+&'\-]+",query,re.UNICODE):
  raise ValueError("Bitte einen Produktnamen (2–100 Zeichen), keine URLs oder persönlichen Daten eingeben")
 health={}
 hits=niche_search(now,old,health,query)
 hits=[x for x in hits if (not seasonal(x) or advent_active(now)) and not warning_title(x.get("title"))]
 blocks=current_participation_blocks(old,now)
 hits=filter_participation(hits,blocks,now)
 # Refresh only the added contests; never discard the existing inventory on a
 # targeted search. The normal hourly run remains responsible for expiry.
 before={x.get("id") for x in old["items"]}
 merged=merge_candidates(old["items"],hits)
 new=len({x.get("id") for x in hits}-before)
 old.update(items=merged,updated=now.isoformat(),sourceStats=source_statistics(merged),newCount=new,
            targetedSearch={"query":query,"updated":now.isoformat(),"found":len(hits),"new":new,"ids":[x["id"] for x in hits],"status":health.get("Tavily","Keine Suchanfrage ausgeführt")})
 tmp=path.with_suffix(".tmp")
 tmp.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding="utf-8")
 tmp.replace(path)
 print("Targeted search:",len(hits),"verified candidates;",new,"new")

if __name__=="__main__":
 import time,os
 started=time.monotonic()
 now=datetime.datetime.now(ZoneInfo("Europe/Berlin"))
 path=Path("giveaways.json"); old=json.loads(path.read_text(encoding="utf-8"))
 query=os.environ.get("WINRADAR_SEARCH_QUERY","").strip()
 if query:
  targeted_research(path,old,now,query)
  raise SystemExit(0)
 manual=[sanitize_twelve(dict(x)) for x in old["items"] if not x.get("id","").startswith("gsc-")]
 previous=[x for x in old["items"] if x.get("id","").startswith("gsc-")]
 items=[]; health={}
 try:
  robots=urllib.robotparser.RobotFileParser(); robots.set_url(urllib.parse.urljoin(SOURCE,"/robots.txt")); robots.parse(get(robots.url).splitlines())
  for source in (SOURCE,urllib.parse.urljoin(SOURCE,"/gewinnspiele/")):
   try:
    if not robots.can_fetch(AGENT,source):
     health[source]="robots_denied"; continue
    found=parse(get(source),now)
    health[source]="ok" if found else "empty"
    items.extend(found)
   except Exception as e: health[source]=type(e).__name__
  items=list({x["id"]:x for x in items}.values())
  if items:
   try: enrich(items,robots,now)
   except Exception as e: health["mainEnrichment"]=type(e).__name__
 except Exception as e: health["mainSource"]=type(e).__name__
 if not items or any(v!="ok" for v in health.values()):
  fresh={x["id"]:x for x in items}
  items=list({**{x["id"]:dict(x,needsReview=True,review="Quelle vorübergehend nicht vollständig geprüft") for x in previous},**fresh}.values())
 print("Main source health:",health)
 try:
  extra=twelve(now)
  if extra: manual=merge_candidates(manual,extra)
 except Exception as e:
  health["12Gewinn"]=type(e).__name__
  print("12Gewinn source unavailable:",type(e).__name__,str(e))
 try: enrich_twelve(manual,now,old["items"])
 except Exception as e: print("Detail enrichment unavailable:",type(e).__name__)
 try:
  advent=advent_table(now) if advent_active(now) else []
  if advent: manual=[x for x in manual if not x.get("id","").startswith("gad-")]+advent
 except Exception as e: print("Advent table unavailable:",type(e).__name__,str(e))
 try:
  directory_items=directory(now)
  if directory_items: manual=[x for x in manual if not x.get("id","").startswith("gsv-")]+directory_items
 except Exception as e: print("Directory unavailable:",type(e).__name__,str(e))
 try:
  candidates=[]
  domains=old.get("candidateSources",{})
  # Rotate a bounded set of public organizer domains, never guess contest entries.
  import ipaddress
  for origin in sorted(domains):
   try:
    q=urllib.parse.urlsplit(origin)
    host=q.hostname or ""
    if q.scheme!="https" or q.username or q.password or q.port not in (None,443) or not re.fullmatch(r"[a-z0-9.-]+\.(?:de|at|ch|com|org|net)",host): continue
    if re.search(r"(^|\.)(localhost|local|internal)$",host): continue
    candidates.append((origin+"/",host,r"^/.*(?:gewinnspiel|verlosung|adventskalender)[^/]*"))
   except ValueError: continue
  history=old.get("sourcePerformance",{})
  def priority(candidate):
   p=history.get(candidate[0],{})
   try: age=(now-datetime.datetime.fromisoformat(p["last"])).total_seconds()/3600
   except (KeyError,ValueError,TypeError): return 1000000
   interval=6 if p.get("new",0)>0 else min(48,6*max(1,p.get("emptyStreak",1)))
   return age/interval
  selected=tuple(sorted(candidates,key=priority,reverse=True)[:2])
  originals=original_sources(now,selected)
  manual=merge_candidates(manual,originals)
 except Exception as e:
  health["originalSources"]=type(e).__name__
  print("Original sources unavailable:",type(e).__name__,str(e))
 try:
  extras=more_directories(now)
  manual=merge_candidates(manual,extras)
  enrich_extra(manual,old["items"],now)
 except Exception as e:
  health["extraDirectories"]=type(e).__name__
  print("Extra directories unavailable:",type(e).__name__,str(e))
 try: manual=merge_candidates(manual,niche_search(now,old,health))
 except Exception as e: health["Tavily"]=type(e).__name__
 manual=[x for x in manual if not x.get("id","").startswith("niche-") or niche_url(x.get("url",""))]
 manual=[x for x in manual if not x.get("excluded") and (not x.get("id","").startswith("orig-") or x.get("end","")>=now.date().isoformat())]
 verified_link_repairs(manual+items)
 combined=[x for x in manual+items if (not x.get("end") or x["end"]>=now.date().isoformat()) and not warning_title(x.get("title")) and (advent_active(now) or not seasonal(x))]
 participation_blocks=current_participation_blocks(old,now)
 before_participation=len(combined)
 combined=filter_participation(combined,participation_blocks,now)
 rejected_participation=before_participation-len(combined)
 for x in combined:
  if x.get("instagram") or re.search(r"instagram", " ".join(str(x.get(k,"")) for k in ("title","url","directUrl")),re.I):
   x.update(instagram=True,needsReview=True)
 combined=[x for x in combined if not x.get("instagram") or x.get("end")]
 last_verify=old.get("lastVerification","")
 try:
  due=not last_verify or (now-datetime.datetime.fromisoformat(last_verify)).total_seconds()>=21600
 except (ValueError,TypeError): due=True
 try:
  if due:
   verify_originals(combined,old["items"],now)
   last_verify=now.isoformat()
  else:
   prior={x.get("id"):x for x in old["items"]}
   for x in combined:
    prev=prior.get(x.get("id"),{})
    carry_embedded_form(x,prev)
    if (x.get("directUrl") or x.get("url"))==(prev.get("directUrl") or prev.get("url")):
     for k in ("qualityFacts","originalChecked","originalReview","originalVerified","participationSchema","participationIssue","emailParticipation","emailSchema"):
      if k in prev: x[k]=prev[k]
     if prev.get("originalVerified"): x["needsReview"]=False
 except Exception as e: health["originalVerification"]=type(e).__name__
 try: daily_details(combined,old["items"],now)
 except Exception as e:
  health["dailyDetails"]=type(e).__name__
  for x in combined:
   if is_calendar(x) and x.get("dailyDate")!=now.date().isoformat():
    for k in ("answer","answerSource","answerKind","question","dailyPrize","dailyDate"): x.pop(k,None)
 before_participation=len(combined)
 combined=filter_participation(combined,participation_blocks,now)
 rejected_participation+=before_participation-len(combined)
 rejected_quality=sum(bool(x.get("qualityRejected")) for x in combined)
 combined=[x for x in combined if not x.get("qualityRejected") and (not x.get("end") or x["end"]>=now.date().isoformat())]
 for x in combined:
  if x.get("brokenDirectUrl")==x.get("directUrl") and x.get("brokenDirectUrl"):
   if x.get("url")==x["brokenDirectUrl"]: x["qualityRejected"]="Originalseite nicht mehr vorhanden"
   else: x.pop("directUrl",None)
 combined=[x for x in combined if not x.get("qualityRejected")]
 health["qualityControl"]=str(rejected_quality)+" bestätigte abgelaufene Treffer entfernt; "+str(rejected_participation)+" ungeeignete Teilnahmeziele entfernt; Original-Links auf 404/410 geprüft"
 # Discover candidate organizer domains from already extracted original links.
 discovered={}
 for x in combined:
  u=x.get("directUrl","")
  try:
   q=urllib.parse.urlsplit(u)
   if q.scheme!="https" or not q.hostname or q.username or q.password: continue
   if re.search(r"instagram|facebook|tiktok|google|gewinnspielchecker|12gewinn|gewinnhai|gleam|typeform|linktr",q.hostname,re.I): continue
   origin=q.scheme+"://"+q.netloc
   discovered[origin]=discovered.get(origin,0)+1
  except ValueError: continue
 health["candidateSources"]=str(len(discovered))+" mögliche Veranstalterdomains"
 # Flag malformed destinations; never invent missing metadata or remove uncertain contests.
 for x in combined:
  for field in ("url","directUrl"):
   if not x.get(field): continue
   try:
    q=urllib.parse.urlsplit(x[field])
    valid=q.scheme in ("http","https") and bool(q.hostname) and not q.username and not q.password
   except ValueError: valid=False
   if not valid:
    x["needsReview"]=True
    x["review"]="Ungültiger Link; Teilnahme prüfen"
    if field=="directUrl": x.pop(field,None)
  if x.get("originalReview")=="Originalseite derzeit nicht erreichbar oder nicht prüfbar":
   x["needsReview"]=True
  if not x.get("end"):
   x["needsReview"]=True
   x["review"]="Teilnahmefrist nicht bestätigt"
 old_ids={x.get("id") for x in old["items"]}
 new_count=len({x.get("id") for x in combined}-old_ids)
 performance=dict(old.get("sourcePerformance",{}))
 for source,metric in SOURCE_RUN.items():
  p=performance.get(source,{})
  n=len({x.get("id") for x in combined if x.get("source")==source}-old_ids)
  performance[source]={"last":now.isoformat(),"new":n,"emptyStreak":0 if n else min(20,p.get("emptyStreak",0)+1),"totalNew":p.get("totalNew",0)+n,"status":metric.get("status")}
 history=[v for v in old.get("researchHistory",[]) if v.get("updated","") >= (now-datetime.timedelta(days=7)).isoformat()]
 history.append({"updated":now.isoformat(),"total":len(combined),"newCount":new_count,"durationSeconds":round(time.monotonic()-started,1)})
 print("Published active candidates:",len(combined))
 stats=source_statistics(combined)
 print("Source statistics:",json.dumps({"inventory":stats,"originalScan":SOURCE_RUN},ensure_ascii=False))
 if not combined: raise RuntimeError("Empty feed; previous file retained")
 tmp=path.with_suffix(".tmp")
 tmp.write_text(json.dumps({"updated":now.isoformat(),"items":combined,"sourceStats":stats,"originalScan":SOURCE_RUN,"health":health,"lastVerification":last_verify,"durationSeconds":round(time.monotonic()-started,1),"newCount":new_count,"candidateSources":dict(sorted(discovered.items(),key=lambda kv:-kv[1])[:100]),"sourcePerformance":performance,"researchHistory":history[-200:],"nicheBudget":old.get("nicheBudget",{}),"participationBlocks":participation_blocks,"targetedSearch":old.get("targetedSearch",{})},ensure_ascii=False,indent=2),encoding="utf-8")
 tmp.replace(path)

