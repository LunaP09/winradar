// Run with: node --test tests/actions.test.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const core=source.slice(source.indexOf('let readCache=null;'),source.indexOf('function celebrate()'));
// Asynchronous transactional IndexedDB stub, with injectable failed commits.
function fakeIndexedDB(database,options){
  return {open(){
    const req={result:{transaction(store,mode){
      const writes=new Map(),tx={objectStore(){return {
        get(key){return {result:structuredClone(database.get(key))}},
        put(value,key){writes.set(key,structuredClone(value))}
      }}};
      // Individual reads complete before the transaction.
      const orig=tx.objectStore;
      tx.objectStore=()=>{const os=orig();const get=os.get;os.get=key=>{const q=get(key);queueMicrotask(()=>q.onsuccess?.());return q};return os};
      setTimeout(()=>{if(mode==='readwrite'&&options.failDatabase){tx.onabort?.();return}for(const [k,v] of writes)database.set(k,v);tx.oncomplete?.()},0);
      return tx;
    }}};
    queueMicrotask(()=>req.onsuccess?.());return req;
  }}
}
function instance(seed={},options={}) {
  const storage=options.storage||new Map(Object.entries(seed).map(([k,v])=>[k,JSON.stringify(v)])),alerts=[];
  const sandbox={localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>{if(options.failKeys?.has(k))throw Error('QuotaExceededError');storage.set(k,v)},removeItem:k=>storage.delete(k)},console:{warn(){}},alert:m=>alerts.push(m),confirm:()=>false,prompt:()=>null,document:{querySelector:()=>null,getElementById:()=>null},performance,URL,Intl,setTimeout,queueMicrotask};
  if(options.database)sandbox.indexedDB=fakeIndexedDB(options.database,options);
  vm.createContext(sandbox);
  vm.runInContext(core+'\nfunction render(){};function actionToast(){};function celebrate(){};',sandbox);
  return {run:code=>vm.runInContext(code,sandbox),storage,alerts};
}
const item=(id,title='Gewinn '+id)=>({id,title,url:'https://example.com/'+id,end:'2099-12-31'});
const normalize=v=>JSON.parse(JSON.stringify(v));
test('new marks get real timestamps and sort before legacy marks',async()=>{
  const old=Array.from({length:1922},(_,i)=>item('old'+i));
  const a=item('a','Adventskalender Alpha'),b=item('b');
  const x=instance({'wr.entries':[...old,a,b],'wr.states':Object.fromEntries(old.map(o=>[o.id,'hidden']))});
  await x.run("applyMark(all().findIndex(x=>x.id==='a'),'hidden')");
  await new Promise(r=>setTimeout(r,5));
  await x.run("applyMark(all().findIndex(x=>x.id==='b'),'hidden')");
  const rows=x.run("sortHiddenRows(all().map(x=>({x})),actionMeta().stamps,new Map(Object.keys(states).map((k,i)=>[k,i])))");
  assert.equal(rows[0].x.id,'b');assert.equal(rows[1].x.id,'a');assert.ok(Date.parse(rows[0].at));assert.equal(rows[2].at,'');
  const page=x.run("pageRows(sortHiddenRows(all().map(x=>({x})),actionMeta().stamps,new Map(Object.keys(states).map((k,i)=>[k,i]))),0)");
  assert.equal(page.visible.length,30);assert.equal(page.pages,65);
  const last=x.run('pageRows(all(),1000)');assert.equal(last.index,64);assert.equal(last.visible.length,4);
  assert.equal(Object.keys(x.run('states')).filter(k=>k.startsWith('old')).length,1922);
});
test('individual undo does not change independent subsequent actions or stats',async()=>{
  const x=instance({'wr.entries':[item('a'),item('b'),item('c')]});
  await x.run("applyMark(0,'hidden')");await x.run("applyMark(1,'done')");await x.run("applyMark(2,'saved')");
  const restored=instance(Object.fromEntries([...x.storage].map(([k,v])=>[k,JSON.parse(v)])));
  await restored.run('undoAction(actionMeta().history[2].id)');
  assert.deepEqual(normalize(restored.run('all().map(status)')),['open','done','saved']);assert.equal(restored.run("Object.values(read('wr.stats',{})).find(v=>v.title==='Gewinn b').title"),'Gewinn b');
  assert.ok(restored.run('actionMeta().history[2].undoneAt'));
  await restored.run('undoAction(actionMeta().history[1].id)');assert.deepEqual(normalize(restored.run('all().map(status)')),['open','open','saved']);
});
test('conflicting undo waits for newer action on same contest',async()=>{
  const x=instance({'wr.entries':[item('a')]});await x.run("applyMark(0,'hidden')");await x.run("applyMark(0,'open')");
  assert.equal(x.run('canUndo(actionMeta().history[1])'),false);await x.run('undoAction(actionMeta().history[0].id)');assert.equal(x.run('status(all()[0])'),'hidden');assert.equal(x.run('canUndo(actionMeta().history[1])'),true);await x.run('undoAction(actionMeta().history[1].id)');assert.equal(x.run('status(all()[0])'),'open');
});
test('daily marks and duplicate metadata restore correctly',async()=>{
  const x=instance({'wr.entries':[item('a','Adventskalender Alpha'),item('b')]});await x.run("applyMark(0,'done')");await x.run("applyMark(0,'hidden')");await x.run('undoAction(actionMeta().history[0].id)');assert.equal(x.run('status(all()[0])'),'done');await x.run("applyMark(1,'duplicate')");assert.equal(x.run('status(all()[1])'),'duplicate');await x.run('undoAction(actionMeta().history[0].id)');assert.equal(x.run('status(all()[1])'),'open');assert.equal(x.run("Object.keys(read('wr.duplicates',{})).length"),0);
});
test('legacy aliases gain no made-up timestamp; new alias inherits original action and is undone',async()=>{
  const old=item('old','Adventskalender Alt');const x=instance({'wr.entries':[item('a','Adventskalender Alpha'),old],'wr.states':{old:'hidden'}});
  x.run('(()=>{const m=actionMeta();migrateHiddenAlias(all()[1],m);save("wr.actionMeta",m)})()');assert.equal(x.run('hiddenTime(all()[1])'),'');
  await x.run("applyMark(0,'hidden')");x.run('(()=>{const m=actionMeta(),original=all()[0],newAlias={...original,title:"Adventskalender Neuer Titel"};migrateHiddenAlias(newAlias,m);save("wr.actionMeta",m)})()');assert.equal(x.run('states["calendar:neuer titel"]'),'hidden');await x.run('undoAction(actionMeta().history[0].id)');assert.equal(x.run('states["calendar:neuer titel"]'),undefined);assert.equal(x.run('states.old'),'hidden');
});
test('last 20 actions only, timestamps survive history eviction, old backups accepted',async()=>{
  const x=instance({'wr.entries':Array.from({length:25},(_,i)=>item('a'+i))});for(let i=0;i<25;i++)await x.run(`applyMark(${i},'hidden')`);assert.equal(x.run('actionMeta().history.length'),20);assert.ok(x.run('hiddenTime(all()[0])'));assert.deepEqual(normalize(x.run('validActionMeta(undefined)')),{stamps:{},history:[]});assert.equal(x.run('validActionMeta(actionMeta()).history.length'),20);
});


