"""Browser-only palette controls for the pinned Streamlit UI and its graph frame."""

# Use the existing Streamlit settings dialog so the grid, chart and all widgets
# use the same native palette. A theme change does not send a widget event.
THEME_BUTTON = r"""<!doctype html><html lang="ru"><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;font:14px system-ui,sans-serif}
button{border:1px solid #8290a0;border-radius:18px;background:transparent;color:inherit;padding:5px 13px;cursor:pointer;font:inherit}
button:focus-visible{outline:2px solid #b73454;outline-offset:-2px}small{margin-left:8px;color:inherit}
</style><button type="button" aria-label="Открыть настройки темы экрана">◐　Тема экрана</button><small role="status"></small>
<script>
const btn=document.querySelector("button"), note=document.querySelector("small");
let doc, app;
try {doc=window.parent.document;app=doc.querySelector('[data-testid="stApp"]');}catch(e){}
function sync(){if(app)document.body.style.color=getComputedStyle(app).color;}
// Streamlit 1.45.1 renders the chooser in a portal outside the dialog.
// Keep its option IDs, values, React nodes and callbacks intact.
const labels=new Map([
 ["Settings","Настройки"],
 ["Development","Для разработчика"],
 ["Run on save","Обновлять при сохранении"],
 ["Automatically updates the app when the underlying code is updated.",
  "После сохранения кода приложение обновится автоматически."],
 ["Appearance","Внешний вид"],
 ["Wide mode","Широкий режим"],
 ["Turn on to make this app occupy the entire width of the screen.",
  "Рабочая область занимает всю ширину окна."],
 ["Choose app theme, colors and fonts","Тема оформления"],
 ["Use system setting","Как в системе"],
 ["Light","Светлая"], ["Dark","Тёмная"], ["Custom Theme","Тема Хантерилки"],
 ["Edit active theme","Изменить текущую тему"],
 ["Changes made to the active theme will exist for the duration of a session. To discard changes and recover the original theme, refresh the page.",
  "Изменения действуют до конца сеанса. Чтобы вернуть исходную тему, обновите страницу."],
 ["Primary color","Цвет акцента"],
 ["Primary accent color for interactive elements.","Цвет кнопок и других активных элементов."],
 ["Background color","Основной фон"],
 ["Background color for the main content area.","Фон рабочей области."],
 ["Secondary background color","Дополнительный фон"],
 ["Background color used for the sidebar and most interactive widgets.",
  "Фон боковой панели и большинства элементов управления."],
 ["Text color","Цвет текста"], ["Color used for almost all text.","Основной цвет текста."],
 ["To save your changes, copy your custom theme into the clipboard and paste it into the",
  "Чтобы сохранить изменения, скопируйте настройки темы и вставьте их в раздел"],
 ["section of your","файла"], ["file.","."],
 ["Copy theme to clipboard","Скопировать настройки темы"], ["Copied to clipboard","Настройки скопированы"],
 ["Close","Закрыть"], ["Close modal","Закрыть окно"],
 ["Open dropdown","Открыть список"], ["Select...","Выберите тему"],
 ["Rerun","Перезапустить"], ["Print","Печать"], ["About","О приложении"],
 ["Developer options","Для разработчика"], ["Clear cache","Очистить кеш"],
 ["Get help","Справка"], ["Report a bug","Сообщить об ошибке"],
 ["Save a snapshot","Сохранить снимок"], ["Record a screencast","Записать видео с экрана"]
]);
function translate(root){
 const nodes=doc.createTreeWalker(root,NodeFilter.SHOW_TEXT);
 while(nodes.nextNode()){
  const node=nodes.currentNode, raw=node.data.trim();
  const translated=labels.get(raw.replace(/\s+/g," "));
  if(translated)node.data=translated==="." ? "." : node.data.replace(raw,translated);
 }
 for(const el of root.querySelectorAll("[title],[aria-label]")){
  for(const attr of ["title","aria-label"]){
   const key=el.getAttribute(attr);
   if(labels.has(key))el.setAttribute(attr,labels.get(key));
  }
 }
}
function localize(){
 const menu=doc.querySelector('[data-testid="stMainMenuList"]');
 if(menu)translate(menu);
 const modal=doc.querySelector('input[name="wideMode"],[data-testid="stThemeCreatorDialog"]')?.closest('[data-testid="stDialog"]');
 if(!modal)return;
 translate(modal);
 doc.querySelectorAll('[data-testid="stSelectboxVirtualDropdown"],[role="tooltip"],[data-baseweb="tooltip"]').forEach(translate);
}
if(app){
 sync();localize();
 const palette=new MutationObserver(sync), settings=new MutationObserver(localize);
 palette.observe(app,{attributes:true});
 settings.observe(doc.body,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:["title","aria-label"]});
 window.addEventListener("pagehide",()=>{palette.disconnect();settings.disconnect();},{once:true});
}
btn.onclick=()=>{
 const menu=doc&&doc.querySelector('[data-testid="stMainMenu"] button,button[data-testid="stMainMenu"],[data-testid="stMainMenu"]');
 if(!menu){note.textContent="Меню ⋮ → Настройки → Тема оформления";return;}
 menu.click();
 let i=0;const find=()=>{const item=[...doc.querySelectorAll('[data-testid="stMainMenuList"] li,[role="menuitem"],ul li,button')].find(el=>/^Settings(?:\s|$)|^Настройки(?:\s|$)/i.test(el.innerText.trim()));
 if(item){item.click();note.textContent="";}else if(++i<20)setTimeout(find,40);else note.textContent="Меню ⋮ → Настройки → Тема оформления";};find();
};
</script></html>"""

