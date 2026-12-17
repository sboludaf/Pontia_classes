const $ = (id) => document.getElementById(id);
const money = (cents) => new Intl.NumberFormat("es-ES", {
  style: "currency", currency: "EUR"
}).format(cents / 100);
const labels = {
  gordo: "El Gordo", segundo: "Segundo", tercero: "Tercero",
  cuarto: "Cuartos", quinto: "Quintos"
};

let current = null;
let busy = false;

async function request(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = "No se pudo conectar. Vuelve a intentarlo.";
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch (_) { /* Keep the network error message. */ }
    throw new Error(detail);
  }
  return response.json();
}

function showError(error) {
  $("message").textContent = error instanceof TypeError
    ? "No hay conexión con el servidor. Recarga la página y vuelve a intentarlo."
    : error.message;
  $("message").hidden = false;
}

function clearError() {
  $("message").hidden = true;
  $("message").textContent = "";
}

function cell(row, text, label, className = "") {
  const td = document.createElement("td");
  td.textContent = text;
  td.dataset.label = label;
  if (className) td.className = className;
  row.append(td);
  return td;
}

function render(data) {
  current = data;
  const drawn = Boolean(data.draw);
  $("prize-total").textContent = drawn ? money(data.total_prize_cents) : "Pendiente";
  $("stake-total").textContent = money(data.total_stake_cents);
  $("ticket-count").textContent = String(data.tickets.length);
  $("draw-state").textContent = drawn
    ? "Resultado de la simulación de 2026"
    : "Todavía no has simulado el sorteo.";
  $("draw-button").textContent = drawn ? "Repetir simulación" : "Simular sorteo";

  const rows = $("ticket-rows");
  rows.replaceChildren();
  for (const ticket of data.tickets) {
    const row = document.createElement("tr");
    cell(row, ticket.number, "Número", "ticket-number");
    cell(row, money(ticket.stake_cents), "Juegas");
    cell(row, drawn ? (ticket.prize_name || "Sin premio") : "Pendiente", "Resultado");
    cell(row, drawn ? money(ticket.prize_cents) : "—", "Premio", ticket.prize_cents ? "winning" : "");
    const actions = cell(row, "", "");
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "delete-button";
    remove.textContent = "Quitar";
    remove.setAttribute("aria-label", `Quitar el número ${ticket.number}`);
    remove.addEventListener("click", () => deleteTicket(ticket.id, ticket.number, remove));
    actions.append(remove);
    rows.append(row);
  }
  $("table-wrap").hidden = !data.tickets.length;
  $("empty-state").hidden = Boolean(data.tickets.length);
  $("draw-detail").hidden = !drawn;
  if (drawn) {
    $("draw-detail").textContent = Object.entries(labels)
      .map(([key, label]) => `${label}: ${data.draw[key].join(", ")}`)
      .join("  |  ");
  }
}

async function perform(task, button) {
  if (busy) return;
  busy = true;
  clearError();
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  try {
    render(await task());
  } catch (error) {
    showError(error);
  } finally {
    busy = false;
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

async function deleteTicket(id, number, button) {
  if (!window.confirm(`¿Quitar el número ${number} de tu resguardo?`)) return;
  await perform(() => request(`/api/tickets/${id}`, { method: "DELETE" }), button);
}

$("ticket-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const numberInput = $("ticket-number");
  const stakeInput = $("ticket-stake");
  const validNumber = /^[0-9]{5}$/.test(numberInput.value);
  const validStake = stakeInput.value !== "" &&
    /^\d+(\.\d{1,2})?$/.test(stakeInput.value) &&
    Number(stakeInput.value) >= 0.01 && Number(stakeInput.value) <= 20;
  numberInput.setAttribute("aria-invalid", String(!validNumber));
  stakeInput.setAttribute("aria-invalid", String(!validStake));
  $("number-help").textContent = validNumber ? "Conserva los ceros iniciales." : "Escribe exactamente cinco cifras.";
  $("stake-help").textContent = validStake ? "Entre 0,01 € y 20 € por registro." : "Escribe un importe entre 0,01 y 20 € con hasta dos decimales.";
  if (!validNumber || !validStake) {
    (validNumber ? stakeInput : numberInput).focus();
    return;
  }
  await perform(
    () => request("/api/tickets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ number: numberInput.value, stake_eur: stakeInput.value })
    }),
    $("ticket-form").querySelector("button")
  );
  if (!$("message").hidden) return;
  numberInput.value = "";
  numberInput.removeAttribute("aria-invalid");
  stakeInput.removeAttribute("aria-invalid");
  numberInput.focus();
});

$("draw-button").addEventListener("click", () => {
  const replace = Boolean(current && current.draw);
  if (replace && !window.confirm("¿Repetir la simulación? El resultado anterior se sustituirá.")) return;
  perform(
    () => request("/api/draw", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ replace })
    }),
    $("draw-button")
  );
});

async function load() {
  $("empty-state").querySelector("strong").textContent = "Cargando resguardo…";
  $("empty-state").querySelector("p").textContent = "Consultando tus números guardados.";
  try {
    render(await request("/api/state"));
  } catch (error) {
    $("empty-state").querySelector("strong").textContent = "No se pudo cargar el resguardo.";
    $("empty-state").querySelector("p").textContent = "Comprueba la conexión y recarga la página.";
    showError(error);
  }
}

load();
