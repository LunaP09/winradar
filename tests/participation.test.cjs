const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'..','index.html'),'utf8');
const core=source.slice(source.indexOf('let readCache=null;'),source.indexOf('function celebrate()'));
const quality=source.slice(source.indexOf('const advent='),source.indexOf('function deadlineText'));
const titles=source.slice(source.indexOf('/* URL slugs are only'),source.indexOf('function chanceScore'));
function instance(seed={},fixedDate){
 const storage=new Map(Object.entries(seed).map(([k,v])=>[k,JSON.stringify(v)]));
 const sandbox={...(fixedDate?{Date:class extends Date {constructor(...a){super(...(a.length?a:[fixedDate]))}static now(){return new Date(fixedDate).getTime()}}}:{}),localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},URL,Intl,performance,setTimeout,queueMicrotask,document:{querySelector:()=>null}};
 vm.createContext(sandbox);vm.runInContext(core+'\n'+quality+'\n'+titles,sandbox);return code=>vm.runInContext(code,sandbox);
}
test('legacy Lingener Sterntaler portal entry stays excluded even without direct link',()=>{
 const run=instance();
 assert.equal(run("participationUrl({id:'12g-68832',url:'https://12gewinn.de/gewinnspiel/68832'})"),'');
 assert.equal(run("participationUrl({title:'Lingener Sterntaler 2026',end:'2026-12-30',url:'https://example.com/contest'})"),'');
 assert.equal(run("participationUrl({title:'Lingener Sterntaler 2027',end:'2027-12-30',url:'https://example.com/contest'})"),'https://example.com/contest');
});
test('terms URL cannot silently fall back to a portal',()=>{
 const run=instance();
 assert.equal(run("participationUrl({id:'12g-42',url:'https://12gewinn.de/gewinnspiel/42',directUrl:'https://organizer.de/teilnahme%62edingungen'})"),'');
 assert.equal(run("participationUrl({url:'https://organizer.de/teilnahme-bedingungen'})"),'');
 assert.equal(run("participationUrl({url:'https://organizer.de/gewinnspiel',directUrl:'https://organizer.de/formular'})"),'https://organizer.de/formular');
});
test('server blocks stop archived links without changing user marks',()=>{
 const archived={id:'a',title:'Gewinnspiel',url:'https://organizer.de/contest',end:'2099-12-31'};
 const run=instance({'wr.archive':[archived],'wr.states':{a:'saved'},'wr.participationBlocks':{[archived.url]:{reason:'Redirect'}}});
 assert.equal(run('status(all()[0])'),'saved');
 assert.equal(run('participationUrl(all()[0])'),'');
 assert.equal(run('available(all()[0])'),false);
});
test('merging duplicate records does not borrow a legal link',()=>{
 const valid={id:'a',title:'Gewinnspiel',url:'https://organizer.de/contest',end:'2099-12-31'};
 const invalid={...valid,id:'b',url:'https://12gewinn.de/gewinnspiel/42',directUrl:valid.url,participationIssue:'Redirect'};
 const run=instance({'wr.archive':[valid,invalid],'wr.states':{b:'hidden'}});
 assert.equal(run('all().length'),1);assert.equal(run('status(all()[0])'),'hidden');assert.equal(run('participationUrl(all()[0])'),valid.url);
});
test('session dock selects the participation link, not an answer source',()=>{
 assert.ok(source.includes("a.querySelector('.participation-link')"));
 assert.ok(source.includes('class="participation-link"'));
});
test('trusted direct link wins without inventing trusted prize metadata',()=>{
 const run=instance();
 assert.equal(run("participationUrl({id:'12g-70850',url:'https://12gewinn.de/gewinnspiel/70850',directUrl:'https://scm-shop.de/contest',directLinkSchema:2})"),'https://scm-shop.de/contest');
 assert.equal(run("participationLabel({id:'12g-70850',url:'https://12gewinn.de/gewinnspiel/70850',directUrl:'https://scm-shop.de/contest',directLinkSchema:2})"),'Direkt zum Gewinnspiel ↗');
 assert.equal(run("participationUrl({id:'12g-70850',url:'https://12gewinn.de/gewinnspiel/70850',directUrl:'https://scm-shop.de/contest'})"),'https://12gewinn.de/gewinnspiel/70850');
});
test('observed matching redirect only, no guessed gateway or known bad destinations',()=>{
 const run=instance();
 const entry="{id:'gsc-7130',url:'https://gewinnspielchecker.de/gewinnspiel/salomon-7130/',redirectUrl:'https://gewinnspielchecker.de/go/7130/'}";
 assert.equal(run('participationUrl('+entry+')'),'https://gewinnspielchecker.de/go/7130/');
 assert.equal(run('participationRank('+entry+')'),1);
 assert.equal(run("participationUrl({..."+entry+",redirectUrl:'https://gewinnspielchecker.de/go/42/'})"),'https://gewinnspielchecker.de/gewinnspiel/salomon-7130/');
 assert.equal(run("participationUrl({..."+entry+",participationIssue:'Teilnahmebedingungen'})"),'');
 assert.equal(run("participationUrl({..."+entry+",directUrl:'https://organizer.example/form'})"),'https://organizer.example/form');
});
test('direct-only filter and one-tap session preference are present',()=>{
 assert.ok(source.includes("filter==='direct'&&!!(directDestination(x)||mailInfo(x))"));
 assert.ok(source.includes('participationRank(b.x)-participationRank(a.x)'));
});
test('legacy contaminated metadata is hidden without changing marks or direct links',()=>{
 const old={id:'12g-72721',title:'Gewinnspiel · sôltē Studios',url:'https://12gewinn.de/gewinnspiel/72721-solte-studios',directUrl:'https://soltestudios.de/pages/gewinnspiel',end:'2099-12-31',organizer:'Krombacher',prize:'Schlitten',prizeValue:'7.500 €',detailSchema:8};
 const run=instance({'wr.archive':[old],'wr.states':{[old.id]:'hidden'}});
 assert.equal(run('all()[0].organizer'),undefined);
 assert.equal(run('all()[0].prize'),undefined);
 assert.equal(run('all()[0].prizeValue'),undefined);
 assert.equal(run('status(all()[0])'),'hidden');
 assert.equal(run('participationUrl(all()[0])'),old.directUrl);
 assert.equal(run("cleanContestMetadata({...all()[0],metadataSchema:1,prize:'Hochzeitslocation'}).prize"),'Hochzeitslocation');
});

