import { icon } from "./icons.js";
import { invoke as native } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
"use strict";
const $=s=>document.querySelector(s), el=(tag,cls,text)=>{const a=document.createElement(tag);if(cls)a.className=cls;if(text!==undefined)a.textContent=text;return a;};
const dict={
 extract:["Извлечь","Витягти","Extract"],
 open:["Открыть","Відкрити","Open"],save:["Сохранить","Зберегти","Save"],saveAs:["Сохранить как…","Зберегти як…","Save as…"],settings:["Настройки","Налаштування","Settings"],undo:["Отменить","Скасувати","Undo"],redo:["Повторить","Повторити","Redo"],document:["Документ","Документ","Document"],pages:["Страницы","Сторінки","Pages"],cursor:["Курсор","Курсор","Cursor"],text:["Текст","Текст","Text"],signature:["Подпись","Підпис","Signature"],image:["Картинка","Зображення","Image"],all:["Выбрать все","Вибрати всі","Select all"],none:["Снять выбор","Зняти вибір","Deselect all"],merge:["Объединить","Об’єднати","Merge"],append:["Добавить PDF","Додати PDF","Add PDF"],delete:["Удалить","Видалити","Delete"],deletePage:["Удалить страницу","Видалити сторінку","Delete page"],selected:["Выбрано","Вибрано","Selected"],saved:["Сохранено","Збережено","Saved"],dirty:["Есть изменения","Є зміни","Unsaved changes"],page:["Страница","Сторінка","Page"],width:["По ширине","За шириною","Fit width"],library:["Мои подписи и печати","Мої підписи та печатки","My signatures and stamps"],import:["Импорт PNG","Імпорт PNG","Import PNG"],emptyLib:["Добавьте PNG с прозрачным фоном","Додайте PNG із прозорим фоном","Import a transparent PNG"],openTitle:["Откройте PDF","Відкрийте PDF","Open a PDF"],openHint:["Выберите один или несколько PDF-файлов.","Виберіть один або кілька PDF-файлів.","Choose one or more PDF files."],placeholder:["Введите текст…","Введіть текст…","Enter text…"],language:["Язык интерфейса","Мова інтерфейсу","Interface language"],flatten:["Зафиксировать поля","Зафіксувати поля","Flatten fields"],confirmFlatten:["Поля станут обычным содержимым PDF. Продолжить?","Поля стануть звичайним вмістом PDF. Продовжити?","Convert form fields into static PDF content?"],cancel:["Отмена","Скасувати","Cancel"],discard:["Не сохранять","Не зберігати","Discard"],unsaved:["Сохранить изменения перед закрытием?","Зберегти зміни перед закриттям?","Save changes before closing?"],deleteConfirm:["Удалить выбранные страницы?","Видалити вибрані сторінки?","Delete selected pages?"],blue:["Синий","Синій","Blue"],black:["Чёрный","Чорний","Black"],original:["Оригинальный цвет","Оригінальний колір","Original color"],rotateLeft:["Повернуть влево","Повернути ліворуч","Rotate left"],rotateRight:["Повернуть вправо","Повернути праворуч","Rotate right"],color:["Цвет","Колір","Color"],left:["По левому краю","За лівим краєм","Align left"],center:["По центру","По центру","Center"],right:["По правому краю","За правим краєм","Align right"],more:["Дополнительно","Додатково","More"],error:["Не удалось выполнить операцию","Не вдалося виконати операцію","Operation failed"],closing:["Закрыть","Закрити","Close"],place:["Щёлкните на странице","Клацніть на сторінці","Click a page"],loading:["Загрузка…","Завантаження…","Loading…"],demo:["Демо · только тестовые файлы","Демо · лише тестові файли","Demo · synthetic files only"],fit:["Вся страница","Уся сторінка","Fit page"],retry:["Повторить","Повторити","Retry"],deleteSignature:["Удалить из библиотеки?","Видалити з бібліотеки?","Remove from library?"],search:["Найти текст","Знайти текст","Find text"],rename:["Переименовать","Перейменувати","Rename"],notFound:["Текст не найден","Текст не знайдено","Text not found"],format:["Форматирование","Форматування","Formatting"],font:["Шрифт PDF","Шрифт PDF","PDF font"],sidebar:["Миниатюры страниц","Мініатюри сторінок","Page thumbnails"],selectImage:["Выбрать место","Вибрати місце","Place image"]
};
let state={docs:[],fonts:[],language:"ru"},active=null,mode="document",tool="cursor",sidebar=true,zoom=null,fit="width",pageNo=0,gridSelected=new Set(),selected=null,armed=null,editor=null,float=null,drag=null,observer=null,thumbObserver=null,epoch=0,loading=false,popAnchor=null,toastTimer=null,viewKey="",gridKey="";
const views=new Map(),cache=new Map(),thumbCache=new Map();
const t=k=>dict[k]?.[({ru:0,uk:1,en:2})[state.language]??0]||k;
const doc=()=>state.docs.find(d=>d.id===active);
function pendingEdit(){return !!editor&&(editor.x.kind==="new"?!!editor.input.value.trim():editor.input.value!==editor.value||Object.keys(editor.fmt).some(k=>editor.fmt[k]!==editor.initial[k]));}
function refreshSave(){const b=$("#save-button");if(b)b.disabled=!(doc()?.dirty||pendingEdit())||loading;const st=$("#dirty-status");if(st)st.textContent=doc()?.dirty||pendingEdit()?t("dirty"):t("saved");}

