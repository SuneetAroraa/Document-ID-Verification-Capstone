"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("upload");
const submit = byId("submit");
const statusText = byId("status");
const review = byId("review");
const actions = byId("actions");
const preview = byId("preview");
const progress = byId("progress");
let source;
let activeJob;

const labels = {
  name: "Name", id_number: "ID number", date_of_birth: "Date of birth",
  date_of_issue: "Date of issue", expiry_date: "Expiry date",
  landlord: "Landlord", tenant: "Tenant", property_address: "Property address",
  lease_start: "Lease start", lease_end: "Lease end",
};
const flagLabels = {
  missing: "Missing", low_confidence: "Low confidence", invalid_date: "Invalid date",
  invalid_date_order: "Date out of order", invalid_format: "Invalid format",
};

async function json(url, options) {
  const response = await fetch(url, { cache: "no-store", ...options });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Request failed.");
  }
  return data;
}

function addCell(row, value, className) {
  const cell = row.insertCell();
  cell.textContent = value;
  if (className) cell.className = className;
}

function showJob(job) {
  if (activeJob !== job.id) return;
  if (job.status === "failed") {
    statusText.textContent = job.error;
    submit.disabled = false;
    return;
  }
  if (!job.result) return;
  review.hidden = false;
  const pending = job.status === "pending_review";
  actions.hidden = !pending;
  submit.disabled = false;
  const status = {
    pending_review: "Awaiting reviewer decision.",
    approved: "Approved. Record finalized.",
    rejected: "Rejected. Review complete.",
  };
  statusText.textContent = status[job.status];
  byId("decision").textContent = pending ? "" : status[job.status];
  byId("document-type").textContent = job.document_type === "id_card"
    ? "Identity card" : "One-page rental agreement";
  if (job.has_preview && preview.hidden) {
    preview.src = `/api/jobs/${job.id}/preview`;
    preview.hidden = false;
  } else if (!job.has_preview) {
    preview.removeAttribute("src");
    preview.hidden = true;
  }
  const { fields, confidence, flags } = job.result;
  const body = byId("fields");
  body.replaceChildren();
  for (const [key, value] of Object.entries(fields)) {
    const row = body.insertRow();
    const warning = flags.filter((flag) => flag.field === key)
      .map((flag) => flagLabels[flag.code] || flag.code).join(", ");
    addCell(row, labels[key] || key);
    addCell(row, value || "—");
    addCell(row, key in confidence ? `${Math.round(100 * confidence[key])}%` : "—");
    addCell(row, warning || "—", warning ? "flag" : "");
  }
}

function handleEvent(event) {
  const item = progress.querySelector(`[data-stage="${event.stage}"]`);
  if (item) item.dataset.state = event.action;
  const entry = document.createElement("li");
  entry.textContent = `${item?.textContent || event.stage} · ${event.action}`;
  byId("audit").append(entry);
}

async function watch(id) {
  source?.close();
  activeJob = id;
  sessionStorage.setItem("verification-job", id);
  const job = await json(`/api/jobs/${id}`);
  byId("audit-panel").hidden = false;
  showJob(job);
  const events = new EventSource(`/api/jobs/${id}/events`);
  source = events;
  events.onmessage = async ({ data }) => {
    if (activeJob !== id) return;
    const event = JSON.parse(data);
    handleEvent(event);
    if (event.action === "failed" || event.stage === "review") {
      try {
        const latest = await json(`/api/jobs/${id}`);
        showJob(latest);
        if (["failed", "approved", "rejected"].includes(latest.status)
            && event.action === latest.status) events.close();
      } catch (error) {
        statusText.textContent = error.message;
      }
    } else if (["queued", "processing"].includes(job.status)) {
      statusText.textContent = "Processing document…";
    }
  };
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  source?.close();
  activeJob = null;
  sessionStorage.removeItem("verification-job");
  submit.disabled = true;
  review.hidden = true;
  preview.hidden = true;
  preview.removeAttribute("src");
  byId("audit").replaceChildren();
  for (const stage of progress.children) delete stage.dataset.state;
  statusText.textContent = "Uploading…";
  try {
    const job = await json("/api/jobs", { method: "POST", body: new FormData(form) });
    await watch(job.id);
  } catch (error) {
    statusText.textContent = error.message;
    submit.disabled = false;
  }
});

async function decide(decision) {
  const id = activeJob;
  for (const button of actions.querySelectorAll("button")) button.disabled = true;
  try {
    showJob(await json(`/api/jobs/${id}/decision`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    }));
  } catch (error) {
    byId("decision").textContent = error.message;
  } finally {
    for (const button of actions.querySelectorAll("button")) button.disabled = false;
  }
}

byId("approve").addEventListener("click", () => decide("approve"));
byId("reject").addEventListener("click", () => decide("reject"));
const previous = sessionStorage.getItem("verification-job");
if (previous) watch(previous).catch(() => sessionStorage.removeItem("verification-job"));
