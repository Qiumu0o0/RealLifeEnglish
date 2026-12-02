import {spawn} from 'node:child_process';
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root=path.resolve(import.meta.dirname,'..');
const output=path.join(root,'android/app/build');
await fs.mkdir(output,{recursive:true});
const browser=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',[
  '--headless','--disable-gpu','--disable-background-networking','--no-first-run',
  '--remote-debugging-port=0','--user-data-dir='+path.join(output,'smoke-profile-'+Date.now())
],{windowsHide:true,stdio:['ignore','ignore','pipe']});
let socket;
try {
  const address=await new Promise((resolve,reject)=>{
    const timeout=setTimeout(()=>reject(Error('Browser start timeout')),15000);
    browser.on('error',reject);
    browser.stderr.on('data',chunk=>{const match=chunk.toString().match(/DevTools listening on (ws:\/\/\S+)/);if(match){clearTimeout(timeout);resolve(match[1]);}});
  });
  socket=new WebSocket(address);
  await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
  let counter=0;const pending=new Map(),events=[];
  socket.onmessage=event=>{
    const message=JSON.parse(event.data);
    if(message.id){const request=pending.get(message.id);if(request){pending.delete(message.id);message.error?request.reject(Error(message.error.message)):request.resolve(message.result);}}
    else events.push(message);
  };
  function send(method,params={},sessionId){return new Promise((resolve,reject)=>{const id=++counter;pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params,sessionId}));});}
  const {targetId}=await send('Target.createTarget',{url:'about:blank'});
  const {sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
  await send('Page.enable',{},sessionId);
  if(process.argv.includes('--apk')){
    await send('Network.enable',{},sessionId);
    await send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0},sessionId);
    await send('Network.setBlockedURLs',{urls:['*images/*']},sessionId);
    await send('Page.addScriptToEvaluateOnNewDocument',{source:'window.AndroidApp={getImageData:function(){throw Error("Native image bridge disabled for offline test");}};'},sessionId);
  }
  if(process.env.LEGACY_WEBVIEW){
    await send('Page.addScriptToEvaluateOnNewDocument',{source:'Array.prototype.flatMap=undefined;Element.prototype.replaceChildren=undefined;'},sessionId);
  }
  if(process.env.MOCK_NATIVE){
    await send('Page.addScriptToEvaluateOnNewDocument',{source:'window.AndroidApp={checkUpdates:function(){}};'},sessionId);
  }
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true},sessionId);
  const apkEntry=process.argv.includes('--apk')?(await fs.readFile(path.join(root,'android/app/build/apk-assets-path.txt'),'utf8')).trim():null;
  await send('Page.navigate',{url:pathToFileURL(process.env.APP_TEST_HTML||apkEntry||path.join(root,'index.html')).href},sessionId);
  async function evaluate(expression){const result=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true},sessionId);if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));return result.result.value;}
  const deadline=Date.now()+10000;
  while(!events.some(e=>e.sessionId===sessionId&&e.method==='Page.loadEventFired')){
    if(Date.now()>deadline)throw Error('Page load timeout');
    await new Promise(resolve=>setTimeout(resolve,50));
  }
  async function waitCard(){await evaluate('new Promise(function(resolve,reject){var end=Date.now()+8000;var timer=setInterval(function(){if(document.getElementById("word").textContent){clearInterval(timer);resolve(true);}else if(Date.now()>end){clearInterval(timer);reject(Error("Card load timeout"));}},20);})');}
  await waitCard();
  await evaluate('new Promise(function(resolve,reject){var image=document.querySelector("#card-picture img");if(!image)return reject(Error("Missing card image"));if(image.complete)return image.naturalWidth?resolve(true):reject(Error("Broken card image"));image.addEventListener("load",function(){resolve(true);},{once:true});image.addEventListener("error",function(){reject(Error("Broken card image"));},{once:true});})');
  const first=await evaluate('({ready:window.APP_READY,options:document.getElementById("category").options.length,count:document.getElementById("count").textContent,width:innerWidth,scroll:document.documentElement.scrollWidth,link:document.getElementById("product-link").href,card:document.getElementById("card").getBoundingClientRect().height})');
  if(!first.ready)throw Error('Application did not initialize');
  const wordBeforeCredit=await evaluate('document.getElementById("word").textContent');
  await evaluate('document.querySelector("#card-picture summary").click()');
  if(await evaluate('document.getElementById("word").textContent')!==wordBeforeCredit)throw Error('Image credit toggled the flashcard');
  await evaluate('document.querySelector("#card-picture details").open=false');
  if(first.options!==19||first.scroll>first.width)throw Error('Mobile layout or catalog mismatch: '+JSON.stringify(first));
  const screenshot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false},sessionId);
  await fs.writeFile(path.join(output,'mobile-smoke.png'),Buffer.from(screenshot.data,'base64'));
  await evaluate('document.getElementById("category").value="meat-seafood";document.getElementById("category").dispatchEvent(new Event("change"));');
  await waitCard();
  const second=await evaluate('({count:document.getElementById("count").textContent,word:document.getElementById("word").textContent,link:document.getElementById("product-link").href,card:document.getElementById("card").getBoundingClientRect().height})');
  if(!/^\d+ /.test(second.count)||!second.link.startsWith('https://www.coles.com.au/'))throw Error('Category Coles link failed');
  await evaluate('document.getElementById("tab-profile").click()');
  const profile=await evaluate('({hidden:document.getElementById("study-panel").hidden,update:document.getElementById("update").getBoundingClientRect().height,progress:document.getElementById("profile-progress").textContent,voice:document.getElementById("speech-voice").value,autoSpeak:document.getElementById("auto-speak").checked})');
  if(!profile.hidden||!profile.update||!profile.progress.includes('已掌握')||profile.voice!=="auto"||!profile.autoSpeak)throw Error('Profile navigation failed');
  const profileShot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false},sessionId);
  await fs.writeFile(path.join(output,'profile-smoke.png'),Buffer.from(profileShot.data,'base64'));
  await evaluate('document.getElementById("tab-words").click()');
  const pictures=await evaluate('({rows:document.querySelectorAll(".vocabulary-row").length,images:document.querySelectorAll(".vocabulary-row img").length,credits:document.querySelectorAll(".vocabulary-row .word-picture details").length})');
  if(pictures.rows!==pictures.images||pictures.rows!==pictures.credits)throw Error('Vocabulary image/credit coverage failed: '+JSON.stringify(pictures));
  await evaluate('document.querySelector(".category-group").open=true');
  await evaluate('document.querySelector(".category-group img").decode()');
  const wordShot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false},sessionId);
  await fs.writeFile(path.join(output,'vocabulary-images-smoke.png'),Buffer.from(wordShot.data,'base64'));
  const vocabulary=await evaluate('({hidden:document.getElementById("words-panel").hidden,groups:document.querySelectorAll(".category-group").length,summary:document.getElementById("vocabulary-summary").textContent})');
  if(vocabulary.hidden||vocabulary.groups<1||!vocabulary.summary.includes('个词条'))throw Error('Vocabulary navigation failed');
  await evaluate('document.getElementById("tab-study").click();document.querySelector(".word-token").click()');
  const dictionary=await evaluate('({hidden:document.getElementById("dictionary-overlay").hidden,word:document.getElementById("dictionary-word").textContent,phonetic:document.getElementById("dictionary-phonetic").textContent,meaning:document.getElementById("dictionary-meaning").textContent,speak:document.getElementById("dictionary-speak").getBoundingClientRect().height})');
  if(dictionary.hidden||!dictionary.word||!dictionary.phonetic||!dictionary.meaning||!dictionary.speak)throw Error('Word dictionary failed');
  await evaluate('document.getElementById("dictionary-close").click()');
  await evaluate('document.getElementById("tab-profile").click();document.body.dispatchEvent(new KeyboardEvent("keydown",{key:"2",bubbles:true}));document.getElementById("tab-study").click()');
  if(await evaluate('document.getElementById("word").textContent')!==second.word)throw Error('Profile shortcut changed study card');
  await evaluate(`
    document.getElementById('category').value='fruit-vegetables';document.getElementById('category').onchange();
    document.getElementById('search').value='apple';document.getElementById('search').oninput();
    document.querySelector('#list button').click();document.getElementById('remember').click();
    document.getElementById('category').value='meat-seafood';document.getElementById('category').onchange();
    document.getElementById('review').click();
    document.getElementById('search').value='  APPLE  ';document.getElementById('search').oninput();
    document.getElementById('search').parentElement.open=true;document.getElementById('search').scrollIntoView();
  `);
  const searchResults=await evaluate(`({first:document.querySelector('#list button').textContent,count:document.querySelectorAll('#list button').length,summary:document.getElementById('search-summary').textContent,width:innerWidth,scroll:document.documentElement.scrollWidth})`);
  if(!searchResults.first.startsWith('Apples →')||!searchResults.first.includes('已掌握')||searchResults.count<2||!searchResults.summary.includes('全部分类')||searchResults.scroll>searchResults.width)throw Error('Global search omitted/ranked the core Apple incorrectly: '+JSON.stringify(searchResults));
  const searchShot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false},sessionId);
  await fs.writeFile(path.join(output,'search-smoke.png'),Buffer.from(searchShot.data,'base64'));
  await send('Page.bringToFront',{},sessionId);
  await evaluate(`document.querySelector('#list button').focus();if(document.activeElement!==document.querySelector('#list button'))throw Error('Search result did not receive keyboard focus: '+document.activeElement.outerHTML.slice(0,300))`);
  await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13,text:'\r',unmodifiedText:'\r'},sessionId);
  await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Enter',code:'Enter',windowsVirtualKeyCode:13},sessionId);
  const searchedCard=await evaluate(`({word:document.getElementById('word').textContent,category:document.getElementById('category').value,position:document.getElementById('position').textContent,focused:document.activeElement.id,marks:JSON.parse(localStorage.getItem('real-life-english-fruit-v1')).marks,image:document.querySelector('#card-picture img')?.getAttribute('src').slice(0,50)})`);
  const appleRecord=await evaluate(`window.APP_CATALOG.categories.find(c=>c.id==='fruit-vegetables').words.find(w=>w.english==='Apples')`);
  if(searchedCard.word!=='Apples'||searchedCard.category!=='fruit-vegetables'||!searchedCard.position.includes('已掌握')||searchedCard.focused!=='card'||searchedCard.marks['apples::'+appleRecord.chinese]!=='known')throw Error('Search card navigation changed learning state: '+JSON.stringify(searchedCard));
  await evaluate(`document.getElementById('tab-words').click();document.getElementById('vocabulary-search').value='苹果';document.getElementById('vocabulary-search').oninput();document.querySelector('.vocabulary-open').click()`);
  if(await evaluate(`document.getElementById('study-panel').hidden||document.getElementById('word').textContent!=='Apples'`))throw Error('Vocabulary search result did not open the study card');
  await evaluate(`document.getElementById('tab-words').click();document.querySelector('.vocabulary-row img').click()`);
  if(await evaluate(`document.getElementById('study-panel').hidden||document.getElementById('word').textContent!=='Apples'`))throw Error('Vocabulary thumbnail did not open the study card');
  console.log('Global Apple search and keyboard/tap navigation:',JSON.stringify({searchResults,searchedCard}));
  await evaluate(`document.getElementById('search').value='ribs';document.getElementById('search').oninput();document.querySelector('#list button').click();`);
  await evaluate(`document.querySelector('#card-picture img').decode()`);
  const ribs=await evaluate(`({word:document.getElementById('word').textContent,embedded:document.querySelector('#card-picture img').src.startsWith('data:image/jpeg;base64,'),width:document.querySelector('#card-picture img').naturalWidth})`);
  if(ribs.word!=='Ribs'||!ribs.width||(process.argv.includes('--apk')&&(!ribs.embedded||ribs.width!==384)))throw Error('Ribs image failed: '+JSON.stringify(ribs));
  const ribsShot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false},sessionId);
  await fs.writeFile(path.join(output,'ribs-offline-smoke.png'),Buffer.from(ribsShot.data,'base64'));
  if(process.argv.includes('--apk')){
    const decoded=await evaluate(`(async()=>{const images=Object.values(window.APP_CATALOG.images);let next=0,count=0;await Promise.all(Array.from({length:8},async()=>{while(next<images.length){const source=images[next++],data=window.APP_IMAGE_DATA[source.file];if(!data)throw Error('Missing embedded image '+source.file);const img=new Image();img.src=data;await img.decode();if(!img.naturalWidth)throw Error('Empty embedded image');count++;}}));return count;})()`);
    if(decoded!==629)throw Error('Embedded image coverage mismatch: '+decoded);
    console.log('All 629 embedded pictures decoded offline, with asset URLs blocked and native image bridge disabled.');
  }
  console.log('Ribs image:',JSON.stringify(ribs));
  console.log('Real mobile browser:',JSON.stringify({first,second,profile,vocabulary,dictionary}));
  await send('Browser.close');
} finally {if(socket)socket.close();browser.kill();}
