/* WorkThis: dark mode + accessibility menu.
   Loaded in <head> so saved preferences apply before the page paints (no flash). */
(function(){
 var KEY="wt_a11y",root=document.documentElement;
 var D={theme:"",size:0,spacing:0,font:0,links:0,contrast:0,motion:0};
 var P=load();
 function load(){try{return Object.assign({},D,JSON.parse(localStorage.getItem(KEY)||"{}"))}catch(e){return Object.assign({},D)}}
 function store(){try{localStorage.setItem(KEY,JSON.stringify(P))}catch(e){}}
 var mq=window.matchMedia?matchMedia("(prefers-color-scheme: dark)"):null;
 var isDark=function(){return P.theme?P.theme==="dark":!!(mq&&mq.matches)};
 function flag(n,on,v){on?root.setAttribute("data-"+n,v):root.removeAttribute("data-"+n)}
 function apply(){
  root.setAttribute("data-theme",isDark()?"dark":"light");
  flag("size",P.size>0,String(P.size));
  flag("spacing",P.spacing,"wide");
  flag("font",P.font,"readable");
  flag("links",P.links,"on");
  flag("contrast",P.contrast,"high");
  flag("motion",P.motion,"reduce");
 }
 apply();
 if(mq&&mq.addEventListener)mq.addEventListener("change",function(){if(!P.theme){apply();sync()}});

 /* Screen-reader announcements, used by app.js */
 var live;
 window.announce=function(msg){if(!live)return;live.textContent="";setTimeout(function(){live.textContent=msg},50)};

 var MOON='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 019.5 4a8 8 0 1010.5 10.5z"/></svg>';
 var SUN='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
 var A11Y='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="4.5" r="1.8"/><path d="M5 8.5l7 1.5 7-1.5M12 10v4.5M9 21l3-6.5 3 6.5"/></svg>';

 var themeBtn,a11yBtn,panel;
 function sync(){
  if(themeBtn){var d=isDark();themeBtn.setAttribute("aria-pressed",d);themeBtn.querySelector(".state").textContent=d?"On":"Off";themeBtn.firstChild.outerHTML=d?SUN:MOON}
  if(panel){
   panel.querySelectorAll("[data-size]").forEach(function(b){b.setAttribute("aria-pressed",String(+b.dataset.size===P.size))});
   panel.querySelectorAll("[data-opt]").forEach(function(c){c.checked=!!P[c.dataset.opt]});
  }
 }
 function setPanel(open){
  panel.hidden=!open;a11yBtn.setAttribute("aria-expanded",open);
  if(open)panel.querySelector("h2").focus();else a11yBtn.focus();
 }
 function build(){
  var body=document.body,main=document.getElementById("main"),nav=document.querySelector("nav");
  if(main)main.setAttribute("tabindex","-1");

  var skip=document.createElement("a");skip.className="skip";skip.href="#main";skip.textContent="Skip to main content";
  skip.addEventListener("click",function(e){if(main){e.preventDefault();main.focus()}});
  body.insertBefore(skip,body.firstChild);

  live=document.createElement("div");live.className="sr";live.setAttribute("role","status");live.setAttribute("aria-live","polite");body.appendChild(live);

  var admin=body.classList.contains("admin");   /* the admin console is always dark */
  var tools=document.createElement("div");tools.className="tools"+(nav?"":" float");
  tools.innerHTML=(admin?"":'<button type="button" class="tbtn" id="wt-theme" aria-pressed="false">'+MOON+'<span class="lbl">Dark mode</span><span class="state" aria-hidden="true"></span></button>')+
   '<button type="button" class="tbtn" id="wt-a11y-btn" aria-expanded="false" aria-controls="wt-a11y">'+A11Y+'<span class="lbl">Accessibility</span></button>';
  if(nav){var out=document.getElementById("logout");nav.insertBefore(tools,out||null)}else body.appendChild(tools);

  panel=document.createElement("div");panel.id="wt-a11y";panel.className="panel";panel.setAttribute("role","dialog");panel.setAttribute("aria-labelledby","wt-a11y-h");panel.hidden=true;
  panel.innerHTML='<div class="phead"><h2 id="wt-a11y-h" tabindex="-1">Accessibility</h2><button type="button" class="pclose" aria-label="Close accessibility settings">&times;</button></div>'+
   '<fieldset><legend>Text size</legend><div class="segs">'+
   '<button type="button" data-size="0" aria-label="Default text size" aria-pressed="true" style="font-size:.875rem">A</button>'+
   '<button type="button" data-size="1" aria-label="Large text size" aria-pressed="false" style="font-size:1.0625rem">A</button>'+
   '<button type="button" data-size="2" aria-label="Largest text size" aria-pressed="false" style="font-size:1.25rem">A</button></div></fieldset>'+
   [["contrast","High contrast"],["motion","Pause animations"],["font","Easy-to-read font"],["spacing","Wider text spacing"],["links","Underline links"]].map(function(o){
    return '<label class="opt"><input type="checkbox" data-opt="'+o[0]+'">'+o[1]+'</label>'}).join("")+
   '<button type="button" class="btn ghost" id="wt-a11y-reset">Reset options</button>';
  body.appendChild(panel);
  themeBtn=document.getElementById("wt-theme");a11yBtn=document.getElementById("wt-a11y-btn");
  sync();

  if(themeBtn)themeBtn.addEventListener("click",function(){P.theme=isDark()?"light":"dark";store();apply();sync();announce("Dark mode "+(isDark()?"on":"off"))});
  a11yBtn.addEventListener("click",function(e){e.stopPropagation();setPanel(panel.hidden)});
  panel.addEventListener("click",function(e){
   e.stopPropagation();
   var t=e.target;
   if(t.closest(".pclose")){setPanel(false);return}
   var s=t.closest("[data-size]");if(s){P.size=+s.dataset.size;store();apply();sync();return}
   if(t.id==="wt-a11y-reset"){var th=P.theme;P=Object.assign({},D,{theme:th});store();apply();sync();announce("Accessibility options reset")}
  });
  panel.addEventListener("change",function(e){var o=e.target.dataset.opt;if(!o)return;P[o]=e.target.checked?1:0;store();apply()});
  document.addEventListener("keydown",function(e){if(e.key==="Escape"&&!panel.hidden)setPanel(false)});
  document.addEventListener("click",function(){if(!panel.hidden){panel.hidden=true;a11yBtn.setAttribute("aria-expanded","false")}});
 }
 if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",build);else build();
})();
