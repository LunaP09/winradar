const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'..','index.html'),'utf8');
const core=source.slice(source.indexOf('function isPrizePuzzle('),source.indexOf('const PAGE_SIZE=30;'));
const data=JSON.parse(fs.readFileSync(require('node:path').join(__dirname,'..','puzzles.json'),'utf8'));
const context={url:s=>{try{let u=new URL(s);return ['http:','https:'].includes(u.protocol)?u.href:''}catch{return ''}},day:()=> '2027-01-01',esc:s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),data};
vm.createContext(context);vm.runInContext(core,context);
const run=x=>vm.runInContext(x,context);
test('only edition-specific evidence-backed solutions are ready; pending candidates are cleared',()=>{
 const rows=run('curatedPuzzles(data)');
 assert.equal(rows.length,3);
 assert.equal(rows.filter(x=>run('puzzleReady(data.items['+data.items.findIndex(y=>y.id===x.id)+'])')).length,1);
 assert.equal(run("puzzleReady({...data.items[0],end:'2027-02-15'})"),false);
 assert.equal(run("puzzleReady({...data.items[0],answerSource:'javascript:alert(1)'})"),false);
 assert.equal(run("curatedPuzzles({items:[{...data.items[1],answer:'UNGEPRUEFT',answerSource:'https://example.com'}]})[0].answer"),'');
 assert.equal(run('curatedPuzzles({items:[{...data.items[0],end:"2026-01-15",puzzleIssue:"2026-01-15"}]}).length'),0);
 assert.match(run('puzzleAnswerHtml(data.items[0])'),/FREIHEIT/);
 assert.match(run('puzzleAnswerHtml(data.items[0])'),/Lösungswort kopieren/);
});
test('search filters a cached list without rescoring each keypress',()=>{
 const begin=source.indexOf('const items=listItems;renderCache=items;');
 const end=source.indexOf('if(order)sortHiddenRows',begin);
 const fragment=source.slice(begin,end);
 const rows=Array.from({length:1200},(_,i)=>({title:i%2?'Tickets '+i:'Buch '+i,organizer:'Firma',end:'2027-01-31'}));
 let scoreCalls=0,filterCalls=0,campaignCalls=0;
 const ctx={listItems:rows,tab:'Entdecken',target:'open',read:(_,d)=>d,queueMicrotask:()=>{},renderCache:null,baseRows:null,listCampaignMap:null,listStamps:null,listOrder:null,pendingPuzzleCount:0,quickOnly:false,discoveryFilter:'all',radarFocus:'all',query:'',states:{},preferences:()=>({}),sortMode:()=> 'recommended',wishWords:()=>[],campaignIndex:()=>{campaignCalls++;return new Map()},actionMeta:()=>({stamps:{}}),discoveryMatches:()=>{filterCalls++;return true},filterParticipationPrefs:()=>true,focusMatch:()=>true,pausedToday:()=>false,blocked:()=>false,deferred:()=>false,favorite:()=>false,effort:()=> 'normal',status:()=> 'open',available:()=>true,isInstagram:()=>false,advent:()=>false,wishMatches:()=>[],followed:()=>false,chanceScore:()=>{scoreCalls++;return 1},category:()=> 'other'};
 vm.createContext(ctx);
 vm.runInContext('function search(){'+fragment+'return rows.length}',ctx);
 assert.equal(vm.runInContext('search()',ctx),1200);
 assert.equal(scoreCalls,1200);assert.equal(filterCalls,1200);assert.equal(campaignCalls,1);
 for(const q of ['t','ti','tic','tick','tickets']){ctx.query=q;assert.equal(vm.runInContext('search()',ctx),600)}
 assert.equal(scoreCalls,1200);assert.equal(filterCalls,1200);assert.equal(campaignCalls,1);
});
test('puzzle discovery includes pending crosswords but keeps them out of the regular list',()=>{
 const fragment=source.slice(source.indexOf('function discoveryMatches('),source.indexOf('function sortHtml('));
 vm.runInContext(fragment,context);
 assert.equal(run("discoveryMatches(data.items[0],'puzzles')"),true);
 assert.equal(run("discoveryMatches(data.items[1],'puzzles')"),true);
 assert.equal(run("discoveryMatches({title:'Kreuzworträtsel – Hotel gewinnen'},'puzzles')"),true);
 assert.equal(run("discoveryMatches({title:'Tickets gewinnen'},'puzzles')"),false);
 assert.equal(run("discoveryMatches(data.items[1],'all')"),false);
 assert.match(run('puzzlePendingHtml(data.items[1])'),/Noch keine Lösung/);
 assert.match(run('puzzlePendingHtml(data.items[1])'),/Screenshot/);
});
