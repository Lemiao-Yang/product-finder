const byId = (id) => document.getElementById(id);
const form = byId("search-form");
const message = byId("message");
const grid = byId("grid");
const chips = byId("chips");

const userId = crypto.randomUUID();
const sessionId = crypto.randomUUID();
const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const labels = { name: "Name", category: "Category", min_price: "Min price", max_price: "Max price", color: "Color" };
const stages = { parsing_intent: "Parsing intent", executing_tool: "Executing tool" };

let catalog = [];
let products = [];
let constraints = {};
let busy = false;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function show(id, text) {
  const node = byId(id);
  node.textContent = text;
  node.hidden = !text;
}

function renderProducts() {
  grid.replaceChildren();
  for (const product of products) {
    const card = element("article", "", "card");
    const image = element("img");
    image.src = product.image;
    image.alt = "";
    const content = element("div", "", "card-content");
    content.append(
      element("h3", product.name),
      element("p", product.category),
      element("p", product.description),
      element("strong", money.format(product.price)),
    );
    card.append(image, content);
    grid.append(card);
  }
  show("empty", products.length ? "" : "No matching products.");
}

function renderSkeletons() {
  show("empty", "");
  grid.replaceChildren();
  for (let i = 0; i < (products.length || 4); i++) {
    const card = element("div", "", "card skeleton");
    card.setAttribute("aria-hidden", "true");
    const content = element("div", "", "card-content");
    content.append(element("div", "", "line"), element("div", "", "line"), element("div", "", "line"));
    card.append(element("div", "", "image-placeholder"), content);
    grid.append(card);
  }
}

function labelFor(key, value) {
  const formatted = key.endsWith("_price") ? money.format(value) : String(value);
  return `${labels[key] || key}: ${formatted}`;
}

function chipButton(text, action, className) {
  const button = element("button", text, className);
  button.type = "button";
  button.disabled = busy;
  button.addEventListener("click", action);
  return button;
}

function renderChips() {
  chips.replaceChildren();
  const entries = Object.entries(constraints);
  for (const [key, value] of entries) {
    const label = labelFor(key, value);
    const button = chipButton(`${label} ×`, () => {
      const next = { ...constraints };
      delete next[key];
      updateConstraints(next);
    });
    button.dataset.filter = key;
    button.setAttribute("aria-label", `Remove ${label}`);
    chips.append(button);
  }
  if (entries.length > 1) {
    chips.append(chipButton("Clear All", () => updateConstraints({}), "clear"));
  }
  chips.hidden = entries.length === 0;
}

function renderInspector(tool, status, milliseconds) {
  const log = byId("tool-log");
  log.replaceChildren();
  const fields = { "Tool name": tool?.name || "None", "Request status": status, "Round trip": `${milliseconds} ms` };
  for (const [key, value] of Object.entries(fields)) {
    log.append(element("dt", key), element("dd", String(value)));
  }
  for (const [key, value] of Object.entries(tool?.parameters || {})) {
    log.append(element("dt", labels[key] || key), element("dd", key.endsWith("_price") ? money.format(value) : String(value)));
  }
  byId("inspector").hidden = false;
}

function setBusy(value) {
  busy = value;
  byId("submit").disabled = value;
  grid.setAttribute("aria-busy", String(value));
  renderChips();
}

// Each line from the search API is one JSON event. A chunk can contain partial lines.
async function readSearch(response) {
  let buffer = "";
  let result;
  const stream = response.body.pipeThrough(new TextDecoderStream());
  function handleLine(line) {
    if (!line.trim()) return;
    const event = JSON.parse(line);
    if (event.type === "stage" && stages[event.stage]) show("status", stages[event.stage]);
    if (event.type === "result") result = event;
    if (event.type === "error") throw new Error(event.message);
  }
  for await (const chunk of stream) {
    const lines = (buffer + chunk).split("\n");
    buffer = lines.pop();
    lines.forEach(handleLine);
  }
  handleLine(buffer);
  if (!result) throw new Error("The server ended the search without returning results.");
  return result;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const prompt = message.value.trim();
  if (busy || !prompt) return;

  setBusy(true);
  show("error", "");
  show("status", "Connecting / warming");
  renderSkeletons();
  const started = performance.now();
  const slowTimer = setTimeout(() => { byId("slow").hidden = false; }, 1500);
  let status = "Connection failed";
  try {
    const response = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, session_id: sessionId, message: prompt }),
    });
    status = `HTTP ${response.status}`;
    if (!response.ok) throw new Error(`Search failed (${status}).`);
    const result = await readSearch(response);
    const elapsed = Math.round(performance.now() - started);
    clearTimeout(slowTimer);
    byId("slow").hidden = true;

    show("status", "Rendering");
    constraints = result.constraints;
    products = result.products;
    catalog = result.catalog;
    renderInspector(result.tool, status, elapsed);
    show("answer", result.response);
    renderProducts();
    message.value = "";
    // Give the browser a frame to paint the rendering status.
    requestAnimationFrame(() => requestAnimationFrame(() => show("status", "")));
  } catch (error) {
    renderInspector(null, `${status} · Search failed`, Math.round(performance.now() - started));
    show("error", error.message);
    show("status", "");
    if (catalog.length) renderProducts();
    else {
      grid.replaceChildren();
      show("empty", "Search to see matching products.");
    }
  } finally {
    clearTimeout(slowTimer);
    byId("slow").hidden = true;
    setBusy(false);
  }
});

// Recompute the grid immediately. The server then confirms and saves the same filters.
async function updateConstraints(next) {
  if (busy) return;
  const previous = { constraints, products };
  constraints = next;
  products = catalog.filter((product) => Object.entries(next).every(([key, value]) => {
    if (key === "min_price") return product.price >= value;
    if (key === "max_price") return product.price <= value;
    return product[key] === value;
  }));

  setBusy(true);
  show("error", "");
  renderProducts();
  try {
    const response = await fetch("/api/constraints", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, session_id: sessionId, constraints: next }),
    });
    if (!response.ok) throw new Error(`Could not save the filters (HTTP ${response.status}). Please try again.`);
    const result = await response.json();
    constraints = result.constraints;
    products = result.products;
    show("answer", "");
    byId("inspector").hidden = true;
  } catch (error) {
    constraints = previous.constraints;
    products = previous.products;
    show("error", error.message);
  } finally {
    setBusy(false);
    renderProducts();
  }
}
