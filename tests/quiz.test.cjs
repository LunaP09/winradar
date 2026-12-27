const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
let chromium;
try { chromium=require('playwright').chromium; } catch {}
const extract=fs.readFileSync(path.join(__dirname,'..','quiz-extract.js'),'utf8');
const overlay=fs.readFileSync(path.join(__dirname,'..','quiz-overlay.js'),'utf8');
const browserPath=process.env.CHROMIUM_PATH||chromium?.executablePath();
const canRunBrowser=!!(chromium&&browserPath&&fs.existsSync(browserPath));
test('both Safari scripts parse; overlay uses a Base64 insertion point and exact quiz token',()=>{
 assert.doesNotThrow(()=>new (require('node:vm').Script)(extract));
 assert.doesNotThrow(()=>new (require('node:vm').Script)(overlay));
 assert.ok(overlay.includes('HIER_BASE64_VARIABLE_EINFUEGEN'));
 assert.ok(overlay.includes('output.token !== state.nonce'));
 assert.ok(extract.includes("credentials:'omit'"));
});
test('Base64 magic variable can contain wrapped lines without causing a script syntax error',()=>{
 const raw=Buffer.from(JSON.stringify({token:'test',answers:[{id:'q1',choice:1,reason:'Grün – '.repeat(40)}]})).toString('base64');
 const wrapped=raw.match(/.{1,76}/g).join('\r\n');
 const expanded=overlay.replace('HIER_BASE64_VARIABLE_EINFUEGEN',wrapped);
 assert.doesNotThrow(()=>new (require('node:vm').Script)(expanded));
 const value=expanded.match(/const BASE64 = `([\s\S]*?)`;/)[1];
 assert.equal(value.replace(/\s/g,''),raw);
});
test('shortcut payload decodes without Web APIs, including UTF-16 and JSON wrappers',()=>{
 const vm=require('node:vm');
 const helpers=overlay.slice(overlay.indexOf('  function decodeResponse('),overlay.indexOf('  try {\n    try{state='));
 const answer={token:'test-token',answers:[{id:'q1',choice:3,confidence:'unsicher',reason:'Grün – weiß, Größe 🏡'}]};
 const json=JSON.stringify(answer);
 const variants=[
   Buffer.from(json,'utf8').toString('base64'),
   Buffer.from('\ufeff'+json,'utf8').toString('base64'),
   Buffer.from('\ufeff'+json,'utf16le').toString('base64'),
   Buffer.from('\ufeff'+json,'utf16le').swap16().toString('base64'),
   Buffer.from(json,'utf16le').toString('base64'),
   Buffer.from('\x60\x60\x60json\n'+json+'\n\x60\x60\x60').toString('base64'),
   Buffer.from(JSON.stringify(json)).toString('base64'),
   Buffer.from('Antwort:\n'+json+'\nFertig.').toString('base64'),
   Buffer.from(json).toString('base64url'),
   Buffer.from(json).toString('base64').match(/.{1,76}/g).join('\r\n')
 ];
 for(const input of variants){
   const actual=vm.runInNewContext(helpers+'\nparseResponse(decodeResponse(input))',{input});
   assert.equal(JSON.stringify(actual),json);
 }
 assert.throws(()=>vm.runInNewContext(helpers+'\nparseResponse(decodeResponse(input))',{input:'HIER_BASE64_VARIABLE_EINFUEGEN'}),/Q1:/);
 assert.throws(()=>vm.runInNewContext(helpers+'\nparseResponse(decodeResponse(input))',{input:'not base64!'}),/Q2:/);
 assert.throws(()=>vm.runInNewContext(helpers+'\nparseResponse(decodeResponse(input))',{input:Buffer.from('{"token":').toString('base64')}),/Q4:/);
});
test('compact model answer survives plain text, HTML/RTF wrappers, and UTF-16',()=>{
 const vm=require('node:vm');
 const helpers=overlay.slice(overlay.indexOf('  function decodeResponse('),overlay.indexOf('  try {\n    try{state='));
 const nonce='my4dahhhq50mm5k',packet='WRQ1:'+nonce+':q1=3U,q2=2H,q3=0U:END';
 const expected={token:nonce,answers:[{id:'q1',choice:3,confidence:'unsicher'},{id:'q2',choice:2,confidence:'hoch'},{id:'q3',choice:null,confidence:'unsicher'}]};
 const run=(text,encoding='utf8')=>vm.runInNewContext(helpers+'\nparseResponse(decodeResponse(input),nonce)',{input:Buffer.from(text,encoding).toString('base64'),nonce});
 for(const value of [packet,'\x60\x60\x60\n'+packet+'\n\x60\x60\x60','<html><p>'+packet+'</p></html>','{\\rtf1\\ansi\\f0 '+packet+'\\par}',packet.replace(/,/g,',\n'),'\ufeff'+packet]){
   assert.equal(JSON.stringify(run(value)),JSON.stringify(expected));
 }
 assert.equal(JSON.stringify(run(packet,'utf16le')),JSON.stringify(expected));
 assert.throws(()=>run(packet.replace(nonce,'othernonce')),/Q5:/);
 assert.throws(()=>run(packet.replace(':END','')),/Q4:/);
 assert.throws(()=>run(packet+'\n'+packet.replace('q1=3U','q1=2U')),/Q4:/);
 assert.ok(extract.includes('WRQ1:'));
});
test('Homeplaza redirect evidence uses the explicit destination, not promotional links or tracking parameters',()=>{
 const vm=require('node:vm');
 const helpers=extract.slice(extract.indexOf('  function clueDestination('),extract.indexOf('  async function clue(q)'));
 const anchor=(href,label,parentText)=>({getAttribute:()=>href,textContent:label,parentElement:{textContent:parentText,parentElement:null}});
 const promo=anchor('https://www.example.org/angebot','Angebot entdecken','Angebot entdecken');
 const destination='https://www.schanz.de/de-DE/produkte/schraegrollladen/studio-star/?utm_source=tracking';
 const redirect=anchor(destination,destination,'Einen Augenblick bitte, Sie werden weitergeleitet. '+destination);
 const base='https://www.homeplaza.de/publish/viewfull.cfm?objectid=example';
 const run=(anchors,metas=[])=>vm.runInNewContext(helpers+'\nclueDestination(d,base)',{URL,base,normalize:s=>String(s||'').replace(/\s+/g,' ').trim(),d:{querySelectorAll:s=>s==='a[href]'?anchors:metas}});
 assert.equal(run([promo,redirect]),'https://www.schanz.de/de-DE/produkte/schraegrollladen/studio-star/');
 assert.equal(run([promo]),'');
 assert.equal(run([anchor('https://www.example.org/login','https://www.example.org/login','Weiterleitung')]),'');
 const refresh={getAttribute:n=>n==='http-equiv'?'refresh':'0; URL=https://www.example.org/garagen/reihengaragen?utm=abc'};
 assert.equal(run([promo],[refresh]),'https://www.example.org/garagen/reihengaragen');
});
test('standalone form accepts its immediately preceding question, but not unrelated or personal forms',()=>{
 const vm=require('node:vm');
 const helpers=extract.slice(extract.indexOf('  function onlyQuizGroup('),extract.indexOf('  const old = document.getElementById(STATE);'));
 const question='Wie kann man Audioinhalte über die wobie box abspielen?';
 const peers=[{}, {}, {}];
 const make=(tag,radios,personal=false)=>({
   matches:s=>s.split(',').includes(tag),
   contains:p=>radios.includes(p),
   querySelectorAll:()=>radios,
   querySelector:()=>personal?{}:null,
   previousElementSibling:null,parentElement:null
 });
 const p={matches:s=>s.split(',').includes('p'),querySelector:()=>null,textContent:question};
 const row=make('div',[peers[0]]),group=make('div',peers),form=make('form',peers),parent=make('div',peers);
 peers[0].parentElement=row;row.parentElement=group;group.parentElement=form;form.parentElement=parent;form.previousElementSibling=p;
 const run=()=>vm.runInNewContext(helpers+'\nfindBox(peers[0],peers)',{peers,questionText:()=>'',questionLike:s=>s.endsWith('?'),normalize:s=>String(s||'').trim()});
 assert.equal(run().box,parent);
 assert.equal(run().question,question);
 parent.querySelector=()=>({});assert.equal(run(),null);
 parent.querySelector=()=>null;parent.querySelectorAll=()=>[...peers,{}];assert.equal(run(),null);
 parent.querySelectorAll=()=>peers;form.previousElementSibling=null;assert.equal(run(),null);
});
test('Babyclub article context excludes the participation form, later content and unrelated hosts',()=>{
 const vm=require('node:vm');
 const helpers=extract.slice(extract.indexOf('  function publicArticleContext('),extract.indexOf('  const old = document.getElementById(STATE);'));
 const block=(text,hasForm=false,containsQuiz=false)=>({textContent:text,matches:()=>true,querySelector:()=>hasForm?{}:null,contains:()=>containsQuiz});
 const page={children:[block('Die App verbindet sich mit Spotify.'),block('PRIVATE_FORM',true),block('QUIZ',true,true),block('AFTER_QUIZ')]};
 const location={hostname:'www.babyclub.de',pathname:'/gewinnspiel/example.html'};
 const box={ownerDocument:{defaultView:{location}},closest:()=>page};
 const run=()=>vm.runInNewContext(helpers+'\npublicArticleContext(box)',{box,normalize:s=>String(s||'').trim()});
 assert.equal(run(),'Die App verbindet sich mit Spotify.');
 location.hostname='example.org';assert.equal(run(),'');
});
const fixture=()=>`<!doctype html><main><form>${Array.from({length:6},(_,i)=>`<div id="form-demo-page-${i+1}" ${i?'hidden':''}><div class="form-group"><label>${i+1}. Welche Option ist richtig?</label><ul><li><label><input type="radio" name="question_${i+1}_answer" value="PRIVATE_VALUE_${i}"> Option A ${i+1}</label></li><li><label><input type="radio" name="question_${i+1}_answer" value="SECRET_OTHER"> Option B ${i+1}</label></li></ul></div><p>Die Lösung finden Sie <a href="https://example.org/hint?session=PRIVATE_TOKEN">hier</a></p><button type="button">weiter</button></div>`).join('')}<label>Vorname<input value="PRIVATE_NAME"></label><label>E-Mail<input type="email" value="private@example.org"></label><fieldset><legend>Möchten Sie Newsletter erhalten?</legend><label><input type="radio" name="newsletter">Ja</label><label><input type="radio" name="newsletter">Nein</label></fieldset></form></main>`;
async function withPage(fn){
 const browser=await chromium.launch({executablePath:browserPath, args:['--no-sandbox']});
 try{const p=await browser.newPage({viewport:{width:390,height:844}});await p.setContent(fixture());await p.evaluate(()=>{window.completion=value=>window.wrCompletion=value});await fn(p)}finally{await browser.close()}
}
test('six sequential quiz groups attach to their own page, without collecting form values',{skip:!canRunBrowser},async()=>{
 await withPage(async p=>{
  await p.addScriptTag({content:extract}); await p.waitForFunction(()=>typeof window.wrCompletion==='string');
  const prompt=await p.evaluate(()=>window.wrCompletion);
  const state=await p.locator('#winradar-quiz-state-v1').textContent().then(JSON.parse);
  assert.equal(state.questions.length,6);
  assert.ok(!/PRIVATE_|SECRET_OTHER|private@example.org|Newsletter erhalten/.test(prompt));
  assert.ok(prompt.includes('Option B 6'));
  assert.ok(prompt.includes('https://example.org/hint'));
  const model='WRQ1:'+state.nonce+':'+state.questions.map(q=>q.id+'=2H').join(',')+':END';
  await p.addScriptTag({content:overlay.replace('HIER_BASE64_VARIABLE_EINFUEGEN',Buffer.from(model).toString('base64'))});
  assert.equal(await p.locator('[data-winradar-quiz-card]').count(),6);
  assert.equal(await p.locator('[data-winradar-quiz-card]:visible').count(),1);
  assert.match(await p.locator('#form-demo-page-1 [data-winradar-quiz-card]').locator('strong').innerText(),/Option B 1/);
  await p.evaluate(()=>{document.querySelector('#form-demo-page-1').hidden=true;document.querySelector('#form-demo-page-2').hidden=false});
  assert.equal(await p.locator('[data-winradar-quiz-card]:visible').count(),1);
  assert.match(await p.locator('#form-demo-page-2 [data-winradar-quiz-card]').locator('strong').innerText(),/Option B 2/);
  assert.equal(await p.locator('input:checked').count(),0);
  assert.equal(await p.locator('input[type=email]').inputValue(),'private@example.org');
  // A changed question must not retain an old answer suggestion.
  await p.locator('#form-demo-page-2 .form-group > label').evaluate(el=>{el.textContent='2. Eine neue, andere Quizfrage?'});
  await p.waitForFunction(()=>!document.querySelector('#form-demo-page-2 [data-winradar-quiz-card]'));
 });
});
test('rejects mismatched results and does not invent an answer',{skip:!canRunBrowser},async()=>{
 await withPage(async p=>{
  await p.addScriptTag({content:extract});await p.waitForFunction(()=>window.wrCompletion);
  const state=JSON.parse(await p.locator('#winradar-quiz-state-v1').textContent());
  await p.addScriptTag({content:overlay.replace('HIER_BASE64_VARIABLE_EINFUEGEN',Buffer.from(JSON.stringify({token:'wrong',answers:[]})).toString('base64'))});
  assert.equal(await p.locator('[data-winradar-quiz-card]').count(),0);
  const model={token:state.nonce,answers:[{id:'q1',choice:99,confidence:'hoch'},{id:'q2',choice:1,confidence:'unsicher'},{id:'q3',choice:1,confidence:'hoch'},{id:'q3',choice:2,confidence:'hoch'}]};
  await p.addScriptTag({content:overlay.replace('HIER_BASE64_VARIABLE_EINFUEGEN',Buffer.from(JSON.stringify(model)).toString('base64'))});
  assert.match(await p.locator('#form-demo-page-1 [data-winradar-quiz-card]').locator('strong').innerText(),/Bitte Lösungshinweis prüfen/);
  assert.match(await p.locator('#form-demo-page-2 [data-winradar-quiz-card]').locator('span').innerText(),/Unsicher/);
  assert.match(await p.locator('#form-demo-page-3 [data-winradar-quiz-card]').locator('strong').innerText(),/Bitte Lösungshinweis prüfen/);
 });
});

