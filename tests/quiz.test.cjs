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
  const model=JSON.stringify({token:state.nonce,answers:state.questions.map(q=>({id:q.id,choice:2,confidence:'hoch',reason:'Testbegründung'}))});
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
