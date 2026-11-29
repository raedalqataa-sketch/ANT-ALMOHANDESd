import {drawing} from "/composition/plan-drawing.mjs";
import {streamRequest} from "/composition/stream.mjs";

const get = id => document.getElementById(id);
const status = message => {get("status").textContent=message;};
let brief, upper;
const journalKey="ant-client-journey-v2";
function remember(result) {
  try {
    sessionStorage.setItem(journalKey,JSON.stringify({
      brief,upper:{children:upper.children,child_area_m2:Number(get("upper-area").value),
        child_min_side_m:Number(get("upper-side").value)},result,
      input:{name:get("name").value,description:get("description").value,children:get("children").value},
    }));
  } catch {
    status("تعذّر حفظ قائمة المقترحات لهذه العلامة. يمكنك العودة بزر المتصفح.");
  }
}
function panel(name) {
  for (const [id,step] of [["input","input"],["review","review"],["results","results"]]) {
    get(id).hidden=id!==name;
    if (id===name) get("step-"+step).setAttribute("aria-current","step");
    else get("step-"+step).removeAttribute("aria-current");
  }
  get(name).querySelector("[tabindex]")?.focus();
}
async function json(path, body) {
  const response=await fetch(path,body===undefined?undefined:{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),
  });
  const data=await response.json();
  if (!response.ok) throw Error(typeof data.detail==="string"?data.detail:"تعذّر إكمال الطلب. راجع حقول البرنامج.");
  return data;
}
function reviewRooms() {
  get("rooms").replaceChildren();
  for (const room of brief.rooms) {
    const label=document.createElement("label"), input=document.createElement("input");
    label.textContent=room.name+(room.count>1?" × "+room.count:"")+" · م²";
    Object.assign(input,{type:"number",min:1,step:"any",required:true,value:room.min_area});
    input.onchange=()=>{room.min_area=input.valueAsNumber;};
    label.append(input);
    get("rooms").append(label);
  }
}
get("brief-form").onsubmit=async event=>{
  event.preventDefault();
  get("prepare").disabled=true;
  status("جارٍ تجهيز برنامج الأسرة…");
  try {
    const reference=await json("/composition/reference-brief.json");
    const {plot_width,plot_depth,setbacks,...program}=reference;
    const projectName=get("name").value.trim();
    if (!projectName) throw Error("أدخل اسم المشروع.");
    brief={...program,project_name:projectName};
    upper={children:Number(get("children").value),child_area_m2:11.5,child_min_side_m:2.7};
    const text=get("description").value.trim();
    const unresolved=get("unresolved");
    unresolved.hidden=true;
    if (text) {
      const draft=await json("/api/v3/concepts/program-draft",{brief,text});
      brief=draft.brief;
      if (draft.upper_program) upper=draft.upper_program;
      if (draft.unresolved.length) {
        unresolved.hidden=false;
        unresolved.replaceChildren(document.createTextNode("عبارات تحتاج مراجعة: "+draft.unresolved.join("، ")+" "));
        const label=document.createElement("label"), confirm=document.createElement("input");
        confirm.type="checkbox";confirm.required=true;confirm.setAttribute("form","review-form");
        label.append(confirm, "راجعت الاستثناءات وأوافق على البرنامج المعروض");
        unresolved.append(label);
      }
    }
    get("upper-area").value=upper.child_area_m2;
    get("upper-side").value=upper.child_min_side_m;
    reviewRooms();
    panel("review");
    status("");
  }catch(error){status(error.message);}
  finally{get("prepare").disabled=false;}
};
get("edit-input").onclick=()=>{panel("input");status("");};
get("edit-review").onclick=()=>{panel("review");status("");};

function addText(parent,tag,text) {
  const item=document.createElement(tag);
  item.textContent=text;
  parent.append(item);
  return item;
}
function button(parent,label,action) {
  const item=addText(parent,"button",label);
  item.type="button";item.onclick=action;
  return item;
}
function showAlternatives(result) {
  const plans=get("alternatives");
  plans.replaceChildren();
  get("summary").textContent=result.proposals.length+" من 3 مقترحات اجتازت فحوص التوليد · الموقع غير مقيّم";
  for (const [index,proposal] of result.proposals.entries()) {
    const card=document.createElement("article");
    card.className="option";plans.append(card);
    addText(card,"h3","المقترح "+(index+1));
    const [west,east,south]=proposal.upper_wing_group;
    addText(card,"p",`غرف الأبناء حول الصالة: ${west} غربًا · ${east} شرقًا · ${south} جنوبًا`);
    const tabs=document.createElement("div"), preview=document.createElement("div");
    tabs.className="floor-tabs";card.append(tabs,preview);
    function floor(level) {
      for (const [i,item] of [...tabs.children].entries()) item.setAttribute("aria-pressed",String(i===level));
      preview.replaceChildren(drawing({
        rooms_by_floor:[proposal.rooms_by_floor[level]],halls_by_floor:[proposal.halls_by_floor[level]],
        opening_model_009:[proposal.opening_model_009[level]],brief_snapshot:proposal.brief_snapshot,
        slab_openings_by_floor:[proposal.slab_openings_by_floor?.[level]||[]],
        entrance_platforms:level===0?proposal.entrance_platforms:[],
      }));
    }
    button(tabs,"الأرضي",()=>floor(0));button(tabs,"الأول",()=>floor(1));floor(0);
    const actions=document.createElement("div");actions.className="actions";card.append(actions);
    button(actions,"اختيار الواجهات",()=>{
      try {
        const key=crypto.randomUUID();
        sessionStorage.setItem("ant-facade-plan:"+key,JSON.stringify(proposal));
        location.href="/facades/?plan="+encodeURIComponent(key)+"&from=journey";
      } catch(error){status(error.message);}
    }).className="primary";
    button(actions,"فتح المحرّر",async event=>{
      const control=event.currentTarget;
      control.disabled=true;
      try {
        const session=await json("/api/editor/sessions",{proposal});
        location.href="/editor/?session="+encodeURIComponent(session.session_id)+"&from=journey";
      } catch(error){status(error.message);control.disabled=false;}
    });
  }
  const failures=[...new Set(result.failures.map(item=>item.reason))];
  if(result.proposals.length<3) addText(plans,"p",
    "تعذّر توليد باقي البدائل ضمن البحث الحالي."+ (failures.length?" نتائج الفحص: "+failures.join("؛ "):""));
  panel("results");
}
get("review-form").onsubmit=async event=>{
  event.preventDefault();
  get("generate").disabled=true;
  get("edit-input").disabled=true;
  status("جارٍ إعداد المساقط…");
  try {
    const query=new URLSearchParams({
      first_floor:true,max_results:3,children:upper.children,
      child_area_m2:get("upper-area").value,child_min_side_m:get("upper-side").value,
    });
    const result=await streamRequest("/api/v3/concepts/clustered/stream?"+query,brief,event=>{
      status(event.percent+"% · "+event.detail);
    });
    showAlternatives(result);
    status("");
    remember(result);
  }catch(error){status(error.message);}
  finally{get("generate").disabled=false;get("edit-input").disabled=false;}
};

try {
  const saved=JSON.parse(sessionStorage.getItem(journalKey));
  if (saved) {
    ({brief,upper}=saved);
    for (const [key,value] of Object.entries(saved.input)) get(key).value=value;
    get("upper-area").value=upper.child_area_m2;
    get("upper-side").value=upper.child_min_side_m;
    reviewRooms();
    showAlternatives(saved.result);
  }
} catch {
  sessionStorage.removeItem(journalKey);
}