const btn=(name,label,fn,cls="")=>{const b=el("button",cls);b.type="button";if(name)b.append(icon(name));if(label)b.append(el("span","",label));b.addEventListener("click",fn);if(label)b.setAttribute("aria-label",label);return b;};
const ico=(name,label,fn)=>{const b=btn(name,"",fn,"iconbtn");b.title=label;b.setAttribute("aria-label",label);return b;};
const sep=()=>el("span","sep");
function msg(text,error=false){const node=$("#toast");node.replaceChildren(icon(error?"AlertCircle":"Check"),el("span","",text));node.classList.toggle("error",error);node.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>node.hidden=true,5500);}
async function invoke(action,payload={}){
 const response=await native("editor",{action,payload}).catch(e=>{throw new Error(String(e))});
 if(!response?.ok)throw Error(response?.error||t("error"));return response.data;
}
function closePop(){const p=$("#popup");p.hidden=true;p.replaceChildren();popAnchor=null;}
function pop(anchor,children,width=220,point=null){closePop();const p=$("#popup");p.style.width=width+"px";p.append(...children);p.hidden=false;popAnchor=anchor;
 const r=anchor?.getBoundingClientRect();const x=point?point.x:(r?.left??15),y=point?point.y:((r?.bottom??60)+5);p.style.left=Math.max(8,Math.min(x,innerWidth-p.offsetWidth-8))+"px";p.style.top=Math.max(8,Math.min(y,innerHeight-p.offsetHeight-8))+"px";
}
const menu=(name,label,fn,cls="")=>btn(name,label,()=>{closePop();fn()},"menuitem "+cls);
function confirmUI(title,body,options){return new Promise(resolve=>{const box=$("#modal-body"),footer=el("div","modal-buttons");box.replaceChildren(el("h2","",title),el("p","",body),footer);for(const [label,value,primary] of options)footer.append(btn(null,label,()=>{$("#modal").hidden=true;resolve(value)},primary?"primary":""));$("#modal").hidden=false;footer.firstElementChild.focus();});}
function promptUI(title,value=""){return new Promise(resolve=>{const box=$("#modal-body"),footer=el("div","modal-buttons"),input=el("input","prompt-input");input.value=value;input.placeholder=title;box.replaceChildren(el("h2","",title),input,footer);const done=v=>{$("#modal").hidden=true;resolve(v)};footer.append(btn(null,t("cancel"),()=>done(null)),btn("Check","OK",()=>done(input.value), "primary"));input.addEventListener("keydown",e=>{if(e.key==="Enter")done(input.value);if(e.key==="Escape"){e.stopPropagation();done(null)}});$("#modal").hidden=false;input.focus();input.select()})}
async function searchText(){if(editor&&!(await finishEditor()))return;const query=await promptUI(t("search"));if(!query?.trim()||!doc())return;try{const result=await invoke("search",{doc:active,query,start:pageNo});if(result.page===null)msg(t("notFound"));else{if(mode==="pages")await changeMode("document");navigate(result.page)}}catch(e){msg(e.message,true)}}
function updateState(data,opts={}){
 if(!data)return;
 const old=doc(),oldId=active;
 if(data.state)state=data.state;
 else if(data.docs)state=data;
 for(const store of [cache,thumbCache]){
   for(const key of store.keys()){
     const [id,base]=key.split(":");
     if(!state.docs.some(d=>d.id===id&&String(d.base_rev)===base))store.delete(key);
   }
 }
 if(data.active&&opts.activate!==false)active=data.active;
 if(!state.docs.some(x=>x.id===active))active=state.docs.at(-1)?.id??null;
 for(const id of views.keys())if(!state.docs.some(d=>d.id===id))views.delete(id);
 const now=doc(),switchDoc=oldId!==active,baseChange=old?.base_rev!==now?.base_rev||old?.count!==now?.count;
 if(switchDoc){if(oldId && state.docs.some(x=>x.id===oldId))views.set(oldId,{page:pageNo,mode,zoom,fit});pageNo=views.get(active)?.page??0;mode=views.get(active)?.mode??"document";zoom=views.get(active)?.zoom??null;fit=views.get(active)?.fit??"width";gridSelected.clear();selected=null;armed=null;tool="cursor";closePop();}
 if(now)pageNo=Math.min(pageNo,now.count-1);
 if(baseChange){selected=null;gridSelected.clear();}
 if(!now){mode="document";tool="cursor";armed=null;selected=null;gridSelected.clear()}
 if(data.selected)selected={page:opts.page??pageNo,id:data.selected};
 chrome();if(switchDoc||baseChange||opts.full||!now)renderWorkspace();
 else if(opts.page!==undefined)refreshDrafts(opts.page);
}
async function perform(action,p={},opts={}){
 if(loading)return null;
 if(!opts.skipEdit&&editor&&!(await finishEditor()))return null;
 if(loading)return null;
 loading=true;
 try{const data=await invoke(action,{doc:active,...p});updateState(data,opts);return data}
 catch(e){msg(e.message,true);return null}finally{loading=false;chrome();}
}
function chrome(){
 const d=doc(),quick=$("#quick"),right=$("#right");
 const open=btn("FolderOpen",t("open"),()=>perform("open",{}, {full:true}));open.title="Ctrl / ⌘ + O";
 const undo=ico("Undo2",t("undo"),()=>perform("undo",{}, {full:true})),redo=ico("Redo2",t("redo"),()=>perform("redo",{}, {full:true}));undo.disabled=!d?.undo||loading;redo.disabled=!d?.redo||loading;
 quick.replaceChildren(open,sep(),undo,redo);
 const save=btn("Save",t("save"),()=>perform("save",{}, {full:true}),"primary savebtn");save.id="save-button";save.disabled=!(d?.dirty||pendingEdit())||loading;save.title="Ctrl / ⌘ + S";
 const saveMore=ico("ChevronDown",t("saveAs"),e=>pop(e.currentTarget,[menu("Save",t("saveAs"),()=>perform("save_as",{}, {full:true}))],200));saveMore.classList.add("save-menu");saveMore.disabled=!d;
 const gear=ico("Settings",t("settings"),e=>settings(e.currentTarget));right.replaceChildren(save,saveMore,gear);$("#filename").textContent=d?.name||"PDF Assistant";document.documentElement.lang=state.language;
 const tabs=$("#tabs");tabs.replaceChildren();
 for(const x of state.docs){const tab=el("div","doc-tab"+(x.id===active?" current":""));tab.dataset.id=x.id;tab.setAttribute("role","tab");tab.setAttribute("aria-selected",x.id===active);tab.tabIndex=0;
 const sym=icon("FileText");sym.classList.add("tab-icon");tab.append(sym,el("span","tabname",x.name));if(x.dirty)tab.append(el("span","dirty-dot","•"));const cross=ico("X",t("closing"),e=>{e.stopPropagation();closeTab(x.id)});cross.classList.add("tabclose");tab.append(cross);
 tab.addEventListener("click",()=>switchTab(x.id));tab.addEventListener("keydown",e=>{if(e.key==="Enter")switchTab(x.id)});
 tab.addEventListener("mousedown",e=>{if(e.button===1)e.preventDefault()});tab.addEventListener("auxclick",e=>{if(e.button===1){e.preventDefault();e.stopPropagation();closeTab(x.id)}});
 tabs.append(tab);}
 const modebar=$("#modes");modebar.replaceChildren();
 for(const [k,i] of [["document","FileText"],["pages","LayoutGrid"]]){const b=btn(i,t(k),()=>changeMode(k),mode===k?"on":"");b.disabled=!d;b.dataset.mode=k;modebar.append(b)} 
 const tools=$("#tools");tools.replaceChildren();
 if(mode==="document"){for(const [k,i] of [["cursor","MousePointer2"],["text","Type"],["signature","Signature"],["image","Image"]]){const b=btn(i,t(k),e=>setTool(k,e.currentTarget),tool===k?"active":"");b.disabled=!d;b.dataset.tool=k;tools.append(b)}}
 else{const all=btn("SquareCheck",d&&gridSelected.size===d.count?t("none"):t("all"),()=>{gridSelected=gridSelected.size===d.count?new Set():new Set(d.pages.map((_,i)=>i));updateGridSelection();chrome()});
 const merge=btn("Files",t("merge"),()=>perform("merge",{}, {full:true})),del=btn("Trash2",t("delete"),()=>deletePages([...gridSelected]));del.disabled=!gridSelected.size;
 const add=btn("FilePlus2",t("append"),()=>perform("append",{}, {full:true}));all.disabled=!d;merge.disabled=!d;add.disabled=!d;const extract=btn("File",t("extract"),()=>perform("extract",{indices:[...gridSelected]},{full:true}));
 extract.disabled=!gridSelected.size||loading;
 tools.append(all,sep(),merge,del,add,extract,el("span","count",t("selected")+": "+gridSelected.size+" / "+(d?.count??0)));}
 const left=$("#status-left"),r=$("#status-right");left.replaceChildren();r.replaceChildren();
 if(d){left.append(ico("PanelLeft",t("sidebar"),toggleSidebar),ico("ChevronLeft","−1",()=>navigate(pageNo-1)));
 const input=el("input","current-no");input.value=String(pageNo+1);input.setAttribute("aria-label",t("page"));input.addEventListener("change",()=>navigate(Number(input.value)-1));input.addEventListener("keydown",e=>{if(e.key==="Enter"){navigate(Number(input.value)-1);input.blur()}});left.append(input,el("span","","/ "+d.count),ico("ChevronRight","+1",()=>navigate(pageNo+1)),sep(),Object.assign(el("span","",d.dirty||pendingEdit()?t("dirty"):t("saved")),{id:"dirty-status"}));
 const z=el("span","zoomval",Math.round((zoom??effectiveScale(d.pages[pageNo]||d.pages[0]))*100)+"%");r.append(ico("Minus","−",()=>changeZoom(-.1)),z,ico("Plus","+",()=>changeZoom(.1)),sep(),btn("Maximize",fit==="page"?t("fit"):t("width"),e=>pop(e.currentTarget,[menu("Maximize",t("width"),()=>setFit("width")),menu("FileText",t("fit"),()=>setFit("page")),menu(null,"100%",async()=>{if(editor&&!(await finishEditor()))return;zoom=1;renderWorkspace(true);chrome()})],180)));}
 else left.append(el("span","",window.PDF_DEMO_TOKEN?t("demo"):"PDF Assistant 0.5"));
 if(window.PDF_DEMO_TOKEN)r.prepend(el("span","",t("demo")));
 $("#side-title").textContent=t("pages");$("#hide-side").replaceChildren(icon("PanelLeft"));
 $("#empty-title").textContent=t("openTitle");$("#empty-hint").textContent=t("openHint");$("#empty-open").replaceChildren(icon("FolderOpen"),el("span","",t("open")));$("#empty-open").onclick=()=>perform("open",{}, {full:true});$("#empty-icon").replaceChildren(icon("FileText"));
}
async function switchTab(id){if(loading||id===active)return;if(editor&&!(await finishEditor()))return;views.set(active,{page:pageNo,mode,zoom,fit});active=id;pageNo=views.get(id)?.page??0;mode=views.get(id)?.mode??"document";zoom=views.get(id)?.zoom??null;selected=null;armed=null;tool="cursor";gridSelected.clear();closePop();renderWorkspace();chrome();}
async function closeTab(id){if(loading||!$("#modal").hidden)return;if(editor&&!(await finishEditor()))return;const x=state.docs.find(d=>d.id===id);if(!x)return;if(x.dirty){const ans=await confirmUI(x.name,t("unsaved"),[[t("cancel"),"cancel"],[t("discard"),"discard"],[t("save"),"save",true]]);if(ans==="cancel")return;if(ans==="save"){try{const result=await invoke("save",{doc:id});if(result.cancelled)return;updateState(result,{activate:false});}catch(e){msg(e.message,true);return;}}}
 try{const result=await invoke("close",{doc:id,discard:true});if(id===active){active=null;selected=null;armed=null;tool="cursor";gridSelected.clear();pageNo=0;mode="document";}updateState(result,{full:true});}catch(e){msg(e.message,true);}}
