const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'..','index.html'),'utf8');
const helper=source.slice(source.indexOf('const igHashtagGroups='),source.indexOf('function renderInstagram(m)'));
function instance(seed={},extra={}){
 const store=structuredClone(seed), writes=[];
 const sandbox={read:(k,d)=>store[k]??d,save:(k,v)=>{store[k]=JSON.parse(JSON.stringify(v));writes.push(k)},esc:s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),...extra};
 vm.createContext(sandbox);vm.runInContext(helper,sandbox);
 return {store,writes,sandbox,run:code=>vm.runInContext(code,sandbox)};
}
const people=[{name:'apfel',source:'Reddit'},{name:'affe',source:'Reddit'},{name:'banane',source:'TikTok'}];
const plain=x=>JSON.parse(JSON.stringify(x));
test('home shortcut respects the saved source filter and leaves original names unchanged',()=>{
 const seed={'wr.igPeople':people,'wr.igFilter':'Reddit','wr.igRecent':['banane','not_here'],'wr.igFavTags':['mytag'],'wr.igOwnTags':['mytag'],'wr.states':{a:'hidden'}};
 const {run,store,writes}=instance(seed);
 assert.deepEqual(plain(run('instagramPool().map(p=>p.name)')),['apfel','affe']);
 assert.deepEqual(plain(run('chooseInstagramNames(instagramPool(),2,()=>0)')),['affe','apfel']);
 assert.deepEqual(plain(run('chooseInstagramNames(instagramPool(),3)')),[]);
 const html=run('homeInstagramHtml()');
 assert.match(html,/data-tab="Instagram"/);assert.match(html,/data-home-ig="3"[^>]+disabled/);assert.match(html,/Reddit · Namen/);
 assert.match(html,/@banane/);assert.doesNotMatch(html,/not_here/);
 assert.deepEqual(store,seed);assert.deepEqual(writes,[]);
});
test('legacy names are available without writes; an explicitly empty new list is never resurrected',()=>{
 const legacy={'wr.igFriends':'@Apfel @affe, apfel; @banane'};
 assert.deepEqual(plain(instance(legacy).run('instagramPeople().map(p=>p.name)')),['apfel','affe','banane']);
 assert.equal(instance({...legacy,'wr.igPeople':[]}).run('instagramPeople().length'),0);
 assert.equal(instance({'wr.igPeople':[people[0],people[0],{name:'APFEL',source:'TikTok'},people[1]]}).run('instagramPool().length'),2);
});
test('copy and individual deletion preserve other state; storage failure leaves names intact',async()=>{
 const copies=[];const {run,store,writes,sandbox}=instance({'wr.igPeople':people,'wr.igFilter':'Alle','wr.states':{a:'done'},'wr.igOwnTags':['custom']},{navigator:{clipboard:{writeText:async t=>copies.push(t)}},confirm:()=>true});
 let click;const buttons=[1,2,3].map(n=>({dataset:{homeIg:String(n)},disabled:false}));const status={},recent={};
 const root={querySelector:s=>s.includes('feedback')?status:recent,querySelectorAll:()=>buttons,addEventListener:(event,fn)=>{click=fn}};
 sandbox.root=root;run('bindHomeInstagram(root)');
 await click({target:{closest:()=>buttons[2]}});
 assert.equal(copies.length,1);assert.equal(new Set(copies[0].split(' ')).size,3);
 assert.deepEqual(new Set(store['wr.igRecent']),new Set(people.map(p=>p.name)));
 assert.deepEqual(store['wr.igPeople'],people);assert.match(status.textContent,/Kopiert/);
 await click({target:{closest:()=>({dataset:{homeIgDelete:'affe'}})}});
 assert.deepEqual(store['wr.igPeople'],[people[0],people[2]]);
 assert.ok(!store['wr.igRecent'].includes('affe'));assert.equal(buttons[2].disabled,true);
 assert.deepEqual(store['wr.states'],{a:'done'});assert.deepEqual(store['wr.igOwnTags'],['custom']);
 assert.deepEqual(writes,['wr.igRecent','wr.igPeople','wr.igRecent']);
 sandbox.save=()=>{throw Error('quota')};
 await click({target:{closest:()=>({dataset:{homeIgDelete:'apfel'}})}});
 assert.deepEqual(store['wr.igPeople'],[people[0],people[2]]);
 assert.match(status.textContent,/nicht gelöscht/);
});
test('curated hashtags retain previous tags and custom favorites across categories',()=>{
 const {run}=instance();
 const tags=plain(run("instagramTags('Alle',['meintag'],['meintag'])"));
 assert.ok(tags.length>=75);assert.equal(tags[0],'meintag');assert.equal(tags.length,new Set(tags).size);
 for(const t of ['kleinesgewinnspiel','shopgewinnspiel','gewinnspielkleinunternehmen','gewinnspieldeutschland','gewinnspielendetheute','gewinnspielauflösung','gewinnspielaugsburg','lokalesgewinnspiel','gewinnspielbayern','dankefür1000follower','500followergewinnspiel','1000followergewinnspiel','2000followergewinnspiel','adventsgewinnspiel','weihnachtsgewinnspiel','adventskalendergewinnspiel','smallbusinessgiveaway','augsburgshopping','bookgiveaway'])assert.ok(tags.includes(t),t);
 assert.ok(tags.every(t=>/^[\p{L}\p{N}_]+$/u.test(t)));
 assert.deepEqual(plain(run("instagramTags('Favoriten',[],['oldfavorite'])")),['oldfavorite']);
 assert.deepEqual(plain(run("instagramTags('Empfohlen',['meinname'],[],'#meinname')")),['meinname']);
 assert.ok(run("instagramTags('Empfohlen',[],[]).length")<20);
});
test('Instagram shortcut is only rendered in discovery and hidden in participation mode',()=>{
 assert.ok(source.includes("(tab==='Entdecken'?homeInstagramHtml():'')"));
 assert.ok(source.includes("bindHomeInstagram(m.querySelector('#homeInstagram'))"));
 assert.ok(source.includes('body.session-mode #homeInstagram{display:none!important}'));
});