test('temporary URL-derived titles have German casing and preserve brand spelling',()=>{
 const run=instance();
 const entry={id:'12g-72657',title:'Gewinnspiel · SplashGames ohne Newsletter/Social',url:'https://12gewinn.de/gewinnspiel/72657-splashgames-weihnachtsgewinnspiel-lego-strandhaus-und-disney-preise-gewinnen',detailSchema:8};
 assert.equal(run('displayTitle('+JSON.stringify(entry)+')'),'SplashGames Weihnachtsgewinnspiel: LEGO-Strandhaus und Disney-Preise gewinnen');
 assert.equal(run("readableSlugTitle('rossmann-gewinnspiel-ps5-slim-mit-gta-6-gewinnen','Gewinnspiel · Rossmann nur mit Anmeldung')"),'Rossmann Gewinnspiel: PS5 Slim mit GTA 6 gewinnen');
 assert.equal(run("readableSlugTitle('myself-gewinnspiel-dm-gutscheine-und-perlweiss-pakete-gewinnen','Gewinnspiel · MySelf ohne Newsletter/Social')"),'MySelf Gewinnspiel: DM-Gutscheine und Perlweiss Pakete gewinnen');
 assert.equal(run("displayTitle({id:'12g-1',title:'sôltē Studios – Hochzeitslocation gewinnen',metadataSchema:1})"),'sôltē Studios – Hochzeitslocation gewinnen');
 assert.equal(run("displayTitle({id:'12g-1',title:'Gewinnspiel',url:'https://12gewinn.de/gewinnspiel/1-%E0%A4%A'})"),'Gewinnspiel');
});