async function changeMode(k){if(k===mode)return;if(editor&&!(await finishEditor()))return;mode=k;selected=null;armed=null;tool="cursor";closePop();renderWorkspace();chrome();}
async function toggleSidebar(){if(mode!=="document"||loading)return;if(editor&&!(await finishEditor()))return;sidebar=!sidebar;renderWorkspace(true);chrome();}
function effectiveScale(meta){if(!meta)return 1;if(zoom!==null)return zoom;const width=Math.max(200,$("#viewport").clientWidth-60),height=Math.max(180,$("#viewport").clientHeight-45);return Math.max(.15,Math.min(1.45,width/meta.w,fit==="page"?height/meta.h:2.5));}
async function changeZoom(delta){if(editor&&!(await finishEditor()))return;zoom=Math.max(.2,Math.min(3,(zoom??effectiveScale(doc()?.pages[pageNo]))+delta));renderWorkspace(true);chrome();}
async function setFit(f){if(editor&&!(await finishEditor()))return;fit=f;zoom=null;renderWorkspace(true);chrome();}
function navigate(i){const d=doc();if(!d)return;pageNo=Math.max(0,Math.min(d.count-1,Math.trunc(Number(i))||0));const paper=$('#stack .paper[data-page="'+pageNo+'"]');if(paper)$("#viewport").scrollTop=Math.max(0,paper.offsetTop-24);updateThumbSelection();chrome();}
function updateThumbSelection(){document.querySelectorAll(".thumb").forEach(n=>n.classList.toggle("current",Number(n.dataset.page)===pageNo));const cur=$('.thumb[data-page="'+pageNo+'"]');if(cur){let r=cur.getBoundingClientRect(),p=$("#thumbs").getBoundingClientRect();if(r.top<p.top||r.bottom>p.bottom)cur.scrollIntoView({block:"nearest"})}}
function thumbNode(i,card=false){const meta=doc().pages[i],n=el("div",card?"page-card":"thumb");n.dataset.page=i;n.setAttribute("role","button");n.setAttribute("aria-label",t("page")+" "+(i+1));n.tabIndex=0;
 const paper=el("div","thumb-paper");paper.style.aspectRatio=String(meta.w/meta.h);const im=el("img");im.alt="";paper.append(im);n.append(paper,el("span","thumb-no",String(i+1)));
 if(card){const cb=el("input","check");cb.type="checkbox";cb.checked=gridSelected.has(i);cb.setAttribute("aria-label",t("page")+" "+(i+1));cb.onclick=e=>{e.stopPropagation();toggleGrid(i)};n.append(cb);n.draggable=true;n.onclick=()=>toggleGrid(i);n.ondblclick=()=>{pageNo=i;changeMode("document")};n.ondragstart=e=>{e.dataTransfer.setData("text/plain",String(i));e.dataTransfer.effectAllowed="move"};n.ondragover=e=>{e.preventDefault();n.classList.add("drop-target")};n.ondragleave=()=>n.classList.remove("drop-target");n.ondrop=e=>{e.preventDefault();n.classList.remove("drop-target");const value=e.dataTransfer.getData("text/plain");if(!/^\d+$/.test(value))return;const source=Number(value);if(source!==i&&source<doc().count)perform("reorder",{source,target:i,selected:[...gridSelected]},{full:true});};}
 else{n.onclick=()=>navigate(i);}
 n.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();card?toggleGrid(i):navigate(i)}};
 n.oncontextmenu=e=>{e.preventDefault();pop(null,[menu("Trash2",t("deletePage"),()=>deletePages([i]),"danger")],190,{x:e.clientX,y:e.clientY})};return n;
}
function updateGridSelection(){document.querySelectorAll(".page-card").forEach(n=>{const checked=gridSelected.has(Number(n.dataset.page));n.classList.toggle("chosen",checked);n.querySelector("input").checked=checked})}
function toggleGrid(i){gridSelected.has(i)?gridSelected.delete(i):gridSelected.add(i);updateGridSelection();chrome();}
async function deletePages(indices){if(!indices.length)return;const d=doc();if(!d)return;if(indices.length>=d.count){msg("В документе должна остаться хотя бы одна страница.",true);return;}if(await confirmUI(t("delete"),t("deleteConfirm"),[[t("cancel"),false],[t("delete"),true,true]])){gridSelected.clear();await perform("delete_pages",{indices},{full:true});}}
async function loadThumb(node,key,id,base,i){if(node.dataset.loading)return;node.dataset.loading="1";const image=node.querySelector("img");try{let data=thumbCache.get(key);if(!data){data=await invoke("thumb",{doc:id,page:i});if(!state.docs.some(d=>d.id===id&&d.base_rev===base))return;thumbCache.set(key,data);if(thumbCache.size>350)thumbCache.delete(thumbCache.keys().next().value)}if(node.isConnected&&doc()?.id===id&&doc()?.base_rev===base){image.src=data.image;}}catch(e){node.dataset.loading="";}}
function setupThumbs(container,card=false){const d=doc();container.replaceChildren();if(!d)return;const fragment=document.createDocumentFragment();for(let i=0;i<d.count;i++)fragment.append(thumbNode(i,card));container.append(fragment);
 const io=new IntersectionObserver(records=>{for(const r of records)if(r.isIntersecting){const i=Number(r.target.dataset.page);io.unobserve(r.target);loadThumb(r.target,d.id+":"+d.base_rev+":"+i,d.id,d.base_rev,i)}},{root:container=== $("#thumbs")?container:$("#organizer"),rootMargin:"180px"});for(const n of container.children)io.observe(n);return io;}
