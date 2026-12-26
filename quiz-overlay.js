/* WinRadar Quiz-Hilfe 6.24 – Schritt 2: Antwortkarten in der Originalseite anzeigen.
   Ersetze den Platzhalter in der BASE64-Zeile durch die magische Variable "Base64-codiert".
   Die beiden Backticks (`) in der BASE64-Zeile stehen lassen. */
(function () {
  'use strict';
  const BASE64 = `HIER_BASE64_VARIABLE_EINFUEGEN`;
  const STATE = 'winradar-quiz-state-v1', ATTR = 'data-winradar-quiz-key';
  const stateNode = document.getElementById(STATE);
  let state, output, decodedText='';
  const norm = s => String(s||'').replace(/\s+/g,' ').trim();
  function notice(text, details) {
    const old = document.querySelector('[data-winradar-quiz-notice]');
    old?.remove();
    const el = document.createElement('div'); el.setAttribute('data-winradar-quiz-notice','');
    el.style.cssText = 'position:fixed;left:12px;right:12px;bottom:calc(16px + env(safe-area-inset-bottom));z-index:2147483647;max-width:440px;margin:auto;background:#24332b;color:#fff;padding:14px;border:1px solid #a6c8b5;border-radius:14px;box-shadow:0 6px 24px #0005;font:15px system-ui;line-height:1.5;';
    const t = document.createElement('span'); t.textContent = text; el.appendChild(t);
    const btn = document.createElement('button'); btn.type = 'button'; btn.textContent = 'Schließen'; btn.style.cssText = 'margin-left:8px;color:#18392c;background:#a6c8b5;border:0;border-radius:8px;padding:8px'; btn.addEventListener('click',()=>el.remove()); el.appendChild(btn);
    if(details){
      const toggle=btn.cloneNode(false);toggle.textContent='Details anzeigen';
      const pre=document.createElement('pre');pre.hidden=true;
      pre.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-height:160px;overflow:auto;font:12px/1.35 monospace;background:#19261e;padding:8px;border-radius:6px;user-select:text';
      pre.textContent='Empfangen: '+details.length+' Zeichen\nAnfang: '+details.slice(0,200)+(details.length>200?'\nEnde: '+details.slice(-200):'');
      toggle.addEventListener('click',()=>{pre.hidden=!pre.hidden;toggle.textContent=pre.hidden?'Details anzeigen':'Details ausblenden'});
      el.appendChild(toggle);el.appendChild(pre);
    }
    document.body.appendChild(el);
  }
  // Apple's shortcut JavaScript environment does not necessarily expose Web APIs
  // such as atob or TextDecoder. Decode using only standard JavaScript.
  function decodeResponse(value) {
    const input=String(value||'').replace(/\s/g,'');
    if (!input || /^HIER_BASE64_/.test(input) || /^Base64[-‑]?codiert$/i.test(input))
      throw Error('Q1: Die magische Variable „Base64-codiert“ fehlt in Skript 2.');
    const encoded=input.replace(/-/g,'+').replace(/_/g,'/');
    const raw=encoded.replace(/=+$/,'');
    if (encoded.length>500000 || !/^[A-Za-z0-9+/]+={0,2}$/.test(encoded) ||
        raw.length%4===1 || (encoded.includes('=') && encoded.length%4!==0))
      throw Error('Q2: Die übergebene Antwort ist kein gültiges Base64.');
    const alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
    const bytes=[];
    let buffer=0,bits=0;
    for (const c of raw) {
      buffer=(buffer<<6)|alphabet.indexOf(c);bits+=6;
      if(bits>=8){bits-=8;bytes.push((buffer>>bits)&255);buffer&=(1<<bits)-1;}
    }
    if(buffer!==0) throw Error('Q2: Die Base64-Antwort ist unvollständig.');
    // Accept UTF-8 and UTF-16 text, including a BOM if Shortcuts adds one.
    const le=bytes[0]===255&&bytes[1]===254 || bytes[1]===0&&bytes[3]===0&&bytes[5]===0;
    const be=bytes[0]===254&&bytes[1]===255 || bytes[0]===0&&bytes[2]===0&&bytes[4]===0;
    let decoded='';
    try {
      if(le||be){
        if(bytes.length%2)throw Error('odd UTF-16 length');
        for(let i=0;i<bytes.length;i+=2)decoded+=String.fromCharCode(le?bytes[i]|bytes[i+1]<<8:bytes[i]<<8|bytes[i+1]);
      }else{
        decoded=decodeURIComponent(bytes.map(b=>'%'+b.toString(16).padStart(2,'0')).join(''));
      }
    } catch (_) { throw Error('Q3: Base64 ist angekommen, der Text konnte aber nicht decodiert werden.'); }
    return decoded.replace(/^\uFEFF/,'').trim();
  }
  // A short ASCII packet survives rich-text wrappers, Markdown and most
  // model formatting changes without depending on complete JSON or quotation marks.
  function parsePacket(value, nonce){
    const re=/WRQ1\s*:\s*([a-z0-9]{5,64})\s*:\s*((?:q\d{1,2}\s*=\s*\d{1,2}\s*[HU]\s*,\s*)*q\d{1,2}\s*=\s*\d{1,2}\s*[HU])\s*:\s*END\b/gi;
    const matches=Array.from(value.matchAll(re));
    if(!matches.length)return null;
    const current=matches.filter(m=>!nonce||m[1]===nonce);
    if(!current.length)throw Error('Q5: Die KI-Antwort gehört nicht eindeutig zu diesem Quiz. Bitte erneut versuchen.');
    const unique=new Set(current.map(m=>m[1]+':'+m[2].replace(/\s/g,'').toUpperCase()));
    if(unique.size!==1)throw Error('Q4: Die KI-Antwort enthält widersprüchliche Antwortlisten.');
    const m=current[0];
    const answers=m[2].split(',').map(part=>{
      const a=part.trim().match(/^q(\d{1,2})\s*=\s*(\d{1,2})\s*([HU])$/i);
      return {id:'q'+Number(a[1]),choice:Number(a[2])||null,confidence:a[3].toUpperCase()==='H'&&Number(a[2])>0?'hoch':'unsicher'};
    });
    return {token:m[1],answers};
  }
  function parseResponse(value, nonce){
    const packet=parsePacket(value,nonce);
    if(packet)return packet;
    let source=value;
    // The model/Shortcuts may wrap the JSON in a Markdown fence or JSON string.
    for(let i=0;i<3;i++){
      source=source.trim().replace(/^\uFEFF/,'').replace(/^\x60\x60\x60(?:json)?\s*/i,'').replace(/\s*\x60\x60\x60$/,'').trim();
      let parsed;
      try{ parsed=JSON.parse(source); }
      catch(_){
        const start=source.indexOf('{'),end=source.lastIndexOf('}');
        if(start<0||end<=start||start===0&&end===source.length-1)
          throw Error('Q4: Die KI-Antwort ist angekommen, aber kein vollständiges JSON.');
        try{parsed=JSON.parse(source.slice(start,end+1));}
        catch(_){throw Error('Q4: Die KI-Antwort ist angekommen, aber kein vollständiges JSON.');}
      }
      if(typeof parsed==='string'){source=parsed;continue;}
      return parsed;
    }
    throw Error('Q4: Die KI-Antwort enthält keinen lesbaren Antwortcode.');
  }
  try {
    try{state=JSON.parse(stateNode?.textContent||'null');}
    catch(_){throw Error('Q0: Die gespeicherten Quizfragen konnten nicht gelesen werden. Bitte Quizy erneut starten.');}
    if (!state?.questions?.length) throw Error('Q0: Keine eindeutig erkannten Fragen. Starte die Quiz-Hilfe auf der geöffneten Frage erneut.');
    decodedText=decodeResponse(BASE64);
    output = parseResponse(decodedText,state.nonce);
    if (!output || typeof output!=='object' || !Array.isArray(output.answers)) throw Error('Q4: Die KI-Antwort enthält keine Antwortliste.');
    if (output.token !== state.nonce) throw Error('Q5: Die KI-Antwort gehört nicht eindeutig zu diesem Quiz. Bitte erneut versuchen.');
  } catch (e) {
    notice(/^Q[0-5]:/.test(e.message||'') ? e.message.replace('kein vollständiges JSON','kein lesbarer Antwortcode') : 'Q6: Unerwarteter Fehler beim Lesen der KI-Antwort.', /^Q4:/.test(e.message||'')?decodedText:'');
    completion('WinRadar: Keine Antwortkarte angezeigt.');
    return;
  }
  const docs = [document];
  for (const f of document.querySelectorAll('iframe')) { try { if (f.contentDocument && f.contentWindow.location.origin===location.origin) docs.push(f.contentDocument); } catch (_) {} }
  let shown = 0;
  const answers = new Map(), duplicates = new Set();
  for (const a of output.answers) {
    if (!a || typeof a.id !== 'string') continue;
    if (answers.has(a.id)) duplicates.add(a.id); else answers.set(a.id,a);
  }
  for (const q of state.questions) {
    if (!q || !/^q\d+$/.test(q.id) || !Array.isArray(q.options)) continue;
    const box = docs.map(d=>Array.from(d.querySelectorAll('['+ATTR+']')).find(e=>e.getAttribute(ATTR)===q.marker)).find(Boolean);
    if (!box || !norm(box.textContent).includes(q.question)) continue;
    const a = duplicates.has(q.id)?null:answers.get(q.id);
    const valid = a && Number.isInteger(a.choice) && a.choice>=1 && a.choice<=q.options.length;
    const certain = valid && a.confidence==='hoch';
    const doc = box.ownerDocument;
    const card = doc.createElement('div'); card.setAttribute('data-winradar-quiz-card',''); card.setAttribute('role','note');
    card.style.cssText='display:block!important;box-sizing:border-box!important;margin:10px 0!important;position:relative!important;z-index:1!important;max-width:100%!important;text-align:left!important;';
    const shadow = card.attachShadow ? card.attachShadow({mode:'open'}) : card;
    const contents = doc.createElement('div');
    contents.style.cssText='box-sizing:border-box;background:#e5f1e9;color:#20392e;border:1px solid #abcbb7;border-radius:14px;padding:12px 14px;font:15px/1.45 system-ui,-apple-system,sans-serif;box-shadow:0 3px 12px #20392e12;text-align:left;';
    const head=doc.createElement('div');head.style.cssText='display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:12px;font-weight:650;';
    const title=doc.createElement('span');title.textContent='✦ WinRadar Quiz-Hilfe · '+(certain?'Vorschlag':valid?'Unsicher':'Keine sichere Lösung');head.appendChild(title);
    const close=doc.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label','Quiz-Hilfe für diese Frage schließen');close.style.cssText='border:0;background:transparent;color:inherit;padding:0 6px;font:22px system-ui;cursor:pointer';close.addEventListener('click',()=>card.remove());head.appendChild(close);contents.appendChild(head);
    const answer=doc.createElement('strong');answer.textContent=valid?q.options[a.choice-1]:'Bitte Lösungshinweis prüfen';answer.style.cssText='display:block;font-size:19px;margin:6px 0;overflow-wrap:anywhere;';contents.appendChild(answer);
    if (valid && typeof a.reason==='string' && a.reason.trim()) {
      const reason=doc.createElement('div');reason.textContent=a.reason.trim().slice(0,240);reason.style.cssText='font-size:13px;overflow-wrap:anywhere;';contents.appendChild(reason);
    }
    if(q.hint){
      try {const u=new URL(q.hint);if(['http:','https:'].includes(u.protocol)&&!u.username&&!u.password){
        const link=doc.createElement('a');link.textContent='Lösungshinweis öffnen ↗';link.href=u.href;link.target='_blank';link.rel='noopener noreferrer';link.style.cssText='display:inline-block;margin-top:8px;color:#234e39;font-weight:600;text-decoration:underline;font-size:13px';contents.appendChild(link);
      }}catch(_){}
    }
    shadow.appendChild(contents);
    // Attach to the actual question block: its visibility automatically follows the site's Next/Back buttons.
    const firstOption=Array.from(box.querySelectorAll('input[type="radio"],[role="radio"]'))[0];
    const optionBlock=firstOption?.closest('ul,ol,[role="radiogroup"],.radio,.answers');
    let insertion=optionBlock;
    while(insertion && insertion.parentElement!==box && insertion.parentElement && box.contains(insertion.parentElement)) insertion=insertion.parentElement;
    if(insertion && insertion.parentElement===box) box.insertBefore(card,insertion); else box.appendChild(card);
    // If a dynamic quiz replaces the question or its choices in the same container, discard the stale hint.
    const check = () => {
      if(!card.isConnected) { observer.disconnect(); return; }
      const text=norm(box.textContent);
      if(!text.includes(q.question)||!q.options.every(t=>text.includes(t))) { observer.disconnect();card.remove(); }
    };
    const observer = new MutationObserver(check);observer.observe(box,{subtree:true,childList:true,characterData:true});
    shown++;
  }
  stateNode.remove();
  if (!shown) notice('Die Seite hat sich geändert. Bitte Quiz-Hilfe bei der aktuellen Frage erneut starten.');
  completion(shown ? 'WinRadar: '+shown+' Antwortkarten angezeigt.' : 'WinRadar: Keine Antwortkarten angezeigt.');
})();
