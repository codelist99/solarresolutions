(() => {
  "use strict";

  const state = {
    password: sessionStorage.getItem("scrc_admin_password") || "",
    query: "", offset: 0, limit: 50, filteredTotal: 0, leads: [],
  };
  const $ = (id) => document.getElementById(id);
  const loginView = $("login-view");
  const adminView = $("admin-view");
  const rows = $("lead-rows");
  const message = $("admin-message");

  function setMessage(text, visible = true) {
    message.textContent = text || "";
    message.hidden = !visible || !text;
  }

  async function request(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        Authorization: `Bearer ${state.password}`,
        ...(options.headers || {}),
      },
    });
    let payload = {};
    try { payload = await response.json(); } catch {}
    if (!response.ok) {
      const error = new Error(payload.error || `Request failed (${response.status})`);
      error.status = response.status;
      throw error;
    }
    return payload;
  }

  function showLogin(error = "") {
    adminView.hidden = true; loginView.hidden = false;
    $("login-error").textContent = error;
    if (error) $("password").select();
  }
  function showAdmin() { loginView.hidden = true; adminView.hidden = false; }
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  function addText(parent, className, text) { parent.appendChild(el("span", className, text || "—")); }
  function formatDate(value) {
    if (!value) return "—";
    return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
  }
  function phoneDisplay(value) {
    const digits = String(value || "").replace(/\D/g, "");
    return digits.length === 10
      ? `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}`
      : value || "—";
  }
  function salesProcess(value) {
    const labels = { door_to_door: "Door-to-door", online_ad: "Online ad", cold_call: "Cold call", other: "Other" };
    return labels[value] || value || "—";
  }
  function detailItem(label, value, link) {
    const box = el("div", "detail-item");
    box.appendChild(el("span", "", label));
    if (link && value) {
      const anchor = el("a", "", value);
      anchor.href = link;
      if (link.startsWith("http")) { anchor.target = "_blank"; anchor.rel = "noopener noreferrer"; }
      const strong = el("strong"); strong.appendChild(anchor); box.appendChild(strong);
    } else box.appendChild(el("strong", "", value || "—"));
    return box;
  }

  function renderLead(lead) {
    const row = document.createElement("tr");
    const dateCell = document.createElement("td");
    addText(dateCell, "lead-name", formatDate(lead.createdAt));
    addText(dateCell, "subtle", `Lead #${lead.id}`);
    const nameCell = document.createElement("td");
    addText(nameCell, "lead-name", lead.fullName);
    addText(nameCell, "subtle", "EventsIQ survey");
    const contactCell = document.createElement("td");
    const contacts = el("div", "contact-links");
    const phone = el("a", "", phoneDisplay(lead.phone)); phone.href = `tel:${lead.phone || ""}`;
    const email = el("a", "", lead.email || "—"); email.href = `mailto:${lead.email || ""}`;
    contacts.append(phone, email); contactCell.appendChild(contacts);
    const summaryCell = document.createElement("td");
    const summary = el("div", "summary-list");
    addText(summary, "", `Misled: ${lead.misled || "—"}`);
    addText(summary, "subtle", `${lead.solarLoan || "Loan type unknown"} · ${salesProcess(lead.salesProcess)}`);
    if (String(lead.misled).toLowerCase() === "yes") addText(summary, "qualified-pill", "Likely qualified");
    summaryCell.appendChild(summary);
    const statusCell = document.createElement("td"); addText(statusCell, "status-pill", lead.status || "new");
    const actionCell = document.createElement("td");
    const toggle = el("button", "secondary-button details-button", "View details");
    toggle.type = "button"; actionCell.appendChild(toggle);
    row.append(dateCell, nameCell, contactCell, summaryCell, statusCell, actionCell);

    const detailsRow = el("tr", "details-row"); detailsRow.hidden = true;
    const detailsCell = el("td", "details-cell"); detailsCell.colSpan = 6;
    const panel = el("div", "details-panel");
    const grid = el("div", "detail-grid");
    grid.append(
      detailItem("Lied to or misled", lead.misled), detailItem("Lease or purchase", lead.solarLoan),
      detailItem("Sales process", salesProcess(lead.salesProcess)), detailItem("Consent", lead.consent ? "Yes" : "No"),
      detailItem("Phone", phoneDisplay(lead.phone), lead.phone ? `tel:${lead.phone}` : ""),
      detailItem("Email", lead.email, lead.email ? `mailto:${lead.email}` : ""),
      detailItem("TrustedForm certificate", lead.trustedFormCertUrl, lead.trustedFormCertUrl || ""),
      detailItem("EventsIQ lead ID", lead.eventsiqLeadId), detailItem("Click ID", lead.clickId),
      detailItem("Google click ID", lead.gclid), detailItem("Facebook click ID", lead.fbclid),
      detailItem("IP address", lead.ipAddress), detailItem("Landing page", lead.pageUrl, lead.pageUrl || ""),
      detailItem("Referrer", lead.referrer, lead.referrer || "")
    );
    panel.appendChild(grid);
    const trackingLabel = el("label", "", "Campaign and tracking details");
    trackingLabel.appendChild(el("pre", "tracking-box", JSON.stringify({
      query: lead.query || {}, params: lead.params || {}, runtimeData: lead.runtimeData || {}, geo: lead.geo || {},
    }, null, 2)));
    panel.appendChild(trackingLabel);

    const editor = el("div", "lead-editor");
    const statusLabel = el("label", "", "Status");
    const select = document.createElement("select");
    ["new", "contacted", "qualified", "closed", "not-qualified"].forEach((value) => {
      const option = el("option", "", value.replace("-", " "));
      option.value = value; option.selected = value === lead.status; select.appendChild(option);
    });
    statusLabel.appendChild(select);
    const notesLabel = el("label", "", "Notes");
    const notes = document.createElement("textarea"); notes.placeholder = "Add follow-up notes"; notes.value = lead.notes || "";
    notesLabel.appendChild(notes);
    const save = el("button", "primary-button", "Save changes"); save.type = "button";
    const saveMessage = el("span", "save-message");
    save.addEventListener("click", async () => {
      save.disabled = true; saveMessage.textContent = "Saving…";
      try {
        await request("/api/admin_leads", { method: "PATCH", body: JSON.stringify({ id: lead.id, status: select.value, notes: notes.value }) });
        lead.status = select.value; lead.notes = notes.value;
        statusCell.querySelector(".status-pill").textContent = lead.status; saveMessage.textContent = "Saved";
      } catch (error) { saveMessage.textContent = error.message; }
      finally { save.disabled = false; }
    });
    editor.append(statusLabel, notesLabel, save, saveMessage); panel.appendChild(editor);
    detailsCell.appendChild(panel); detailsRow.appendChild(detailsCell);
    toggle.addEventListener("click", () => {
      detailsRow.hidden = !detailsRow.hidden; toggle.textContent = detailsRow.hidden ? "View details" : "Hide details";
    });
    rows.append(row, detailsRow);
  }

  function render(payload) {
    state.leads = payload.leads || []; state.filteredTotal = Number(payload.filteredTotal || 0);
    rows.replaceChildren(); state.leads.forEach(renderLead); $("empty-state").hidden = state.leads.length > 0;
    $("stat-total").textContent = Number(payload.stats?.total || 0).toLocaleString();
    $("stat-today").textContent = Number(payload.stats?.today || 0).toLocaleString();
    $("stat-qualified").textContent = Number(payload.stats?.qualified || 0).toLocaleString();
    const first = state.filteredTotal ? state.offset + 1 : 0;
    const last = Math.min(state.offset + state.leads.length, state.filteredTotal);
    $("result-count").textContent = `${first}–${last} of ${state.filteredTotal.toLocaleString()} leads`;
    const page = Math.floor(state.offset / state.limit) + 1;
    const pages = Math.max(Math.ceil(state.filteredTotal / state.limit), 1);
    $("page-label").textContent = `Page ${page} of ${pages}`;
    $("previous-button").disabled = state.offset === 0;
    $("next-button").disabled = state.offset + state.limit >= state.filteredTotal;
  }

  async function loadLeads() {
    setMessage("");
    const params = new URLSearchParams({ limit: String(state.limit), offset: String(state.offset) });
    if (state.query) params.set("q", state.query);
    try { const payload = await request(`/api/admin_leads?${params}`); showAdmin(); render(payload); }
    catch (error) {
      if (error.status === 401) {
        sessionStorage.removeItem("scrc_admin_password"); state.password = ""; showLogin(error.message);
      } else { showAdmin(); setMessage(error.message); }
      throw error;
    }
  }
  function csvCell(value) {
    const string = value == null ? "" : typeof value === "object" ? JSON.stringify(value) : String(value);
    return `"${string.replaceAll('"', '""')}"`;
  }
  async function exportCsv() {
    const button = $("export-button"); button.disabled = true; button.textContent = "Preparing…";
    try {
      let offset = 0, all = [], total = 1;
      while (offset < total) {
        const params = new URLSearchParams({ limit: "200", offset: String(offset) });
        if (state.query) params.set("q", state.query);
        const payload = await request(`/api/admin_leads?${params}`);
        all = all.concat(payload.leads || []); total = Number(payload.filteredTotal || 0); offset += 200;
      }
      const columns = ["id", "createdAt", "status", "fullName", "phone", "email", "misled", "solarLoan", "salesProcess", "trustedFormCertUrl", "eventsiqLeadId", "clickId", "gclid", "fbclid", "pageUrl", "query", "notes"];
      const csv = [columns.join(","), ...all.map((lead) => columns.map((key) => csvCell(lead[key])).join(","))].join("\r\n");
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
      link.download = `solar-resolution-leads-${new Date().toISOString().slice(0, 10)}.csv`;
      link.click(); URL.revokeObjectURL(link.href);
    } catch (error) { setMessage(error.message); }
    finally { button.disabled = false; button.textContent = "Export CSV"; }
  }

  $("login-form").addEventListener("submit", async (event) => {
    event.preventDefault(); state.password = $("password").value;
    sessionStorage.setItem("scrc_admin_password", state.password); $("login-error").textContent = "";
    try { await loadLeads(); } catch {}
  });
  $("search-form").addEventListener("submit", async (event) => {
    event.preventDefault(); state.query = $("search").value.trim(); state.offset = 0;
    try { await loadLeads(); } catch {}
  });
  $("refresh-button").addEventListener("click", () => loadLeads().catch(() => {}));
  $("export-button").addEventListener("click", exportCsv);
  $("logout-button").addEventListener("click", () => {
    sessionStorage.removeItem("scrc_admin_password"); state.password = ""; $("password").value = ""; showLogin();
  });
  $("previous-button").addEventListener("click", () => { state.offset = Math.max(0, state.offset - state.limit); loadLeads().catch(() => {}); });
  $("next-button").addEventListener("click", () => { state.offset += state.limit; loadLeads().catch(() => {}); });
  if (state.password) loadLeads().catch(() => {}); else showLogin();
})();