function renderWorkspace(keep=false){closePop();removeFloating();if(observer)observer.disconnect();if(thumbObserver)thumbObserver.disconnect();epoch++;
 const d=doc();$("#empty").hidden=!!d;$("#sidebar").hidden=!d||mode!=="document"||!sidebar;$("#viewport").hidden=mode==="pages"&&!!d;$("#organizer").hidden=mode!=="pages"||!d;
 if(!d){$("#stack").replaceChildren();$("#thumbs").replaceChildren();$("#grid").replaceChildren();return;}
 if(mode==="pages"){$("#stack").replaceChildren();$("#thumbs").replaceChildren();thumbObserver=setupThumbs($("#grid"),true);updateGridSelection();return;}
 $("#grid").replaceChildren();
 if(sidebar)thumbObserver=setupThumbs($("#thumbs"));else $("#thumbs").replaceChildren();
 const stack=$("#stack");stack.replaceChildren();const fragment=document.createDocumentFragment(),gen=epoch;
 for(let i=0;i<d.count;i++){const m=d.pages[i],s=effectiveScale(m);const p=el("section","paper");p.dataset.page=i;p.dataset.scale=s;p.style.width=m.w*s+"px";p.style.height=m.h*s+"px";p.append(el("img","page-image"),el("div","paper-layer"));p.addEventListener("click",e=>paperClick(e,p));p.addEventListener("pointermove",e=>ghostMove(e,p));p.addEventListener("pointerleave",()=>p.querySelector(".ghost")?.remove());fragment.append(p);}
 stack.append(fragment);armStyle();
 observer=new IntersectionObserver(records=>{
   for(const record of records){
     const paper=record.target;
     paper._near=record.isIntersecting;
     if(record.isIntersecting){
       loadPage(paper,d.id,d.base_rev,gen);
     }else if(!drag && editor?.paper!==paper && selected?.page!==Number(paper.dataset.page)){
       paper.querySelector(".page-image").removeAttribute("src");
       paper.querySelector(".paper-layer").replaceChildren();
       paper._data=null;
       paper.dataset.loading="";
     }
   }
 },{root:$("#viewport"),rootMargin:"500px"});
 for(const p of stack.children)observer.observe(p);
 requestAnimationFrame(()=>{if(gen===epoch){const p=stack.children[pageNo];if(p)$("#viewport").scrollTop=Math.max(0,p.offsetTop-24);updateThumbSelection();}});
}
function rect(node,b,s){node.style.left=b.x*s+"px";node.style.top=b.y*s+"px";node.style.width=Math.max(1,b.w*s)+"px";node.style.height=Math.max(1,b.h*s)+"px";}
async function loadPage(p,id,base,gen){if(p.dataset.loading)return;p.dataset.loading="1";let i=Number(p.dataset.page);const scale=Number(p.dataset.scale),renderScale=Math.min(3,scale*Math.max(1,devicePixelRatio));const key=[id,base,i,Math.round(renderScale*20)].join(":");
 try{let data=cache.get(key);if(!data){data=await invoke("page",{doc:id,page:i,scale:renderScale});if(!state.docs.some(d=>d.id===id&&d.base_rev===base))return;cache.set(key,data);if(cache.size>8)cache.delete(cache.keys().next().value)}
 if(!p._near||gen!==epoch||!p.isConnected||doc()?.id!==id||doc()?.base_rev!==base)return;
 p.querySelector(".page-image").src=data.image;p._data=data;drawPage(p);refreshDrafts(i);
 }catch(e){if(gen===epoch){p.dataset.loading="";msg(e.message,true);}}
}
function drawPage(p){if(!p?._data)return;const layer=p.querySelector(".paper-layer"),s=Number(p.dataset.scale);layer.replaceChildren();
 for(const x of [...p._data.runs,...p._data.fields]){const hit=el("div","hit"+(x.kind==="field"?" field-hit":""));rect(hit,x.box,s);hit.dataset.kind=x.kind;hit.dataset.id=x.id;hit.setAttribute("aria-label",x.kind==="field"?"Поле "+x.id:String(x.value));hit.onclick=e=>{if(tool!=="cursor")return;e.stopPropagation();startEdit(p,x)};layer.append(hit);}
 for(const i of p._data.items||[])drawDraft(p,i);
 if(editor?.paper===p){layer.append(editor.input);showTextToolbar(editor);}
}
function drawDraft(p,i){const s=Number(p.dataset.scale),layer=p.querySelector(".paper-layer"),n=el("div","draft");n.dataset.id=i.id;rect(n,i.box,s);n._item=i;
 if(i.kind==="image"){const im=el("img");im.src=i.preview;im.alt="";n.append(im);}
 else{const label=el("span","draft-label",i.text);label.style.fontFamily=i.family||"Arial";label.style.fontSize=i.size*s+"px";label.style.color=i.color;label.style.fontWeight=i.bold?"700":"400";label.style.fontStyle=i.italic?"italic":"normal";label.style.textDecoration=i.underline?"underline":"none";n.append(label);}
 if(selected?.id===i.id&&selected?.page===i.page){n.classList.add("selected");for(const c of ["nw","ne","sw","se"]){const h=el("button","handle");h.dataset.corner=c;h.setAttribute("aria-label","Resize "+c);n.append(h)}}
 n.addEventListener("pointerdown",e=>draftDown(e,p,n,i));n.addEventListener("click",e=>e.stopPropagation());layer.append(n);
 if(n.classList.contains("selected")&&!editor&&!drag)showObjectToolbar(p,i);
}
async function refreshDrafts(i){const d=doc(),p=$("#stack .paper[data-page='"+i+"']");if(!d||!p?._data||mode!=="document")return;const rev=d.rev;
 try{const items=await invoke("items",{doc:d.id,page:i});if(p.isConnected&&p._data&&doc()?.id===d.id&&doc()?.rev===rev){p._data={...p._data,items};drawPage(p)}}catch(e){msg(e.message,true)}}