test('email draft uses verified original instructions and escapes mail headers and body',()=>{
 const run=instance({},'2026-12-26T12:00:00Z');
 const x={id:'gsc-6413',url:'https://gewinnspielchecker.de/gewinnspiel/koro-festive-season-box-6413/',end:'2027-01-10'};
 // Fix the clock so this regression remains testable after the real contest expires.
 const v=JSON.stringify(x);
 assert.equal(run('mailInfo('+v+').subject'),'Verlosung Koro Festive-Season-Geschenkbox');
 assert.equal(run('mailInfo('+v+').to'),'geniesserinnen@genussmaenner.de');
 assert.ok(run('participationActionHtml('+v+',0,"open")').includes('✉ Per E-Mail teilnehmen'));
 assert.equal(run('participationRank('+v+')'),2);
 assert.equal(run('mailInfo({...'+v+',directUrl:"https://other.example/contest"})'),null);
 assert.equal(run('mailInfo({...'+v+',end:"2027-01-11"})'),null);
 const href=run('mailtoFor("prize@example.org","Gewinn & Grüße","Hallo\\nViele Grüße")');
 const u=new URL(href);
 assert.equal(u.pathname,'prize@example.org');
 assert.equal(u.searchParams.get('subject'),'Gewinn & Grüße');
 assert.equal(u.searchParams.get('body'),'Hallo\r\nViele Grüße');
 assert.equal(run('mailtoFor("prize@example.org","Test\\r\\nBcc: other@example.org","Hallo")'),'');
 assert.equal(instance({},'2027-01-11T12:00:00Z')('mailInfo('+v+')'),null);
});
test('mail metadata is accepted only from the same verified destination',()=>{
 const run=instance();
 const x={id:'other',url:'https://organizer.example/contest',end:'2099-12-31',emailParticipation:{to:'prize@example.org',subject:'Exakter Betreff',source:'https://organizer.example/contest'}};
 assert.equal(run('mailInfo('+JSON.stringify(x)+').subject'),'Exakter Betreff');
 x.emailParticipation.source='https://different.example/contest';
 assert.equal(run('mailInfo('+JSON.stringify(x)+')'),null);
 assert.ok(run('manualMailActionHtml('+JSON.stringify(x)+',0,"open")').includes('E-Mail vorbereiten'));
 assert.ok(!run('manualMailActionHtml('+JSON.stringify(x)+',0,"done")').includes('E-Mail vorbereiten'));
});
test('paste explicit instructions, never guess a subject or choose between addresses',()=>{
 const run=instance();
 const hint='Schreib uns eine E-Mail an geniesserinnen@genussmaenner.de mit den Betreff “Verlosung Koro Festive-Season-Geschenkbox”.';
 const got=run('parseMailHint('+JSON.stringify(hint)+')');
 assert.equal(got.to,'geniesserinnen@genussmaenner.de');assert.equal(got.subject,'Verlosung Koro Festive-Season-Geschenkbox');
 const uncertain=run('parseMailHint("Gewinnspiel: a@example.org oder b@example.org")');
 assert.equal(uncertain.to,'');assert.equal(uncertain.subject,'');assert.equal(uncertain.ambiguous,true);
});

test('overview stays quiet, with secondary helpers inside one card disclosure',()=>{
 assert.ok(!source.includes('Teilnehmerzahl unbekannt'));
 assert.ok(source.includes('Filter & Sortierung'));
 assert.ok(source.includes('Details & weitere Aktionen'));
 const helper=source.slice(source.indexOf('function cardMoreHtml'),source.indexOf('function renderWishes'));
 for(const action of ['data-note','data-block','data-blockword','data-defer','data-report','data-s="duplicate"','cardExtras','manualMailActionHtml','featureCardHtml'])assert.ok(helper.includes(action),action);
 const r=source.slice(source.indexOf('function render(){'),source.indexOf('const themeMedia'));
 assert.ok(r.includes("participationActionHtml(x,i,target)+'<div class=\"actions\">"));
 assert.ok(r.includes("cardMoreHtml(x,i,target)"));
 assert.ok(!r.includes('data-tab="Instagram" class='));
});
test('value/effort uses an explicit valid value only, and keeps unknown last',()=>{
 const run=instance();
 assert.ok(run("valueEffort({prizeValue:'7.500 €'})")>run("valueEffort({prizeValue:'120 €'})"));
 assert.equal(run("valueEffort({id:'12g-1',prizeValue:'7.500 €'})"),-1);
 assert.equal(run("valueEffort({prizeValue:'bis zu 100 €'})"),-1);
 assert.equal(run("valueEffort({})"),-1);
});