test('storage quota: committed database fallback restores marks, timestamps and undo after restart',async()=>{
  for(const keys of [['wr.actionMeta'],['wr.actionMeta','wr.states','wr.stats','wr.lastSwipe']]){
    const database=new Map(),failKeys=new Set(keys),old=item('old'),a=item('a');
    const x=instance({'wr.entries':[old,a],'wr.states':{old:'hidden'}},{database,failKeys});
    await x.run('restoreState()');
    await x.run("applyMark(all().findIndex(x=>x.id==='a'),'hidden')");
    assert.deepEqual(x.alerts,[]);
    const id=x.run('actionMeta().history[0].id'),at=x.run('hiddenTime(all().find(x=>x.id==="a"))');
    assert.ok(Date.parse(at));assert.equal(database.get('actionMeta').meta.history[0].id,id);
    const y=instance({}, {storage:x.storage,database,failKeys});
    await y.run('restoreState()');
    assert.equal(y.run("status(all().find(x=>x.id==='a'))"),'hidden');
    assert.equal(y.run("hiddenTime(all().find(x=>x.id==='a'))"),at);
    assert.equal(y.run("hiddenTime(all().find(x=>x.id==='old'))"),'');
    await y.run('undoAction(actionMeta().history[0].id)');
    assert.deepEqual(y.alerts,[]);
    const z=instance({}, {storage:x.storage,database,failKeys});await z.run('restoreState()');
    assert.equal(z.run("status(all().find(x=>x.id==='a'))"),'open');
    assert.equal(z.run("status(all().find(x=>x.id==='old'))"),'hidden');
    assert.ok(z.run('actionMeta().history[0].undoneAt'));
  }
});
test('archive migration only removes local copy after database commit; restart retains old entries',async()=>{
  for(const failDatabase of [false,true]){
    const database=new Map(),old=item('old'),archive=[old,item('other')];
    const x=instance({'wr.archive':archive,'wr.states':{old:'hidden'}},{database,failDatabase});
    await x.run('restoreState()');
    assert.equal(x.storage.has('wr.archive'),failDatabase);
    assert.deepEqual(normalize(x.run("read('wr.archive',[])")),archive);
    if(!failDatabase)assert.deepEqual(database.get('archive'),archive);
    const y=instance({}, {storage:x.storage,database,failDatabase});await y.run('restoreState()');
    assert.deepEqual(normalize(y.run("read('wr.archive',[])")),archive);
    assert.equal(y.run("status(all().find(x=>x.id==='old'))"),'hidden');
  }
});
test('if both stores fail, warn truthfully and retain data for export in memory',async()=>{
  const x=instance({'wr.entries':[item('a')]},{database:new Map(),failDatabase:true,failKeys:new Set(['wr.states','wr.actionMeta'])});
  await x.run("applyMark(0,'hidden')");
  assert.equal(x.alerts.length,1);assert.match(x.alerts[0],/Datensicherung exportieren/);
  assert.equal(x.run('status(all()[0])'),'hidden');assert.equal(x.run('actionMeta().history.length'),1);
});
test('a later successful local write is not overwritten by an older database fallback',async()=>{
  const database=new Map(),failKeys=new Set(['wr.states','wr.actionMeta']),a=item('a'),old=item('old');
  const x=instance({'wr.entries':[a,old],'wr.states':{old:'hidden'}},{database,failKeys});
  await x.run("applyMark(0,'hidden')");
  x.storage.set('wr.states',JSON.stringify({old:'hidden',a:'saved'}));
  const y=instance({}, {storage:x.storage,database,failKeys});await y.run('restoreState()');
  assert.equal(y.run('states.a'),'saved');assert.equal(y.run('states.old'),'hidden');
});