async function setTool(k,anchor){if(editor&&!(await finishEditor()))return;selected=null;removeFloating();closePop();armed=null;tool=k;redrawSelected();chrome();
 if(k==="signature"){try{showLibrary(document.querySelector('[data-tool="signature"]'),await invoke("library"));}catch(e){msg(e.message,true);tool="cursor";chrome()}}
 if(k==="image"){try{const a=await invoke("pick_image");if(a)armed={token:a.token,preview:a.preview};else tool="cursor";armStyle();chrome()}catch(e){msg(e.message,true);tool="cursor";chrome()}}
 armStyle();}
function armStyle(){if(!armed)document.querySelectorAll(".ghost").forEach(g=>g.remove());document.querySelectorAll(".paper").forEach(p=>p.classList.toggle("placing",tool==="text"||!!armed))}
function ghostMove(e,p){if(!armed)return;let ghost=p.querySelector(".ghost");if(!ghost){ghost=el("img","ghost");ghost.src=armed.preview;ghost.style.width=120*Number(p.dataset.scale)+"px";p.append(ghost)}const r=p.getBoundingClientRect();ghost.style.left=e.clientX-r.left+"px";ghost.style.top=e.clientY-r.top+"px";}
function showLibrary(anchor,assets){anchor=document.querySelector('[data-tool="signature"]')||anchor;const head=el("div","pop-head");head.append(el("h3","",t("library")),ico("X",t("closing"),()=>{closePop();tool="cursor";chrome()}));const grid=el("div","sig-grid");
 for(const a of assets){const b=el("button","sig-card");const im=el("img");im.src=a.preview;im.alt="";b.append(im,el("span","",a.name));b.onclick=()=>{armed={asset:a.id,preview:a.preview};closePop();armStyle();chrome()};b.oncontextmenu=e=>{e.preventDefault();pop(null,[menu(null,t("rename"),async()=>{const name=await promptUI(t("rename"),a.name);if(name)try{showLibrary(anchor,await invoke("rename_signature",{id:a.id,name}))}catch(e){msg(e.message,true)}}),menu("Trash2",t("delete"),async()=>{if(await confirmUI(a.name,t("deleteSignature"),[[t("cancel"),false],[t("delete"),true,true]])){try{showLibrary(anchor,await invoke("remove_signature",{id:a.id}))}catch(e){msg(e.message,true)}}},"danger")],195,{x:e.clientX,y:e.clientY})};grid.append(b)}
 if(!assets.length)grid.append(el("span","",t("emptyLib")));const add=btn("Plus",t("import"),async()=>{try{showLibrary(anchor,await invoke("import_signature"))}catch(e){msg(e.message,true)}},"primary full");pop(anchor,[head,grid,add],358);}
