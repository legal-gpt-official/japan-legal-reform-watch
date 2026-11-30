/* Fail closed. This page must never advertise enabled features from a flag alone. */
(function(){
 "use strict";
 const config=window.JLRW_ALERTS_CONFIG||{};
 const allowed=["daily-en.html","daily-ja.html","daily-zh-Hans.html","jlrw-2026-10-all-briefing.pdf","jlrw-2026-10-all-action-register.xlsx"];
 const locale={en:"en",ja:"ja","zh-Hans":"zh"};
 const ids={en:"en",ja:"ja","zh-Hans":"zh"};
 const params=new URLSearchParams(location.search);
 const selected=params.get("lang");
 if(Object.hasOwn(ids,selected)){
  document.documentElement.lang=selected;
  document.getElementById(ids[selected]).scrollIntoView();
 }
 function checkout(lang,plan){
  const links=lang==="en"?config.checkoutLinks:(config.localizedCheckoutLinks||{})[lang];
  try{
   const url=new URL(links&&links[plan]);
   if(url.protocol!=="https:"||url.host!=="buy.stripe.com"||url.username||url.password||!/^\/[A-Za-z0-9]+$/.test(url.pathname))return "";
   url.hash="";url.searchParams.set("locale",locale[lang]);return url.href;
  }catch(e){return "";}
 }
 async function enable(){
  if(config.professionalEnabled!==true)return;
  // File list is fixed; it must come from the hash-checked staging procedure.
  const response=await fetch("./samples/sample-index.json",{cache:"no-store",credentials:"same-origin"});
  if(!response.ok)return;
  const index=await response.json();
  if(index.schema_version!==1||index.snapshot!=="2026-11-30"||index.report_month!=="2026-10"||
     !Array.isArray(index.files)||index.files.length!==allowed.length||!allowed.every(n=>index.files.includes(n)))return;
  const links=[];
  for(const section of document.querySelectorAll("section[lang]")){
   const lang=section.lang;
   if(!Object.hasOwn(locale,lang))return;
   for(const link of section.querySelectorAll("[data-checkout]")){
    const url=checkout(lang,link.dataset.checkout);
    if(!url)return;
    links.push([link,url]);
   }
  }
  if(links.length!==6)return;
  for(const [link,url] of links){link.href=url;link.rel="noopener noreferrer";}
  for(const link of document.querySelectorAll("[data-sample]")){
   if(allowed.includes(link.dataset.sample))link.href="./samples/"+link.dataset.sample;
  }
  for(const el of document.querySelectorAll("[data-launch-only],[data-sample-only]"))el.hidden=false;
  for(const el of document.querySelectorAll("[data-preview-only]"))el.hidden=true;
  document.getElementById("release-status").hidden=true;
 }
 enable().catch(()=>{}); // network/config error keeps the entire preview inactive
})();
