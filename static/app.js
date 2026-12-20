const form = document.querySelector("#analyze-form");
const submitButton = document.querySelector("#submit-button");
const errorMessage = document.querySelector("#error-message");
const resultsContent = document.querySelector("#results-content");
const resultCount = document.querySelector("#result-count");

function splitList(value) {
  return value.split(",").map((part) => part.trim()).filter(Boolean);
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function renderMessage(message, urgent = false) {
  resultsContent.replaceChildren(element("div", `summary-banner${urgent ? " urgent" : ""}`, message));
  resultCount.textContent = urgent ? "Urgent review" : "No matches";
}

function renderResult(item) {
  const card = element("article", "result-card");
  const top = element("div", "card-top");
  const titleWrap = element("div");
  titleWrap.append(element("h3", "drug-name", item.medicine_name || "Unnamed catalogue entry"));
  if (item.ingredients) titleWrap.append(element("p", "ingredients", item.ingredients));
  top.append(titleWrap, element("span", "score", `Text match ${Number(item.text_similarity_score || 0).toFixed(2)}`));
  card.append(top);

  const body = element("div", "card-body");
  const sections = [
    ["Documented uses", item.documented_uses],
    ["Recorded side effects", item.side_effects]
  ];
  for (const [heading, value] of sections) {
    if (!value) continue;
    const section = element("section", "result-section");
    section.append(element("h4", "", heading), element("p", "", value));
    body.append(section);
  }

  const safety = element("section", "result-section");
  safety.append(element("h4", "", "Safety review"));
  const isRisk = item.safety_status === "RISK_IDENTIFIED";
  safety.append(element("span", `safety-badge${isRisk ? " risk" : ""}`, isRisk ? "POTENTIAL RISK FLAGGED" : "SAFETY NOT ESTABLISHED"));
  if (Array.isArray(item.safety_notes) && item.safety_notes.length) {
    const list = element("ul", "safety-list");
    for (const note of item.safety_notes) list.append(element("li", "", note));
    safety.append(list);
  }
  body.append(safety);

  if (item.notice) body.append(element("div", "card-notice", item.notice));
  if (item.source_link) {
    try {
      const source = new URL(item.source_link, window.location.origin);
      if (source.protocol === "http:" || source.protocol === "https:") {
        const link = element("a", "source-link", "Open source record ↗");
        link.href = source.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        body.append(link);
      }
    } catch { /* Ignore malformed source links from the dataset. */ }
  }
  card.append(body);
  return card;
}

function renderResponse(data) {
  if (data.status === "URGENT_REVIEW") {
    renderMessage(data.message || "Potential emergency warning phrase detected. Clinical assessment is required.", true);
    return;
  }
  const results = Array.isArray(data.results) ? data.results : [];
  if (!results.length) {
    renderMessage(data.message || "No catalogue entry met the text-relevance cutoff.");
    return;
  }
  resultCount.textContent = `${results.length} ${results.length === 1 ? "entry" : "entries"}`;
  const fragment = document.createDocumentFragment();
  fragment.append(element("div", "summary-banner", data.message || "Review the matches and patient-specific safety information."));
  results.forEach((item) => fragment.append(renderResult(item)));
  resultsContent.replaceChildren(fragment);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  errorMessage.hidden = true;
  errorMessage.textContent = "";
  resultsContent.replaceChildren(element("div", "loading-state", ""));
  const loading = resultsContent.querySelector(".loading-state");
  loading.append(element("div", "spinner"), element("span", "", "Searching catalogue…"));
  resultCount.textContent = "Searching";
  submitButton.disabled = true;

  const ageValue = document.querySelector("#age").value;
  const payload = {
    symptoms: document.querySelector("#symptoms").value.trim(),
    age: ageValue ? Number(ageValue) : null,
    allergies: splitList(document.querySelector("#allergies").value),
    conditions: splitList(document.querySelector("#conditions").value),
    current_medicines: splitList(document.querySelector("#medicines").value),
    pregnant_or_breastfeeding: document.querySelector("#pregnant").checked,
    top_k: Number(document.querySelector("#top-k").value),
    min_similarity: Number(document.querySelector("#threshold").value)
  };

  try {
    const response = await fetch("/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || `Request failed (${response.status}).`);
    renderResponse(data);
  } catch (error) {
    resultsContent.replaceChildren(element("div", "empty-state", ""));
    const state = resultsContent.querySelector(".empty-state");
    state.append(element("h3", "", "Could not reach the model"), element("p", "", "Confirm the API is running, then try again."));
    resultCount.textContent = "Connection issue";
    errorMessage.textContent = error.message || "The request failed. Please try again.";
    errorMessage.hidden = false;
  } finally {
    submitButton.disabled = false;
  }
});