function redrawSelected(){removeFloating();for(const p of document.querySelectorAll(".paper"))if(p._data)drawPage(p);}
async function paperClick(e,p){if(e.target.closest(".floating,.inline-edit,.draft,.hit")&&tool==="cursor")return;if(editor&&!(await finishEditor()))return;if(!p.isConnected)return;const i=Number(p.dataset.page),s=Number(p.dataset.scale),r=p.getBoundingClientRect(),x=(e.clientX-r.left)/s,y=(e.clientY-r.top)/s;pageNo=i;
 if(armed){const a=armed;armed=null;tool="cursor";p.querySelector(".ghost")?.remove();armStyle();await perform("place_image",{page:i,x,y,...a},{page:i,skipEdit:true});return;}
 if(tool==="text"){tool="cursor";armStyle();startEdit(p,{kind:"new",value:"",box:{x,y,w:120,h:18},size:12,family:state.fonts[0]});chrome();return;}
 selected=null;removeFloating();redrawSelected();chrome();}
function removeFloating(){if(float){float.remove();float=null;}}
function floatingAt(p,b){removeFloating();const f=el("div","floating");p.append(f);float=f;const s=Number(p.dataset.scale);f.style.left=Math.max(-8,b.x*s)+"px";f.style.top=(b.y*s-43)+"px";requestAnimationFrame(()=>{if(!f.isConnected)return;const r=p.getBoundingClientRect(),vw=$("#viewport").getBoundingClientRect();const left=Math.min(Math.max(0,b.x*s),Math.max(0,vw.right-r.left-f.offsetWidth-8));f.style.left=left+"px";if(r.top+b.y*s-43<vw.top+4)f.style.top=((b.y+b.h)*s+7)+"px";});return f}
function objectAction(action,i,extra={}){return perform(action,{id:i.id,page:i.page,...extra},{page:i.page,skipEdit:true})}
function showObjectToolbar(p,i){if(i.kind==="text"){const f=floatingAt(p,i.box);f.append(btn("Type",t("text"),()=>startEdit(p,{...i,kind:"item",value:i.text})),sep(),ico("Trash2",t("delete"),()=>objectAction("delete_item",i)));return;}
 const f=floatingAt(p,i.box);f.append(ico("RotateCcw",t("rotateLeft"),()=>objectAction("rotate",i,{rotation:-90})),ico("RotateCw",t("rotateRight"),()=>objectAction("rotate",i,{rotation:90})),sep(),ico("Palette",t("color"),e=>pop(e.currentTarget,[menu(null,t("original"),()=>objectAction("tint",i,{color:""})),menu(null,t("blue"),()=>objectAction("tint",i,{color:"#214b9b"})),menu(null,t("black"),()=>objectAction("tint",i,{color:"#111111"}))],190)),sep(),ico("Trash2",t("delete"),()=>objectAction("delete_item",i)));}
async function draftDown(e,p,n,i){if(e.button!==0||tool!=="cursor")return;e.preventDefault();e.stopPropagation();if(editor&&!(await finishEditor()))return;selected={id:i.id,page:i.page};pageNo=i.page;removeFloating();for(const x of document.querySelectorAll(".draft.selected")){x.classList.remove("selected");x.querySelectorAll(".handle").forEach(h=>h.remove())}n.classList.add("selected");const s=Number(p.dataset.scale),start={x:e.clientX,y:e.clientY};const corner=e.target.dataset.corner;
 const b=i.box;let dx=0,dy=0,moved=false,finalX=0,finalY=0;
 try{n.setPointerCapture?.(e.pointerId)}catch{drawPage(p);return}
 drag={};
 function move(ev){dx=(ev.clientX-start.x)/s;dy=(ev.clientY-start.y)/s;moved||=Math.abs(dx)+Math.abs(dy)>2;if(!moved)return;if(corner){const r=p.getBoundingClientRect();finalX=(ev.clientX-r.left)/s;finalY=(ev.clientY-r.top)/s;const ax=corner[1]==="w"?b.x+b.w:b.x,ay=corner[0]==="n"?b.y+b.h:b.y,signX=corner[1]==="w"?-1:1,signY=corner[0]==="n"?-1:1;const factor=Math.max(.08,((finalX-ax)*signX*b.w+(finalY-ay)*signY*b.h)/(b.w*b.w+b.h*b.h));rect(n,{x:signX<0?ax-b.w*factor:ax,y:signY<0?ay-b.h*factor:ay,w:b.w*factor,h:b.h*factor},s)}else rect(n,{...b,x:b.x+dx,y:b.y+dy},s)}
 function stop(){n.removeEventListener("pointermove",move);n.removeEventListener("pointerup",up);n.removeEventListener("pointercancel",cancel);n.removeEventListener("lostpointercapture",cancel);drag=null}
 async function up(ev){stop();if(moved){if(corner)await objectAction("resize",i,{corner,x:finalX,y:finalY});else await objectAction("move",i,{dx,dy});}else if(i.kind==="text"){startEdit(p,{...i,kind:"item",value:i.text})}else{drawPage(p)}}
 function cancel(){stop();drawPage(p)}
 n.addEventListener("pointermove",move);n.addEventListener("pointerup",up);n.addEventListener("pointercancel",cancel);n.addEventListener("lostpointercapture",cancel);}