test('question as paragraph before separate form receives its own answer card',{skip:!canRunBrowser},async()=>{
 await withPage(async p=>{
  await p.setContent('<main><div class="content-element-lottery"><p>Welche Farbe ist richtig?</p><form><input type="hidden" name="secret" value="PRIVATE"><div class="form form-general"><div><input id="a" type="radio" name="choice"><label for="a">Rot</label></div><div><input id="b" type="radio" name="choice"><label for="b">Grün</label></div><input type="submit" value="Abschicken"></div></form></div></main>');
  await p.addScriptTag({content:extract});await p.waitForFunction(()=>window.wrCompletion);
  const state=JSON.parse(await p.locator('#winradar-quiz-state-v1').textContent());
  assert.equal(state.questions.length,1);assert.equal(state.questions[0].question,'Welche Farbe ist richtig?');
  assert.ok(!(await p.evaluate(()=>window.wrCompletion)).includes('PRIVATE'));
  const model='WRQ1:'+state.nonce+':q1=2H:END';
  await p.addScriptTag({content:overlay.replace('HIER_BASE64_VARIABLE_EINFUEGEN',Buffer.from(model).toString('base64'))});
  assert.equal(await p.locator('.content-element-lottery [data-winradar-quiz-card] strong').innerText(),'Grün');
  assert.equal(await p.locator('input:checked').count(),0);
 });
});