test('recurring 24-hour participation uses real entry time, not a later win time',()=>{
  const a=item('a');
  const x=instance({'wr.entries':[a],'wr.repeatRules':{a:'rolling24'}});
  x.run("var previousDay=offsetDay(day(),-1);var k='a|'+previousDay;states[k]='won';save('wr.stats',{[k]:{date:previousDay,enteredAt:new Date(Date.now()-3600000).toISOString(),won:true}});save('wr.actionMeta',{stamps:{[k]:{at:new Date().toISOString(),state:'won',id:'win'}},history:[]})");
  assert.equal(x.run("status(all()[0])"),'won');
  assert.equal(x.run("Math.round((nextRepeatInfo(all()[0]).at-Date.now())/3600000)"),23);
  x.run("save('wr.stats',{[k]:{date:previousDay,won:true,enteredAt:new Date(Date.now()-90000000).toISOString()}})");
  assert.equal(x.run("status(all()[0])"),'open');
});
test('older recurring entries without an exact time are not given fake timestamps',()=>{
  const x=instance({'wr.entries':[item('a')],'wr.repeatRules':{a:'rolling24'}});
  x.run("states['a|'+offsetDay(day(),-1)]='done'");
  assert.equal(x.run('status(all()[0])'),'done');
  assert.equal(x.run('nextRepeatInfo(all()[0]).text'),'Letzte genaue Uhrzeit unbekannt');
  assert.equal(x.run('Object.keys(actionMeta().stamps).length'),0);
});
test('verified facts are bound to their own original; unknown cannot pass strict filters',()=>{
  const a={...item('a','Katzen Zubehör'),qualityFacts:{schema:1,source:'https://example.com/a',checkedAt:'2026-12-27T12:00:00Z',method:'form',facts:{purchase:{value:false,quote:'Ohne Kaufpflicht'},frequency:{value:'calendarWeek',quote:'Einmal pro Kalenderwoche'}}}};
  const x=instance({'wr.entries':[a],'wr.wishes':['Tierbedarf','Katzen']});
  assert.equal(x.run("repeatRule(all()[0])"),'calendarWeek');
  assert.equal(x.run("filterParticipationPrefs(all()[0],{purchase:true})"),true);
  assert.equal(x.run("filterParticipationPrefs({...all()[0],url:'https://other.example/b'},{purchase:true})"),false);
  assert.ok(x.run("wishMatches(all()[0]).length")>0);
  assert.ok(x.run("timedQueue([{x:all()[0]}],5).length")===1);
});
test('new preferences and imported local entries survive quota fallback',async()=>{
  const database=new Map(),failKeys=new Set(['wr.wishes','wr.entries','wr.repeatRules']);
  const x=instance({}, {database,failKeys});
  await x.run("saveFeature('wr.wishes',['Saugroboter'])");
  await x.run("entries=[{id:'a',url:'https://example.com/a',title:'Test'}];saveFeature('wr.entries',entries)");
  await x.run("saveFeature('wr.repeatRules',{a:'calendarWeek'})");
  const y=instance({}, {storage:x.storage,database,failKeys});
  await y.run('restoreState()');
  assert.deepEqual(normalize(y.run("wishWords()")),['Saugroboter']);
  assert.equal(y.run("all()[0].title"),'Test');
  assert.equal(y.run("repeatRule(all()[0])"),'calendarWeek');
});
test('a newly recognized weekly rule respects a real earlier participation in the current week',()=>{
  const x=instance({'wr.entries':[item('a')],'wr.repeatRules':{a:'calendarWeek'},'wr.states':{a:'done'}});
  const dates=x.run('repeatDays(all()[0])');
  if(!dates.length)return;
  x.run("save('wr.stats',{a:{date:repeatDays(all()[0])[0],title:'A'}})");
  assert.equal(x.run("status(all()[0])"),'done');
});
test('original facts on a homepage can label the contest without mixing domains',()=>{
  const a={...item('a'),url:'https://example.com/',qualityFacts:{schema:1,source:'https://example.com/',checkedAt:'2026-12-27T12:00:00Z',facts:{purchase:{value:false,quote:'Ohne Kaufpflicht'}}}};
  const x=instance({'wr.entries':[a]});
  assert.equal(x.run("fact(all()[0],'purchase')"),false);
  assert.equal(x.run("fact({...all()[0],url:'https://other.example/'},'purchase')"),undefined);
});
test('mail recognition distinguishes confirmation receipt from required confirmation and flags payment risk',()=>{
  const view=source.slice(source.indexOf('function mailClassify('),source.indexOf('function mailMatches('));
  const box=vm.createContext({});vm.runInContext(view,box);
  assert.equal(vm.runInContext("mailClassify('Teilnahmebestätigung','Danke für deine Teilnahme.').kind",box),'Teilnahmebestätigung');
  assert.equal(vm.runInContext("mailClassify('Bitte bestätigen Sie Ihre E-Mail','').kind",box),'Bestätigung prüfen');
  assert.equal(vm.runInContext("mailClassify('Herzlichen Glückwunsch, du hast gewonnen','Bitte Versandkosten überweisen').risk",box),true);
  assert.equal(vm.runInContext("mailClassify('Leider haben Sie nicht gewonnen','').kind",box),'Absage');
});
test('import shortcut transports only a cleaned URL, title and explicit date',()=>{
  const view=source.slice(source.indexOf('const shareShortcutCode='),source.indexOf('function renderAdd('));
  const box=vm.createContext({});vm.runInContext(view,box);
  const code=vm.runInContext('shareShortcutCode',box);
  let result='';
  vm.runInNewContext(code,{URL,location:{href:'https://example.org/a?utm_source=x&token=secret'},document:{querySelector:()=>({innerText:'Test-Verlosung'}),body:{innerText:'Teilnahmeschluss ist der 07.01.2027. Vorname: Test'}},completion:v=>result=v});
  const p=JSON.parse(decodeURIComponent(result.split('#add=')[1]));
  assert.equal(p.url,'https://example.org/a');assert.equal(p.title,'Test-Verlosung');assert.equal(p.end,'2027-01-07');assert.ok(!result.includes('secret'));assert.ok(!result.includes('Vorname'));
});