async function startEdit(p,x){if(editor&&!(await finishEditor()))return;if(!p.isConnected)return;selected=null;removeFloating();const layer=p.querySelector(".paper-layer"),s=Number(p.dataset.scale),input=el("input","inline-edit");input.type="text";input.value=x.value??"";input.placeholder=t("placeholder");input.setAttribute("aria-label",t("text"));
 const fmt={family:x.family||(x.kind==="pdf"?"PDF":state.fonts[0]),size:x.size||Math.min(14,x.box.h*.7),bold:!!x.bold,italic:!!x.italic,underline:!!x.underline,color:x.color||"#202124",align:x.align||"left"};
 const record={paper:p,x,input,fmt,initial:{...fmt},value:input.value};editor=record;const b={...x.box,w:x.kind==="field"?x.box.w:Math.max(x.box.w,90),h:Math.max(x.box.h,fmt.size*1.35)};rect(input,b,s);layer.append(input);styleEditor(record);input.addEventListener("input",()=>styleEditor(record));input.addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();finishEditor()}else if(e.key==="Escape"){e.preventDefault();cancelEditor()}});input.focus();if(x.kind!=="new")input.select();if(x.kind!=="field")showTextToolbar(record);}
function styleEditor(e){refreshSave();const input=e.input,s=Number(e.paper.dataset.scale),f=e.fmt;input.style.fontFamily=f.family==="PDF"?(e.x.font||"Arial"):f.family||"Arial";input.style.fontSize=f.size*s+"px";input.style.fontWeight=f.bold?"700":"400";input.style.fontStyle=f.italic?"italic":"normal";input.style.textDecoration=f.underline?"underline":"none";input.style.color=f.color;input.style.textAlign=f.align;input.style.height=Math.max(20,e.x.box.h*s,f.size*s*1.35)+"px";if(e.x.kind!=="field"){const canvas=document.createElement("canvas"),ctx=canvas.getContext("2d");ctx.font=[f.italic?"italic":"normal",f.bold?"bold":"normal",f.size*s+"px",f.family==="PDF"?"Arial":f.family].join(" ");input.style.width=Math.min(e.paper.clientWidth-e.x.box.x*s,Math.max(e.x.box.w*s,100,ctx.measureText(input.value||input.placeholder).width+18))+"px";}}
function showTextToolbar(e){if(editor!==e||e.x.kind==="field")return;const f=floatingAt(e.paper,e.x.box),fmt=e.fmt;const select=el("select");select.setAttribute("aria-label",t("font"));if(e.x.kind==="pdf")select.append(new Option(t("font"),"PDF"));for(const family of state.fonts)select.append(new Option(family,family));select.value=fmt.family;select.onchange=()=>{fmt.family=select.value;styleEditor(e);};const num=el("span","number",String(Math.round(fmt.size)));const size=d=>{fmt.size=Math.max(5,Math.min(144,fmt.size+d));num.textContent=String(Math.round(fmt.size));styleEditor(e)};
 f.append(select,ico("Minus","−",()=>size(-1)),num,ico("Plus","+",()=>size(1)),sep());
 for(const [k,i] of [["bold","Bold"],["italic","Italic"],["underline","Underline"]]){const b=ico(i,k,()=>{fmt[k]=!fmt[k];b.classList.toggle("active",fmt[k]);styleEditor(e)});b.classList.toggle("active",fmt[k]);f.append(b)}
 f.append(sep());const color=btn(null,"",ev=>{pop(ev.currentTarget,[menu(null,t("black"),()=>{fmt.color="#202124";styleEditor(e);swatch.style.background=fmt.color}),menu(null,t("blue"),()=>{fmt.color="#2454a0";styleEditor(e);swatch.style.background=fmt.color}),menu(null,"#C22F3A",()=>{fmt.color="#c22f3a";styleEditor(e);swatch.style.background=fmt.color})],160)});const swatch=el("span","swatch");swatch.style.background=fmt.color;color.append(swatch,icon("ChevronDown"));f.append(color,sep(),ico("Ellipsis",t("more"),ev=>pop(ev.currentTarget,["left","center","right"].map((k,j)=>menu(["AlignLeft","AlignCenter","AlignRight"][j],t(k),()=>{fmt.align=k;styleEditor(e)})),180)));}
function cancelEditor(){if(!editor)return;const p=editor.paper;editor.input.remove();editor=null;removeFloating();if(p.isConnected)drawPage(p);refreshSave();}
let committing=null;
async function finishEditor(){
 if(committing)return committing;
 committing=commitEditor();
 try{return await committing}finally{committing=null}
}
async function commitEditor(){if(!editor)return true;const e=editor,i=Number(e.paper.dataset.page),value=e.input.value,changes=Object.fromEntries(Object.entries(e.fmt).filter(([k,v])=>v!==e.initial[k]));if((e.x.kind==="new"&&!value.trim())||(e.x.kind!=="new"&&value===e.value&&!Object.keys(changes).length)){cancelEditor();return true;}
 const action={field:"field",pdf:"pdf_text",new:"place_text",item:"edit_item"}[e.x.kind];let payload={doc:active,page:i,value,format:e.x.kind==="new"?e.fmt:changes};
 if(action==="field")payload.name=e.x.id;else if(action==="place_text"){payload.x=e.x.box.x;payload.y=e.x.box.y}else payload.id=e.x.id;
 try{const result=await invoke(action,payload);editor=null;e.input.remove();removeFloating();updateState(result,{page:i});return true;}catch(err){msg(err.message,true);e.input.focus();return false;}}
