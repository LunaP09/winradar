// Run with: node --test tests/actions.test.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const core=source.slice(source.indexOf('let readCache=null;'),source.indexOf('function celebrate()'));
function instance(seed={}) {
  const storage=new Map(Object.entries(seed).map(([k,v])=>[k,JSON.stringify(v)]));
  const sandbox={localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},console:{warn(){}},alert:()=>{},confirm:()=>false,prompt:()=>null,document:{querySelector:()=>null,getElementById:()=>null},performance,URL,Intl,setTimeout,queueMicrotask};
  vm.createContext(sandbox);
  vm.runInContext(core+'\nfunction render(){};function actionToast(){};function celebrate(){};',sandbox);
  return {run:code=>vm.runInContext(code,sandbox),storage};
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
