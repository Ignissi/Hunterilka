'use strict';
const by=id=>document.getElementById(id);
function tag(name, label, parent){
  const n=document.createElement(name); n.textContent=label; parent.append(n); return n;
}
const patterns=[
 ['Кольцо','Переводы проходят через несколько счетов и возвращаются к исходному.',[[106,137],[250,60],[406,133],[255,216]],[[0,1],[1,2],[2,3],[3,0]]],
 ['Взаимная пара','Два счета отправляют деньги друг другу. Для поиска важен интервал между переводами.',[[125,139],[385,139]],[[0,1],[1,0]]],
 ['Транзитная цепочка','Деньги последовательно проходят через несколько промежуточных счетов.',[[54,169],[186,90],[325,167],[454,89]],[[0,1],[1,2],[2,3]]],
 ['Сбор','На один счет поступают переводы от нескольких отправителей.',[[120,59],[120,139],[120,219],[353,139]],[[0,3],[1,3],[2,3]]],
 ['Распределение','С одного счета деньги поступают нескольким разным получателям.',[[151,139],[392,59],[392,139],[392,219]],[[0,1],[0,2],[0,3]]],
 ['Сбор и распределение','Один счет сначала собирает переводы, а затем распределяет средства по другим счетам.',[[64,54],[64,137],[64,220],[255,137],[446,54],[446,137],[446,220]],[[0,3],[1,3],[2,3],[3,4],[3,5],[3,6]]],
 ['Разветвление и схождение','Переводы идут через разных посредников и поступают одному получателю.',[[69,135],[255,67],[255,205],[441,135]],[[0,1],[0,2],[1,3],[2,3]]]
];
let which=0;
function chart(step){
  which=(which+step+patterns.length)%patterns.length;
  const [name,desc,nodes,edges]=patterns[which],svg=by('network');
  by('family').textContent=name; by('explain').textContent=desc; by('counter').textContent='0'+(which+1)+' / 07';
  svg.setAttribute('aria-label',name+'. '+desc);
  let html='<defs><marker id="arrow" markerWidth="8" markerHeight="7" refX="7" refY="3.5" orient="auto" markerUnits="userSpaceOnUse" viewBox="0 0 8 7"><path d="M0 0L8 3.5L0 7Z" fill="#ed5027"/></marker></defs>';
  let bg=[[-4,53],[51,83],[138,22],[188,115],[182,189],[79,239],[0,195],[295,273],[332,155],[384,249],[471,204],[512,238],[509,75],[438,52],[333,8],[286,110],[15,255],[512,140],[195,270]];
  const pairs=[[0,1],[1,2],[2,3],[1,3],[3,4],[4,5],[3,15],[15,8],[8,9],[6,5],[5,16],[7,8],[7,9],[9,10],[10,11],[10,17],[12,13],[13,14],[14,15],[8,13],[13,17],[4,18],[4,8]];
  pairs.forEach(([i,j])=>{html+='<path d="M'+bg[i]+'L'+bg[j]+'" stroke="#cfd6d6" fill="none"/>'});
  nodes.forEach(([x,y],i)=>{let nearest=bg.slice().sort(([a,b],[c,d])=>Math.hypot(a-x,b-y)-Math.hypot(c-x,d-y));nearest.slice(0,2).forEach(n=>{html+='<path d="M'+[x,y]+'L'+n+'" stroke="#cbd2d4"/>'})});
  bg.forEach(([x,y])=>{html+='<circle cx="'+x+'" cy="'+y+'" r="4.3" fill="#bdc7c9" stroke="#f6f7f4" stroke-width="1.5"/>'});
  edges.forEach(([u,v],i)=>{
    const [x,y]=nodes[u],[a,b]=nodes[v],len=Math.hypot(a-x,b-y),dx=(a-x)/len,dy=(b-y)/len;
    const curved=which===1,midX=(x+a)/2,midY=(y+b)/2,vec=curved?' Q'+midX+' '+(midY-112*dx)+' ':' L';
    const offset=curved?16:0, advance=curved?21:28;
    const start=[x+dx*advance,y+dy*advance-dx*offset],end=[a-dx*advance,b-dy*advance-dx*offset];
    html+='<path d="M'+start+vec+end+'" stroke="#ed5027" stroke-width="2.8" marker-end="url(#arrow)" fill="none"/>';
    const cy=midY-(curved?64*dx:0);
    html+='<g transform="translate('+midX+' '+cy+')"><rect x="-25" y="-10" width="50" height="20" rx="5" fill="#fffdf9" stroke="#f7c4ac"/><text y="4" text-anchor="middle" fill="#b63a14" font-family="monospace" font-size="12" font-weight="bold">09:0'+(i+1)+'</text></g>';
  });
  nodes.forEach(([x,y],i)=>{const main=which===3||which===5?i===3:i===0;
    html+='<g transform="translate('+x+' '+y+')"><circle r="24" fill="'+(main?'#1e2b37':'#fff')+'" stroke="'+(main?'#1e2b37':'#354553')+'" stroke-width="1.8"/><text y="6" text-anchor="middle" font-size="18" font-weight="bold" fill="'+(main?'#fff':'#1e2b37')+'">'+String.fromCharCode(65+i)+'</text></g>';
  });
  svg.innerHTML=html;
}
by('prev').onclick=()=>chart(-1);by('next').onclick=()=>chart(1);chart(0);
const gallery=by('gallery'), viewer=by('viewer'), figure=by('figure');
let group=0, selected=0;
function showCards(){
 gallery.replaceChildren();
 [...by('filters').children].forEach((item,i)=>{item.classList.toggle('active',group===i);item.setAttribute('aria-pressed',String(group===i))});
 figures.forEach((f,i)=>{
   if(group && (i<2?1:i<9?2:i<12?3:i<16?4:5)!==group)return;
   let a=tag('a','',gallery);a.href='#fig-'+f.id;a.className='card';
   const img=tag('img','',a);img.alt='';img.loading='lazy';img.src=src(f);
   tag('span','Рис. '+f.id.replace('b',' · продолжение')+'     /     с. '+f.pg,a);
   tag('b',f.title,a);
 });
}
const src=f=>f.src||'figures/fig'+f.id+'.png';
['Все рисунки','Анализ','Проектирование','Алгоритмы','Интерфейс','Признаки'].forEach((s,i)=>{
 const b=tag('button',s,by('filters'));b.onclick=()=>{group=i;showCards()};
});
showCards();
function scale(large){
 figure.classList.toggle('large',large);
 by('zoom').textContent=large?'Вписать':'Увеличить';
 figure.parentElement.scrollTo(0,0);
}
function display(i){
 selected=i;
 const f=figures[i];
 figure.src=src(f);figure.alt=f.title;scale(false);
 by('caption').textContent='Рисунок '+f.id.replace('b','')+' — '+f.title;
 by('page').textContent='с. '+f.pg;
 if(!viewer.open)viewer.showModal();
}
function move(step){location.replace('#fig-'+figures[(selected+step+figures.length)%figures.length].id)}
by('back').onclick=()=>move(-1);by('forward').onclick=()=>move(1);
by('zoom').onclick=figure.onclick=()=>scale(!figure.classList.contains('large'));
by('close').onclick=()=>location.replace('#diagrams');
viewer.oncancel=e=>{e.preventDefault();by('close').click()};
viewer.onkeydown=e=>{if(e.key==='ArrowRight')move(1);if(e.key==='ArrowLeft')move(-1)};

