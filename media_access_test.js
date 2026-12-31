const fs=require('fs');
let gum=[],gdm=[];
global.window={};
Object.defineProperty(global,"navigator",{value:{mediaDevices:{
  enumerateDevices:async()=>[{kind:'videoinput',deviceId:'c1',label:'Cam'},{kind:'audioinput',deviceId:'m1',label:'Mic'}],
  getUserMedia:async(c)=>{gum.push(c);
    if(c.video&&c.video.deviceId&&c.video.deviceId.exact)throw{name:'OverconstrainedError'};
    if(c.audio&&c.audio.deviceId&&c.audio.deviceId.exact)throw{name:'NotFoundError'};
    return{getTracks:()=>[]};},
  getDisplayMedia:async(c)=>{gdm.push(c);
    if(c.audio)throw{name:'NotFoundError',message:'no loopback'};
    return{getTracks:()=>[],getAudioTracks:()=>[]};}}}});
require('./electron/renderer/media_access.js');
const M=window.SCMedia;let ok=0,fail=0;const t=(n,v)=>v?ok++:(fail++,console.log('FAIL',n));
(async()=>{
  await M.getCamera('stale');t('camera stale exact falls back',gum.length>=2);
  gum=[];await M.getMic('stale');t('mic stale exact falls back',gum.length>=2);
  let selected='';const s=await M.getDisplay({captureSelect:async id=>selected=id},'window:1');
  t('display selects source',selected==='window:1');
  t('display audio failure retries video only',gdm.length===2&&gdm[1].audio===false&&!!s);
  const d=await M.listDevices();t('enumeration',d.cameras.length===1&&d.mics.length===1);
  t('arabic permission error',/إعدادات ويندوز/.test(M.explain({name:'NotAllowedError'},'camera')));
  t('arabic busy error',/مشغول/.test(M.explain({name:'NotReadableError'},'mic')));
  const main=fs.readFileSync('electron/main.js','utf8');
  t('display handler both sessions',main.includes('install(session.defaultSession)')&&main.includes('fromPartition(browserPartition)'));
  t('system picker darwin only',main.includes('useSystemPicker: process.platform === "darwin"'));
  t('loopback only requested win',main.includes('process.platform === "win32" && request && request.audio'));
  const live=fs.readFileSync('electron/renderer/v52_live.js','utf8');
  t('v52 screen picker',live.includes('captureSources')&&live.includes('اختار شاشة أو لعبة'));
  t('v52 mic independent',live.includes('تشغيل المايك')&&live.includes('getMic(micSel.value)'));
  t('v52 content',live.includes('ضيف محتوى من الجهاز')&&live.includes('fileInput.accept'));
  t('clear start broadcast',live.includes('v52l-start-broadcast')&&live.includes('🔴 بدء البث المباشر')&&live.includes('إنهاء البث'));
  const idx=fs.readFileSync('electron/renderer/index.html','utf8');
  t('helper loaded before broadcast',idx.indexOf('media_access.js')<idx.indexOf('big_batch.js'));
  t('movable panels saved',live.includes('LS_PANELS')&&live.includes('dragstart')&&live.includes('savePanels'));
  t('pro framelab parts',live.includes('المعاينة Preview')&&live.includes('البرنامج Program')&&live.includes('المشاهد الجاهزة')&&live.includes('جدولة البث الجاي')&&live.includes('إدارة المنصات'));
  console.log(`media access: ${ok} passed, ${fail} failed`);process.exit(fail?1:0);
})();
