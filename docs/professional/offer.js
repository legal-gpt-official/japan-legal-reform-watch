/* Fail closed. This page must never advertise enabled features from a flag alone. */
(function(){
 "use strict";
 const config=window.JLRW_ALERTS_CONFIG||{};
 const allowed=["daily-en.html","daily-ja.html","daily-zh-Hans.html","jlrw-2026-10-all-briefing.pdf","jlrw-2026-10-all-action-register.xlsx"];
 const expected={
  "daily-en.html":"aae9a749801c0b397b8f820809a8f596edffa74be71eecfecd3c69e1a1062aed",
  "daily-ja.html":"b4f0cb35d3e0cdc8261afa6c629cd6c313f49e2410c3fb147493804e86146f5d",
  "daily-zh-Hans.html":"62e6f71557638a2bad43a1fd9fcf4c141169fccd84aba14c8fe9f976420fb399",
  "jlrw-2026-10-all-briefing.pdf":"99f264eadae78ca964307ca9bfeec2af0be71e2a88e450491afd715350957d6d",
  "jlrw-2026-10-all-action-register.xlsx":"df1032f72dc53a1e1c0d6d1cde1613a9804ee90be2ca44824f1f3b2b615d5bae"
 };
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
   // Each configured link must be a distinct, canonical Payment Link.
   // Only our allowlisted locale is appended; no prefill or tracking values.
   if(url.search||url.hash)return "";
   url.searchParams.set("locale",locale[lang]);return url.href;
  }catch(e){return "";}
 }
 async function enable(){
  if(config.professionalEnabled!==true)return;
  // File list is fixed; it must come from the hash-checked staging procedure.
  const response=await fetch("./samples/sample-index.json",{cache:"no-store",credentials:"same-origin"});
  if(!response.ok)return;
  const index=await response.json();
  if(index.schema_version!==1||index.snapshot!=="2026-11-30"||index.report_month!=="2026-10"||
     !Array.isArray(index.files)||index.files.length!==allowed.length||!index.sha256||
     index.review_commit!=="f37182fc538af6fa1d93c2396dcff4a9b233f5dc"||
     !allowed.every(n=>index.files.includes(n)&&index.sha256[n]===expected[n]))return;
  const links=[], samples=[], seenLanguages=new Set();
  const status=document.getElementById("release-status");
  const reveal=[...document.querySelectorAll("[data-launch-only],[data-sample-only]")];
  const preview=[...document.querySelectorAll("[data-preview-only]")];
  if(!status||!reveal.length||!preview.length)return;
  for(const section of document.querySelectorAll("section[lang]")){
   const lang=section.lang;
   if(!Object.hasOwn(locale,lang)||seenLanguages.has(lang))return;
   seenLanguages.add(lang);
   const plans=new Set(), names=new Set();
   for(const link of section.querySelectorAll("[data-checkout]")){
    const plan=link.dataset.checkout;
    if(link.tagName!=="A"||!["monthly","yearly"].includes(plan)||plans.has(plan))return;
    const url=checkout(lang,plan);
    if(!url)return;
    plans.add(plan);
    links.push([link,url]);
   }
   for(const link of section.querySelectorAll("[data-sample]")){
    const name=link.dataset.sample;
    if(link.tagName!=="A"||!allowed.includes(name)||names.has(name))return;
    names.add(name);
    samples.push([link,"./samples/"+name]);
   }
   if(plans.size!==2||names.size!==allowed.length)return;
  }
  if(seenLanguages.size!==3)return;
  if(links.length!==6||new Set(links.map(([,url])=>new URL(url).pathname)).size!==6)return;
  if(samples.length!==3*allowed.length||
     document.querySelectorAll("[data-checkout]").length!==links.length||
     document.querySelectorAll("[data-sample]").length!==samples.length)return;
  // Validate the entire DOM and manifest before changing any offer link.
  for(const [link,url] of links){link.href=url;link.rel="noopener noreferrer";}
  for(const [link,url] of samples)link.href=url;
  for(const el of reveal)el.hidden=false;
  for(const el of preview)el.hidden=true;
  status.hidden=true;
  // Reuse the approved cookieless page-view loader only on the enabled,
  // sample-index-verified offer; preview traffic must not count as live offers.
  // A page view is not a checkout event or evidence of a paid subscription.
  const analytics=document.createElement("script");
  analytics.src="../analytics.js?v=analytics-20261006";
  document.head.appendChild(analytics);
 }
 enable().catch(()=>{}); // network/config error keeps the entire preview inactive
})();