function settings(anchor){const h=el("div","pop-head");h.append(el("h3","",t("settings")),ico("X",t("closing"),closePop));const lang=el("select");for(const [v,label] of [["ru","Русский"],["uk","Українська"],["en","English"]])lang.append(new Option(label,v));lang.value=state.language;lang.onchange=async()=>{
   if(editor&&!(await finishEditor())){lang.value=state.language;return}
   try{const r=await invoke("settings",{language:lang.value});updateState(r,{full:true});closePop()}
   catch(e){lang.value=state.language;msg(e.message,true)}
 };const flatten=menu("Check",t("flatten"),async()=>{if(await confirmUI(t("flatten"),t("confirmFlatten"),[[t("cancel"),false],[t("flatten"),true,true]]))perform("flatten",{}, {full:true})});flatten.disabled=!doc();pop(anchor,[h,el("label","settings-label",t("language")),lang,menu("Search",t("search"),searchText),flatten],240);}
document.addEventListener("pointerdown",e=>{if(!$("#popup").hidden&&!e.target.closest("#popup")&&!popAnchor?.contains(e.target))closePop();if(editor&&!e.target.closest(".inline-edit,.floating,#popup,.hit,.draft,#modal")&&!e.target.closest("#work")){/* actions commit via perform */}});
document.addEventListener("keydown",e=>{
 if($("#startup")||e.isComposing||e.defaultPrevented)return;
 const mod=e.ctrlKey||e.metaKey,k=e.key.toLowerCase();
 const typing=e.target instanceof HTMLInputElement && e.target.type!=="checkbox";
 if(!$("#modal").hidden){
   if(k==="escape"){e.preventDefault();$(".modal-buttons button")?.click()}
   if(k==="tab"){
     e.preventDefault();
     const controls=[...document.querySelectorAll("#modal input,#modal button")];
     const next=controls.indexOf(document.activeElement)+(e.shiftKey?-1:1);
     controls[(next+controls.length)%controls.length]?.focus();
   }
   if(mod&&["o","s","w","f"].includes(k))e.preventDefault();
   return;
 }
 if(typing&&(k==="delete"||k==="backspace"||(mod&&["a","z","y"].includes(k))))return;
 if(k==="escape"){
   if(!$("#popup").hidden){closePop();return}
   closePop();if(editor)cancelEditor();else{armed=null;tool="cursor";selected=null;removeFloating();armStyle();redrawSelected();chrome()}return;}
 if(mod&&["o","s","w","z","y","a","f"].includes(k)){if(k==="a"&&mode!=="pages")return;e.preventDefault();if(k==="o")perform("open",{}, {full:true});if(k==="f"&&doc())searchText();if(k==="s"&&doc())perform(e.shiftKey?"save_as":"save",{}, {full:true});if(k==="w"&&active)closeTab(active);if(doc()&&(k==="z"||k==="y"))perform(k==="y"||e.shiftKey?"redo":"undo",{}, {full:true});if(k==="a"&&mode==="pages"&&doc()){gridSelected=new Set(doc().pages.map((_,i)=>i));updateGridSelection();chrome()}return;}
 if((k==="delete"||k==="backspace")&&!editor&&!mod&&!loading&&doc()){e.preventDefault();if(mode==="pages")deletePages([...gridSelected]);else if(selected)perform("delete_item",{page:selected.page,id:selected.id},{page:selected.page})}});
let scrollTimer;$("#viewport").addEventListener("scroll",()=>{clearTimeout(scrollTimer);scrollTimer=setTimeout(()=>{if(mode!=="document"||!doc())return;const r=$("#viewport").getBoundingClientRect(),mid=r.top+r.height*.33;let best=null,dist=Infinity;for(const p of $("#stack").children){const b=p.getBoundingClientRect();const n=mid>=b.top&&mid<=b.bottom?0:Math.min(Math.abs(mid-b.top),Math.abs(mid-b.bottom));if(n<dist){dist=n;best=p}}if(best&&Number(best.dataset.page)!==pageNo){pageNo=Number(best.dataset.page);updateThumbSelection();const pn=$(".current-no");if(pn&&document.activeElement!==pn)pn.value=String(pageNo+1);const zv=$(".zoomval");if(zv)zv.textContent=Math.round((zoom??effectiveScale(doc().pages[pageNo]))*100)+"%"}},80)});
$("#hide-side").onclick=toggleSidebar;let resizeTimer;window.addEventListener("resize",()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(doc()&&!editor&&mode==="document"&&zoom===null){renderWorkspace(true);chrome()}},120)});
async function boot(){
 const startup=$("#startup");
 try {
   state=await invoke("state");
   active=state.docs[0]?.id??null;
   chrome();renderWorkspace();chrome();
   document.body.dataset.ready="1";
   startup.remove();
   void native("startup_status",{ready:!!$("#empty-open").textContent && !$("#empty").hidden});
 } catch(e) {
   void native("startup_status",{ready:false});
   startup.replaceChildren(el("strong","","Не удалось открыть редактор"),
     el("span","",e.message),el("span","","Закройте PDF Assistant и запустите снова."));
 }
}

getCurrentWindow().onCloseRequested(async event=>{
 if(loading || committing || pendingEdit() || state.docs.some(d=>d.dirty)){
   event.preventDefault();
   if(!loading && !committing && $("#modal").hidden && await confirmUI("PDF Assistant",t("unsaved"),[[t("cancel"),false],[t("discard"),true]])) void getCurrentWindow().destroy();
 }
});
boot();
