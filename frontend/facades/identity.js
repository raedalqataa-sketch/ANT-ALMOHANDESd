import {planSource, facadeChoiceKey} from "/composition/selected-plan.mjs";

async function load() {
  const params = new URLSearchParams(location.search);
  const style = params.get("style");
  const back = document.querySelector("#back");
  if (style) {
    const {query} = planSource();
    back.href = "/facades/" + query;
    if (!sessionStorage.getItem(facadeChoiceKey(query, style))) throw Error("اختر تكوين الواجهات أولًا.");
  } else {
    back.href = "/composition/?strategy=clustered";
    back.textContent = "توليد المساقط";
  }
  const response = await fetch("./identities.json");
  if (!response.ok) throw Error("تعذّر تحميل دليل الهويات.");
  const profiles = await response.json();
  for (const [country, title] of [["SA","العمارة السعودية"],["YE","العمارة اليمنية"]]) {
    const heading = document.createElement("h2");
    heading.textContent = title;
    const grid = document.createElement("div");
    grid.className = "gallery";
    document.querySelector("#gallery").append(heading, grid);
    for (const profile of profiles.filter(item => item.country === country)) {
      const card = document.createElement("article");
      const image = new Image();
      image.loading = "lazy";
      image.referrerPolicy = "no-referrer";
      image.alt = profile.name;
      image.src = profile.image;
      const caption = document.createElement("small");
      caption.textContent = profile.image_label ?? (country === "SA" ? "مثال توضيحي من دليل العمارة السعودية" : "صورة الموقع من مركز التراث العالمي");
      const choose = document.createElement(style ? "button" : "h3");
      choose.textContent = profile.name;
      if (style) choose.onclick = () => {
        params.set("identity",profile.id);
        location.href = "/massing/?" + params;
      };
      const summary = document.createElement("p");
      summary.textContent = profile.summary;
      const source = document.createElement("a");
      source.href = profile.source;
      source.target = "_blank";
      source.rel = "noreferrer";
      source.textContent = "المرجع المعماري والصورة";
      const imageLink = document.createElement("a");
      imageLink.href = profile.image_source || profile.source;
      imageLink.target = "_blank";
      imageLink.rel = "noreferrer";
      imageLink.append(image);
      card.append(imageLink, caption, choose, summary, source);
      grid.append(card);
    }
  }
}
load().catch(error => document.querySelector("#status").textContent = error.message);
