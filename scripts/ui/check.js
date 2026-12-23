// Appended only to the temporary test build by mac.py.
async function exercise(){
 const log=[], failures=[];
 const sleep=ms=>new Promise(r=>setTimeout(r,ms));
 const check=(name,ok)=>{void native("startup_status",{ready:false,report:"step "+name});log.push((ok?"OK ":"FAIL ")+name);if(!ok)failures.push(name)};
 const wait=async(name,test)=>{
   for(let end=Date.now()+6500;Date.now()<end;){if(test()&&!loading){await sleep(70);check(name,true);return}await sleep(45)}
   throw Error(name+" timeout "+$("#toast").textContent);
 };
 const click=selector=>{const b=$(selector);if(!b||b.disabled)throw Error("Unavailable: "+selector);b.click()};
 const key=(key,metaKey=false,target=document)=>target.dispatchEvent(new KeyboardEvent("keydown",{key,metaKey,bubbles:true,cancelable:true}));
 const type=(input,text)=>{input.value=text;input.dispatchEvent(new Event("input",{bubbles:true}))};
 const place=()=>{const p=$(".paper"),r=p.getBoundingClientRect();p.dispatchEvent(new MouseEvent("click",{clientX:r.left+85,clientY:r.top+190,bubbles:true}))};
 const menuItem=k=>[...document.querySelectorAll("#popup button")].find(b=>b.textContent===t(k)).click();
 const edit=value=>{const input=$(".inline-edit");type(input,value);key("Enter",false,input)};
 const tool=k=>click('[data-tool="'+k+'"]');
 const pagesButton=k=>{
   if(k==="extract"||k==="delete"){click("#page-actions button:nth-of-type("+(k==="extract"?1:2)+")");return}
   click("#side-buttons button:last-child");menuItem(k)
 };
 const modal=()=>!$("#modal").hidden;
 const cancel=()=>click(".modal-buttons button");
 const settingsButton=()=>click("#right button:last-child");
 window.addEventListener("unhandledrejection",e=>check(String(e.reason),false));
 window.addEventListener("error",e=>check(e.message,false));
 try{
 check("empty",!$("#empty").hidden&&$("#save-button").disabled);
 for(const language of ["en","uk","ru"]){
   settingsButton();const select=$("#popup select");select.value=language;select.dispatchEvent(new Event("change"));
   await wait("locale "+language,()=>document.documentElement.lang===language);
 }
 click("#empty-open");
 await wait("open form",()=>$(".field-hit")&&$(".page-image").naturalWidth);
 await wait("thumbnail",()=>$(".thumb img")?.naturalWidth);
 check("single toolbar",!$("#modes")&&!$("#sidebar").hidden&&$("#tools").scrollWidth<=$("#tools").clientWidth+1);
 $(".thumb").dispatchEvent(new MouseEvent("contextmenu",{bubbles:true,cancelable:true}));
 menuItem("blank");await wait("blank page",()=>doc().count===2&&pageNo===1);
 key("z",true);await wait("undo blank",()=>doc().count===1&&$(".field-hit"));
 const drop=(x,y)=>invoke("qa_drop",{x,y});
 await drop(30,$(".thumb").getBoundingClientRect().top+1);
 await wait("native drop at start",()=>doc().count===5&&doc().pages[0].h>700);
 key("z",true);await wait("undo inserted PDF",()=>doc().count===1&&$(".field-hit"));
 await drop(innerWidth-100,300);await wait("native drop opens another tab",()=>state.docs.length===2&&doc().count===4);
 click(".current .tabclose");await wait("close drop",()=>state.docs.length===1&&$(".field-hit"));
 check("block PDF navigation",!window.dispatchEvent(new Event("drop",{cancelable:true})));
 click(".field-hit");edit("Тест");
 await wait("Cyrillic field",()=>$(".paper")?._data?.fields[0]?.value==="Тест");
 click("#quick button:nth-of-type(2)");await wait("undo",()=>$(".paper")?._data?.fields[0]?.value==="");
 click("#quick button:last-child");await wait("redo",()=>$(".paper")?._data?.fields[0]?.value==="Тест");
 click('.hit[data-kind="pdf"]');edit("Edited");
 await wait("edit existing PDF text",()=>$(".paper")?._data?.runs.some(x=>x.value==="Edited"));
 tool("text");place();type($(".inline-edit"),"Проверка");
 click('.floating [aria-label="bold"]');click('.floating [aria-label="italic"]');
 click('.floating [aria-label="underline"]');click(".floating .swatch");click('.choice[data-color="#2454a0"]');
 check("text formatting",editor.fmt.bold&&editor.fmt.italic&&editor.fmt.underline&&editor.fmt.color==="#2454a0");
 click('[data-align="center"]');check("align center",editor.fmt.align==="center");
 click('[data-align="right"]');check("align right",editor.fmt.align==="right");click('[data-align="left"]');
 click(".color-btn");check("four colors",document.querySelectorAll(".choice").length===4);
 const custom=$(".custom input");custom.value="#67ac38";custom.dispatchEvent(new Event("change"));
 click(".color-btn");check("replace fourth color",$(".choice:last-child").dataset.color==="#67ac38"&&editor.fmt.color==="#67ac38");
 click('.choice[data-color="#2454a0"]');
 await sleep(120);
 const bar=$(".floating").getBoundingClientRect(),field=$(".inline-edit").getBoundingClientRect();
 check("centered toolbar",Math.abs(bar.left+bar.width/2-field.left-field.width/2)<3&&bar.bottom<=field.top);
 if(editor)key("Enter",false,editor.input);
 await wait("insert text",()=>$(".draft-label")?.textContent==="Проверка");
 tool("image");await wait("arm preview",()=>armed);
 $(".paper").dispatchEvent(new PointerEvent("pointermove",{clientX:200,clientY:300}));
 check("image preview",!!$(".ghost"));key("Escape");check("cancel preview",!$(".ghost")&&!armed);
 tool("image");await wait("image picker",()=>armed);place();
 await wait("place image",()=>$(".draft.selected img")?.naturalWidth);
 const dragBy=async(selector,dx,dy,name)=>{
   const target=$(selector),box=target.getBoundingClientRect(),before=doc().rev;
   const capture=target.closest(".draft");
   const evt=(event,x,y)=>(event==="pointerdown"?target:capture).dispatchEvent(new PointerEvent(event,{pointerId:1,pointerType:"mouse",button:0,bubbles:true,clientX:box.left+2+x,clientY:box.top+2+y}));
   evt("pointerdown",0,0);evt("pointermove",dx,dy);evt("pointerup",dx,dy);
   await wait(name,()=>doc().rev>before);
 };
 await dragBy(".draft.selected",20,5,"drag image");
 await dragBy(".draft.selected [data-corner=se]",15,10,"resize image");
 let rev=doc().rev;
 click(".floating button:nth-child(2)");await wait("rotate",()=>doc().rev>rev);
 rev=doc().rev;click(".floating button:nth-of-type(3)");click('.choice[data-color="#2454a0"]');await wait("tint",()=>doc().rev>rev);
 click(".floating button:last-child");await wait("delete object",()=>!$(".draft img"));
 tool("signature");await wait("signature library",()=>$("#popup .full"));click("#popup .full");
 await wait("import signature",()=>$(".sig-card"));const context=()=>$(".sig-card").dispatchEvent(new MouseEvent("contextmenu",{bubbles:true,cancelable:true}));
 context();menuItem("rename");type($(".prompt-input"),"Штамп");click(".modal-buttons .primary");
 await wait("rename signature",()=>$(".sig-card")?.textContent==="Штамп");
 const slider=$(".signature-size input");slider.value="175";slider.dispatchEvent(new Event("change"));
 await wait("signature size setting",()=>state.signature_width===175);
 click(".sig-card");place();
 await wait("place signature",()=>$(".draft img"));
 check("signature width",Math.abs($(".draft.selected")._item.box.w-175)<1);
 tool("signature");await wait("reopen library",()=>$(".sig-card"));context();menuItem("delete");
 click(".modal-buttons .primary");await wait("remove from library",()=>$("#popup .full")&&!$(".sig-card"));
 click("#popup .iconbtn");check("placed copy survives",!!$(".draft img"));
 pagesButton("append");await wait("append PDF",()=>doc().count===5);
 click(".thumb .check");click('.thumb[data-page="2"] .check');
 check("select pages",selectedPages.size===2);
 pagesButton("delete");check("confirm delete",modal());
 key("a",true);check("modal isolates shortcuts",selectedPages.size===2);
 key("Escape");check("Escape cancels modal",!modal());if(modal())cancel();
 if(selectedPages.size!==2){pagesButton("none");click(".thumb .check");click('.thumb[data-page="2"] .check')}
 const first=$(".thumb"),bounds=first.getBoundingClientRect();
 rev=doc().rev;
 for(const [kind,dy] of [["pointerdown",0],["pointermove",235],["pointerup",235]]){
   first.dispatchEvent(new PointerEvent(kind,{bubbles:true,pointerId:1,button:0,clientX:60,clientY:bounds.top+dy}));
 }
 await wait("reorder group",()=>doc().rev>rev);
 rev=doc().rev;key("z",true);await wait("restore order",()=>doc().rev>rev);
 pagesButton("all");pagesButton("delete");check("prevent empty document",!modal()&&selectedPages.size===5);pagesButton("none");
 click(".thumb .check");click('.thumb[data-page="2"] .check');
 pagesButton("extract");await wait("extract tab",()=>doc().count===2&&state.docs.length===2);
 click(".save-menu");menuItem("saveAs");await wait("save copy",()=>!doc().dirty&&doc().name==="копия.pdf");
 click(".doc-tab");await wait("switch tab",()=>doc().count===5);
 click(".thumb .check");key("Backspace");check("Mac delete",modal());if(!modal())pagesButton("delete");
 click(".modal-buttons .primary");await wait("delete page",()=>doc().count===4);
 key("z",true);await wait("undo deletion",()=>doc().count===5);
 key("f",true);const prompt=$("#modal input");type(prompt,"Test page 4");
 check("select text in search",key("a",true,prompt));
 key("Enter",false,prompt);await wait("search result",()=>pageNo===4);
 click("#status-right button:last-child");menuItem("fit");await sleep(180);check("fit page",fit==="page");
 click("#status-right button:last-child");menuItem("width");await sleep(180);check("fit width",fit==="width");
 click("#status-right button");await sleep(180);check("zoom",zoom!==null);
 const page=$(".current-no");page.value="2.5";key("Enter",false,page);check("integer page",Number.isInteger(pageNo));
 pagesButton("merge");await wait("merge",()=>state.docs.length===3&&doc().count===9);
 click(".current .tabclose");await wait("unsaved warning",modal);cancel();check("cancel close",state.docs.length===3);
 click(".current .tabclose");click(".modal-buttons button:nth-child(2)");await wait("discard",()=>state.docs.length===2);
 click(".doc-tab:last-child .tabclose");await wait("close saved copy",()=>state.docs.length===1);
 await wait("field before flatten",()=>$(".field-hit"));
 rev=doc().rev;settingsButton();menuItem("flatten");click(".modal-buttons .primary");await wait("flatten",()=>doc().rev>rev&&$(".paper")?._data&&!$(".field-hit"));
 click(".tabclose");click(".modal-buttons button:nth-child(2)");await wait("return home",()=>!doc()&&!$("#empty").hidden);
 }catch(e){check(String(e)+" "+e.stack,false)}
 await native("startup_status",{ready:!failures.length,report:log.join("\n")+"\n"+(failures.length?"FAILED":"PASS")});
}