test('checkbox eligibility distinguishes knowledge questions from consent, preferences and multi-answer tasks',()=>{
 const vm=require('node:vm');
 const helpers=extract.slice(extract.indexOf('  function checkboxFactQuestion('),extract.indexOf('  function findBox('));
 const run=question=>vm.runInNewContext(helpers+'\ncheckboxFactQuestion(question)',{question,questionLike:s=>s.includes('?')});
 assert.equal(run('Aus welchem südamerikanischen Land kommt der Rapunzel Pekanus-Lieferant? *'),true);
 assert.equal(run('5. In welchem Land liegt Lima?'),true);
 assert.equal(run('Welche Angebote möchtest du erhalten?'),false);
 assert.equal(run('Welche Cookies akzeptierst du?'),false);
 assert.equal(run('Welche Antwort stimmt? Mehrere Antworten sind möglich.'),false);
 assert.equal(run('Welche Produkte interessieren dich?'),false);
 assert.equal(run('Welche Angaben treffen auf dich zu?'),false);
});
test('BioMarkt-style checkbox question is extracted and its answer displayed without touching consent or personal data',{skip:!canRunBrowser},async()=>{
 await withPage(async p=>{
  // Structure derived from BioMarkt's public form: a question paragraph and
  // same-named checkboxes inside a dedicated group, plus private-data fields.
  await p.setContent('<main><form><h2>Gewinnspielfrage</h2><div class="fieldWrapper"><div id="bio-quiz" class="checkboxGroup"><p>Aus welchem südamerikanischen Land kommt der Rapunzel Pekanus-Lieferant? *</p>'+['Bolivien','Paraguay','Peru'].map((a,i)=>'<label><input type="checkbox" name="quizgroup" value="PRIVATE_VALUE_'+i+'"><div tabindex="1"></div><span>'+a+'</span></label>').join('')+'</div></div><h2>Persönliche Angaben</h2><label>Vorname<input value="PRIVATE_NAME"></label><label>E-Mail<input type="email" value="private@example.org"></label><div><p>Welche Angebote möchtest du erhalten?</p><label><input type="checkbox" name="choice">Angebote</label><label><input type="checkbox" name="choice">Veranstaltungen</label></div><label><input type="checkbox" id="privacy" name="privacy">Teilnahmebedingungen akzeptieren</label></form></main>');
  await p.addScriptTag({content:extract});await p.waitForFunction(()=>window.wrCompletion);
  const state=JSON.parse(await p.locator('#winradar-quiz-state-v1').textContent());
  assert.equal(state.questions.length,1);
  assert.deepEqual(state.questions[0].options,['Bolivien','Paraguay','Peru']);
  assert.match(state.questions[0].question,/Pekanus-Lieferant/);
  const prompt=await p.evaluate(()=>window.wrCompletion);
  assert.ok(!/PRIVATE_|private@example.org|Veranstaltungen|akzeptieren/.test(prompt));
  const packet='WRQ1:'+state.nonce+':q1=3H:END';
  await p.addScriptTag({content:overlay.replace('HIER_BASE64_VARIABLE_EINFUEGEN',Buffer.from(packet).toString('base64'))});
  assert.equal(await p.locator('#bio-quiz [data-winradar-quiz-card] strong').innerText(),'Peru');
  assert.equal(await p.locator('[data-winradar-quiz-card]').count(),1);
  assert.equal(await p.locator('input:checked').count(),0);
  assert.equal(await p.locator('input[type=email]').inputValue(),'private@example.org');
 });
});