test('pausing a normal contest is temporary, reversible, and preserves a saved status',async()=>{
  const x=instance({'wr.entries':[item('a')],'wr.states':{a:'saved'}});
  await x.run("applyMark(0,'pauseToday')");
  assert.equal(x.run("status(all()[0])"),'saved');
  assert.equal(x.run("pausedToday(all()[0])"),true);
  assert.equal(x.run("actionMeta().history[0].next"),'pauseToday');
  const next=normalize(x.run("todayPauseKeys(all()[0],offsetDay(day(),1))"));
  assert.ok(next.every(k=>!Object.hasOwn(x.run('states'),k)));
  await x.run("undoAction(actionMeta().history[0].id)");
  assert.equal(x.run("pausedToday(all()[0])"),false);
  assert.equal(x.run("status(all()[0])"),'saved');
  await x.run("applyMark(0,'pauseToday')");
  await x.run("applyMark(0,'resumeToday')");
  assert.equal(x.run("pausedToday(all()[0])"),false);
  assert.equal(x.run("status(all()[0])"),'saved');
});
test('round snapshot survives reload, never marks entries and rejects yesterday',()=>{
  const x=instance({'wr.entries':[item('a'),item('b'),item('c')]});
  x.run("query='Test'; session={tab:'Entdecken',ids:['a','b','c'],passed:new Set(['a']),deadline:Date.now()+10000};rememberRound()");
  const y=instance(Object.fromEntries([...x.storage].map(([k,v])=>[k,JSON.parse(v)])));
  assert.equal(y.run("resumeRound()"),true);
  assert.equal(y.run("query"),'Test');
  assert.deepEqual(normalize(y.run("[...session.passed]")),['a']);
  assert.deepEqual(normalize(y.run("all().map(status)")),['open','open','open']);
  assert.equal(y.run("validRound({...getRound(),date:offsetDay(day(),-1)})"),null);
  assert.deepEqual(normalize(y.run("roundMatches([{x:{id:'b',url:'https://example.com/b'}},{x:{id:'new-c',url:'https://example.com/c',duplicateAliases:['c']}}],session.ids,session.passed)")),['b','new-c']);
});
test('all-day calendar export validates dates, escapes content and has no invented time',()=>{
 const x=instance();
 const out=x.run("calendarEvent('Gewinn: Äpfel, 1; Test\\nNächste Zeile','2027-01-03','example','https://example.org/a',new Date('2026-12-27T12:00Z'))");
 assert.ok(out.includes('DTSTART;VALUE=DATE:20270103\r\n'));
 assert.ok(out.includes('DTEND;VALUE=DATE:20270104\r\n'));
 assert.ok(out.includes('TRIGGER:-P1D'));
 assert.ok(out.includes('DTSTAMP:20261227T120000Z'));
 assert.ok(out.includes('Äpfel\\, 1\\; Test\\nNächste Zeile'));
 assert.equal(x.run("calendarEvent('Falsch','2027-02-31','a')"),'');
});
test('similarity is a warning, not a duplicate decision; different URL/date is excluded',()=>{
 const a={...item('a','Dyson Airwrap Haarstyler gewinnen'),prize:'Dyson Airwrap Haarstyler'},b={...item('b','Dyson Airwrap Haarstyler Verlosung'),prize:'Dyson Airwrap Haarstyler'},c={...item('c','Dyson Airwrap Haarstyler'),end:'2099-12-30'},d={...item('d','Anderes Angebot'),url:a.url,end:'2099-12-29'};
 const x=instance({'wr.entries':[a,b,c,d]});
 assert.equal(x.run("duplicateCandidates(all()[0],all()).length"),2);
 assert.ok(x.run("duplicateCandidates(all()[0],all()).some(v=>v.reason.includes('unterschiedliche'))"));
 assert.deepEqual(normalize(x.run('states')),{});
});
test('favorite providers and sorting survive IndexedDB fallback',async()=>{
 const database=new Map(),failKeys=new Set(['wr.followedProviders','wr.sortMode']);
 const x=instance({'wr.entries':[item('a')]},{database,failKeys});
 await x.run("saveFeature('wr.followedProviders',{'example.com':true})");
 await x.run("saveFeature('wr.sortMode','deadline')");
 const y=instance({}, {storage:x.storage,database,failKeys});await y.run('restoreState()');
 assert.equal(y.run('followed(all()[0])'),true);
 assert.equal(y.run('sortMode()'),'deadline');
 assert.equal(y.run("followHost({url:'https://gewinnspielchecker.de/a'})"),'');
 assert.equal(y.run("sortByMode({end:'2027-01-01'},{end:'2027-02-01'})")<0,true);
});