const search=by('query'), rows=by('matches');
const norm=s=>s.toLowerCase().replaceAll('ё','е').replace(/\s+/g,' ').trim();
const index=tests.map(t=>norm(t.join(' ')));
function filter(){
 rows.replaceChildren();
 const q=norm(search.value),num=q.match(/^(?:№|#)?\s*(\d{1,2})\.?$/);
 tests.forEach(([ref,title,criteria,method,result,evidence],i)=>{
  if(num?Number(num[1])!==i+1:!q.split(' ').every(s=>index[i].includes(s)))return;
  const d=tag('details','',rows),summary=tag('summary','',d);
  tag('span',String(i+1).padStart(2,'0'),summary);summary.append(document.createTextNode(title));
  const dl=tag('dl','',d);
  [ref.slice(ref.indexOf(' ')+1),criteria,method,result,evidence].forEach((value,k)=>{
   tag('dt',['Основание','Критерий','Способ проверки','Результат','Подтверждение'][k],dl);
   tag('dd',value,dl);
  });
  const a=tag('a','Ссылка на проверку № '+(i+1),d);a.href='#check-'+(i+1);
 });
 const n=rows.children.length;
 by('found').textContent=n+' из '+tests.length;
 if(n===1)rows.firstChild.open=true;
 if(!n)tag('p','Совпадений нет. Введите номер от 1 до 64 или другое слово.',rows);
}
search.oninput=()=>{if(location.hash.startsWith('#check-'))history.replaceState(null,'','#checks');filter()};
by('listing').textContent=pipeline;
[['Признаки','src/features.py'],['Граф','src/graph.py'],['Поиск структур','src/patterns.py'],['Модели','src/models.py'],['Испытания','docs/testing.md'],['Результаты','docs/results.md']].forEach(([name,file])=>{
 const a=tag('a',name+' ↗',by('sources'));a.href='https://github.com/Ignissi/Hunterilka/blob/main/'+file;a.target='_blank';a.rel='noopener';
});
function route(){
 const id=location.hash.slice(1),pos=figures.findIndex(f=>'fig-'+f.id===id);
 const check=id.match(/^check-(\d{1,2})$/),tabs=['home','diagrams','checks','code'];
 const active=pos>=0?'diagrams':check?'checks':tabs.includes(id)?id:'home';
 const different=by(active).hidden;
 tabs.forEach(t=>{by(t).hidden=t!==active;const link=document.querySelector('nav a[href="#'+t+'"]');
  if(t===active)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current')});
 if(pos>=0)display(pos);else if(viewer.open)viewer.close();
 if(active==='checks'){
   search.value=check?check[1]:'';filter();
 }
 if(different||active==='checks')window.scrollTo(0,0);
 document.title=({home:'Граф денежных переводов',diagrams:'Схемы и иллюстрации',checks:'Проверки требований',code:'Обработка минуты'})[active]+' · Hunterилка';
}
window.addEventListener('hashchange',route);
document.querySelector('nav a[href="#checks"]').addEventListener('click',()=>{search.value='';filter()});
route();