# The graph is an inline document served by this application. Native Streamlit
# edits its root on palette changes; keep the original vis datasets, positions
# and selections and update only display properties.
GRAPH_THEME = """<style>
html[data-palette=light] body{background:#fff!important;color:#18283d}
html[data-palette=light] #mynetwork{background:#fff!important}
html[data-palette=light] #graph-tools button{background:#fff;color:#23384b;border-color:#92a2b3}
html[data-palette=light] #graph-tools button:hover{background:#e9f0f6}
html[data-palette=light] #graph-hint{color:#43556a}
html[data-palette=light] #edge-detail{background:#fff;border-color:#8799aa;color:#162737}
</style><script>
(()=>{
 const map={"#dce8fa":"#26384c","#402233":"#f7dfe7","#162438":"#e7eef3","#ff617d":"#a42145","#52637b":"#587085","#55303e":"#f5c9d7","#ffabbb":"#881939","#f3e9ef":"#272232","#8c9eb5":"#35465a","#f8c473":"#875200","#465871":"#53667a"};
 const recolor=(v,light)=>typeof v==="string"?(light&&map[v]||v):v&&typeof v==="object"?Object.fromEntries(Object.entries(v).map(([k,n])=>[k,recolor(n,light)])):v;
 const ns=nodes.get().map(n=>({id:n.id,color:n.color,font:n.font})), es=edges.get().map(e=>({id:e.id,color:e.color}));
 let app;try{app=window.parent.document.querySelector('[data-testid="stApp"]');}catch(e){}
 let current; const media=matchMedia("(prefers-color-scheme: dark)");
 function sync(){const rgb=app&&getComputedStyle(app).backgroundColor.match(/[0-9.]+/g);
 const light=rgb?(.2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]>140):!media.matches;
 if(light===current)return;current=light;document.documentElement.dataset.palette=light?"light":"dark";
 nodes.update(ns.map(n=>({id:n.id,color:recolor(n.color,light),font:recolor(n.font,light)})));
 edges.update(es.map(e=>({id:e.id,color:{...recolor(e.color,light),opacity:light&&e.color.opacity<1?.85:e.color.opacity}})));
 network.setOptions({edges:{font:{color:light?"#732037":"#ffc2cf",strokeColor:light?"#ffffff":"#0a1422"}}});network.redraw();}
 sync();if(app)new MutationObserver(sync).observe(app,{attributes:true});media.addEventListener("change",sync);
})();
</script>"""