test('campaign groups preserve individual participation and hide new matching variants until undo',async()=>{
 const prize='Tchibo Gutschein 100 Euro (Loungewear Stay Cosy)';
 const make=(id,publisher,end='2027-01-18',title=prize)=>({id,title:title+' ('+publisher+')',url:'https://example.com/'+id,end});
 const a=make('a','HÖRZU'),b=make('b','LandIDEE'),c=make('c','eatclub'),future=make('d','TVdirekt'),different=make('e','4P','2027-01-11'),other=make('f','4P','2027-01-18','Tchibo Gutschein 100 Euro (Wellness-Highlights)');
 const x=instance({'wr.entries':[a,b,c,different,other]});
 assert.equal(x.run('campaignVariants(all()[0]).length'),3);
 assert.equal(x.run('collapseCampaignRows(all().map((x,i)=>({x,i})),campaignIndex(all())).length'),3);
 await x.run("applyMark(0,'done')");
 await x.run("applyMark(1,'groupHidden')");
 assert.deepEqual(normalize(x.run('all().map(status)')),['done','hidden','hidden','open','open']);
 x.run('entries.push('+JSON.stringify(future)+')');
 assert.equal(x.run("status(all().find(x=>x.id==='d'))"),'hidden');
 assert.ok(x.run("hiddenTime(all().find(x=>x.id==='d'))"));
 const hide=x.run('actionMeta().history[0].id');
 await x.run('undoAction('+JSON.stringify(hide)+')');
 assert.deepEqual(normalize(x.run('all().map(status)')),['done','open','open','open','open','open']);
 assert.equal(x.run("Object.values(read('wr.stats',{})).find(v=>v.title.includes('HÖRZU')).title"),a.title);
});
test('whole group restore is undoable, and existing independent hides are preserved by group hide',async()=>{
 const title='Tchibo Gutschein 100 Euro (Loungewear Stay Cosy)';
 const a={id:'a',title:title+' (HÖRZU)',url:'https://example.com/a',end:'2027-01-18'},b={...a,id:'b',title:title+' (LandIDEE)',url:'https://example.com/b'};
 const x=instance({'wr.entries':[a,b]});
 await x.run("applyMark(0,'hidden')");
 await x.run("applyMark(1,'groupHidden')");
 await x.run("undoAction(actionMeta().history[0].id)");
 assert.deepEqual(normalize(x.run('all().map(status)')),['hidden','open']);
 await x.run("applyMark(1,'groupHidden')");
 await x.run("applyMark(0,'groupShown')");
 assert.deepEqual(normalize(x.run('all().map(status)')),['open','open']);
 await x.run("undoAction(actionMeta().history[0].id)");
 assert.deepEqual(normalize(x.run('all().map(status)')),['hidden','hidden']);
});
test('campaign grouping is conservative and participation queue keeps variants adjacent',()=>{
 const make=(id,title,end='2027-01-18')=>({id,title,url:'https://example.com/'+id,end});
 const a=make('a','Tchibo Gutschein 100 Euro (Loungewear Stay Cosy) (4P)'),b=make('b','Tchibo Gutschein 100 Euro (Loungewear Stay Cosy) (eatclub)'),c=make('c','Tchibo Gutschein 100 Euro (Wellness-Highlights) (LandIDEE)'),d=make('d','Tchibo Gutschein 100 Euro (Loungewear Stay Cosy) (HÖRZU)','2027-01-19'),e=make('e','Tchibo Gutschein 100 Euro (Loungewear Stay Cosy) (40 €)');
 const x=instance({'wr.entries':[a,c,d,e,b]});
 assert.deepEqual(normalize(x.run("campaignQueueRows(all().map((x,i)=>({x,i}))).map(r=>r.x.id)")),['a','b','c','d','e']);
 assert.equal(x.run("campaignInfo(all().find(x=>x.id==='e'))"),null);
 assert.notEqual(x.run("campaignInfo(all().find(x=>x.id==='a')).key"),x.run("campaignInfo(all().find(x=>x.id==='d')).key"));
});