test('native dropdown detects tightly scoped public quiz and excludes personal, disabled and multi-select fields',()=>{
 const vm=require('node:vm');
 const helpers=extract.slice(extract.indexOf('  function checkboxFactQuestion('),extract.indexOf('  function publicArticleContext('));
 const question='Wie lange gibt es die ORIGINAL Kinderhotels Europa schon?*';
 const labels=[question];
 const option=t=>({textContent:t,disabled:false,hidden:false,closest:()=>null});
 const select={name:'quiz_answer',id:'quiz_answer',size:0,autocomplete:'',getAttribute:()=>null,closest:()=>null,options:[option('Bitte auswählen'),option('20 Jahre'),option('35 Jahre'),option('50 Jahre')],ownerDocument:{getElementById:()=>null}};
 const label={cloneNode:()=>({textContent:labels[0],querySelectorAll:()=>[]})};
 select.labels=[label];
 const box={matches:()=>false,querySelectorAll:s=>s.startsWith('select,')?[select]:[],contains:e=>e===label,textContent:question+'Bitte auswählen20 Jahre35 Jahre50 Jahre'};
 select.parentElement=box;
 const run=()=>vm.runInNewContext(helpers+'\nfindSelectQuestion(select)',{select,normalize:s=>String(s||'').replace(/\s+/g,' ').trim(),questionLike:s=>s.includes('?')});
 assert.deepEqual(JSON.parse(JSON.stringify(run().options)),['20 Jahre','35 Jahre','50 Jahre']);
 select.disabled=true;assert.equal(run(),null);select.disabled=false;
 select.multiple=true;assert.equal(run(),null);select.multiple=false;
 select.name='shipping_country';assert.equal(run(),null);select.name='quiz_answer';
 select.autocomplete='country';assert.equal(run(),null);select.autocomplete='';
 labels[0]='In welchem Land wohnst du?';box.textContent=labels[0]+'20 Jahre35 Jahre50 Jahre';assert.equal(run(),null);
 labels[0]='Welche Angebote möchtest du erhalten?';box.textContent=labels[0]+'20 Jahre35 Jahre50 Jahre';assert.equal(run(),null);
 labels[0]=question;box.textContent=question+'20 Jahre35 Jahre50 Jahre';box.querySelectorAll=s=>s.startsWith('select,')?[select,{}]:[];assert.equal(run(),null);
});
test('dm article context only includes public paragraphs before form',()=>{
 const vm=require('node:vm');
 const helpers=extract.slice(extract.indexOf('  function publicArticleContext('),extract.indexOf('  const old = document.getElementById(STATE);'));
 const block=(text,{before=true,privateForm=false,inside=false}={})=>({textContent:text,inside,compareDocumentPosition:()=>before?4:2,closest:()=>privateForm?{}:null,querySelector:()=>null});
 const form={contains:e=>e.inside};
 const main={querySelectorAll:()=>[block('Die Hotels gibt es seit mehr als 35 Jahren.'),block('PRIVATE', {privateForm:true}),block('INSIDE',{inside:true}),block('AFTER',{before:false})]};
 const box={ownerDocument:{defaultView:{location:{hostname:'www.dm.de',pathname:'/glueckskind/gewinnspiele-und-produkttests/quiz'}}},closest:s=>s==='main'?main:form};
 assert.equal(vm.runInNewContext(helpers+'\npublicArticleContext(box)',{box,normalize:s=>String(s||'').trim()}),'Die Hotels gibt es seit mehr als 35 Jahren.');
});
test('dm-style dropdown plus consent uses existing answer overlay without reading or changing the selected value',{skip:!canRunBrowser},async()=>{
 await withPage(async p=>{
  await p.setContent('<main><form><input type="hidden" value="PRIVATE_TOKEN"><div id="dm-quiz"><label for="quiz-dropdown">Wie lange gibt es die ORIGINAL Kinderhotels Europa schon?*</label><select id="quiz-dropdown" name="quiz_answer"><option value="PRIVATE_A">20 Jahre</option><option value="PRIVATE_B">35 Jahre</option><option value="PRIVATE_C">50 Jahre</option></select></div><label><input type="checkbox" name="terms">Teilnahmebedingungen gelesen</label><div><label for="country">In welchem Land wohnst du?</label><select id="country"><option>Deutschland</option><option>Österreich</option></select></div></form></main>');
  await p.addScriptTag({content:extract});await p.waitForFunction(()=>window.wrCompletion);
  const state=JSON.parse(await p.locator('#winradar-quiz-state-v1').textContent());
  assert.equal(state.questions.length,1);assert.deepEqual(state.questions[0].options,['20 Jahre','35 Jahre','50 Jahre']);
  assert.ok(!(await p.evaluate(()=>window.wrCompletion)).includes('PRIVATE_'));
  const model='WRQ1:'+state.nonce+':q1=2H:END';
  await p.addScriptTag({content:overlay.replace('HIER_BASE64_VARIABLE_EINFUEGEN',Buffer.from(model).toString('base64'))});
  assert.equal(await p.locator('#dm-quiz [data-winradar-quiz-card] strong').innerText(),'35 Jahre');
  assert.equal(await p.locator('#quiz-dropdown').inputValue(),'PRIVATE_A');
  assert.equal(await p.locator('input:checked').count(),0);
 });
});