test('embedded Burda form wins but the article remains the stable destination',()=>{
 const run=instance({},'2026-12-27T12:00:00Z');
 const article='https://www.freundin.de/lifestyle/gewinnspiele/perwoll-renew-7-mydays-gutschein-gewinnen';
 const form='https://cdn.leadgen.burda.com/campaign/5628/5628_plain.html';
 const x={url:article,end:'2027-01-07'};
 assert.equal(run('participationUrl('+JSON.stringify(x)+')'),form);
 assert.equal(run('directDestination('+JSON.stringify(x)+')'),article);
 const html=run('participationActionHtml('+JSON.stringify(x)+',0,"open")');
 assert.ok(html.includes(form)&&html.includes(article)&&html.includes('Originalartikel öffnen'));
 const y={url:'https://www.elle.de/gewinnspiel',embeddedForm:{source:'https://www.elle.de/gewinnspiel',url:'https://cdn.leadgen.burda.com/campaign/77/77_plain.html'}};
 assert.equal(run('participationUrl('+JSON.stringify(y)+')'),y.embeddedForm.url);
 y.embeddedForm.source=article;assert.equal(run('participationUrl('+JSON.stringify(y)+')'),y.url);
 y.embeddedForm.source=y.url;y.embeddedForm.url='https://cdn.leadgen.burda.com.evil.example/campaign/77/77_plain.html';assert.equal(run('participationUrl('+JSON.stringify(y)+')'),y.url);
});
test('FUNKE matches platform URLs, compound name, duplicate evidence, and alternate URLs but not unrelated words',()=>{
 const run=instance({'wr.blockedWords':['funke','rote schuhe']});
 for(const x of [{organizer:'MySelf',directUrl:'https://www.funke.fun/gewinnspiele/myself/detail-20'},{title:'FUNKEMEDIENGRUPPE Gewinnspiel'},{organizer:'LandIDEE',qualityFacts:{source:'https://funke.fun/test'}},{title:'Test',blockEvidence:['FUNKE FUN']},{title:'Rote-Schuhe gewinnen'}])assert.equal(run('blocked('+JSON.stringify(x)+')'),true);
 assert.equal(run("blocked({title:'Funkelnde Sterne gewinnen'})"),false);
 assert.equal(run("blocked({title:'Andere Redaktion',url:'https://example.com/contest'})"),false);
 const x={url:'https://example.com/test',redirectUrl:'https://www.funke.fun/contest'};
 const domain=instance({'wr.blockedProviders':{'funke.fun':true}});
 assert.equal(domain('blocked('+JSON.stringify(x)+')'),true);
});
test('FUNKE default applies once and preserves existing custom words and later opt-out',async()=>{
 const run=instance({'wr.blockedWords':['bild']});
 await run('configureFunkeBlock()');
 assert.equal(run("read('wr.blockedWords',[]).join(',')"),'bild,funke');
 run("save('wr.blockedWords',['bild'])");
 await run('configureFunkeBlock()');
 assert.equal(run("read('wr.blockedWords',[]).join(',')"),'bild');
});

test('unresolved 12Gewinn links are held out of participation by default',()=>{
 const x={id:'12g-55',url:'https://12gewinn.de/gewinnspiel/55-test',end:'2099-12-31'};
 const run=instance();const v=JSON.stringify(x);
 assert.equal(run('available('+v+')'),false);
 assert.ok(run('participationActionHtml('+v+',0,"open")').includes('Direktlink wird gesucht'));
 assert.equal(run("available({..."+v+",directUrl:'https://organizer.example/contest',directLinkSchema:2})"),true);
 const opt=instance({'wr.discoveryPrefs':{allowTwelvePortal:true}});
 assert.equal(opt('available('+v+')'),true);
 assert.equal(run("available({url:'https://gewinnspielchecker.de/gewinnspiel/test-1/',end:'2099-12-31'})"),true);
});
