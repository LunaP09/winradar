const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'..','index.html'),'utf8');
const core=source.slice(source.indexOf('let readCache=null;'),source.indexOf('function celebrate()'));
const quality=source.slice(source.indexOf('const advent='),source.indexOf('function deadlineText'));
const titles=source.slice(source.indexOf('/* URL slugs are only'),source.indexOf('function chanceScore'));
function instance(seed={}){
 const storage=new Map(Object.entries(seed).map(([k,v])=>[k,JSON.stringify(v)]));
 const sandbox={localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},URL,Intl,performance,setTimeout,queueMicrotask,document:{querySelector:()=>null}};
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
 assert.ok(source.includes("a.querySelector('a.participation-link')"));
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
 assert.ok(source.includes("discoveryFilter==='direct'&&!!directDestination(x)"));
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
