"use strict";
(() => {
  const filters = document.querySelector("#filters");
  if (!filters) return;
  const query = filters.querySelector("input");
  const date = filters.querySelector("select");
  const buttons = [...filters.querySelectorAll("[data-mode]")];
  const sections = [...document.querySelectorAll("[data-phase]")];
  const games = [...document.querySelectorAll("[data-day]")];
  const normalize = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim();
  const names = games.map(g => normalize([...g.querySelectorAll(".fixture span")].map(s=>s.textContent).join(" ")));
  const dates = [...new Set(games.map(g => g.dataset.day))];
  dates.sort((a,b)=>a.split("/").reverse().join("").localeCompare(b.split("/").reverse().join("")));
  dates.forEach(day => date.add(new Option(day,day)));
  let mode = "all";
  function render() {
    const term = normalize(query.value);
    let count = 0;
    games.forEach((game,i) => {
      const visible = (!date.value || date.value === game.dataset.day) && names[i].includes(term)
        && (mode === "all" || game.closest("[data-phase]").dataset.phase === mode
            || (mode === "prices" && game.querySelector(".price")));
      game.hidden = !visible;
      if (visible) count++;
    });
    sections.forEach(section => {
      const total = section.querySelectorAll("[data-day]:not([hidden])").length;
      section.hidden = !total && (mode !== "all" || !!term || !!date.value);
      section.querySelector("output").textContent = total;
    });
    buttons.forEach(b => b.setAttribute("aria-pressed",String(mode === b.dataset.mode)));
    document.querySelector("#counter").textContent = count ? count+" de "+games.length+" partidos" : "Sin coincidencias. Prueba otra fecha o limpia los filtros.";
    document.querySelector(".columns").classList.toggle("single",sections.some(s=>s.hidden));
  }
  buttons.forEach(b => b.onclick = () => {mode = b.dataset.mode; render()});
  query.oninput = date.onchange = render;
  filters.querySelector("#clear").onclick = () => {
    mode = "all"; query.value = date.value = ""; render(); query.focus();
  };
  render();
  filters.hidden = false;
})();
