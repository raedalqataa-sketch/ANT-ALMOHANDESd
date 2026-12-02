const el=id=>document.getElementById(id);
const mode=el("design-mode");
function switchMode(){
  const ground=mode.value==="household";
  el("brief-form").hidden=ground;
  el("household").hidden=!ground;
  el("scope-floors").textContent=ground?"دور أرضي":"أرضي وأول";
}
mode.onchange=switchMode;
switchMode();
const presets={weekly:[3,205],extended:[3,285],economic:[2,160]};
el("house-program").onchange=()=>{
  [el("house-beds").value,el("house-cap").value]=presets[el("house-program").value];
};
el("household-form").onsubmit=async event=>{
  event.preventDefault();
  el("house-run").disabled=true;
  el("house-results").replaceChildren();
  el("house-status").textContent="يجري توليد البدائل وفحص مسارات الحركة…";
  try {
    const response=await fetch("/api/household/plans",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({program:el("house-program").value,bedrooms:Number(el("house-beds").value),cap:Number(el("house-cap").value)})});
    const result=await response.json();
    if(!response.ok) throw Error(result.detail || "تعذّر التوليد");
    el("house-status").textContent=result.plans.length?"مسودات للمراجعة المعمارية · الموقع غير مقيّم":"لم يجد البحث مسقطًا يجتاز الفحوص لهذا البرنامج.";
    result.plans.forEach((p,i)=>{
      const title=document.createElement("h3");title.textContent="المقترح "+(i+1)+" · "+p.area+" م²";
      const img=document.createElement("img");img.style.width="100%";img.alt=title.textContent;img.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(p.svg);
      el("house-results").append(title,img);
    });
  } catch(e){el("house-status").textContent=e.message;}
  finally{el("house-run").disabled=false;}
};
