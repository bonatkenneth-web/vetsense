"use strict";

(() => {
  let token = null;
  let page = 1;
  let pages = 0;
  const byId = (id) => document.getElementById(id);
  const status = (message) => { byId("status").textContent = message; };

  async function api(path) {
    const response = await fetch(path, {
      headers: { Authorization: `Bearer ${token}` }, cache: "no-store",
    });
    if (!response.ok) {
      let message = `Request failed (${response.status}).`;
      try { message = (await response.json()).error || message; } catch (_) { /* keep generic status */ }
      throw new Error(message);
    }
    return response.json();
  }

  async function loadCases() {
    status("Loading case summaries…");
    const parameters = new URLSearchParams({
      q: byId("query").value, assignment: byId("assignment").value,
      review: byId("review").value, page: String(page), page_size: "25",
    });
    try {
      const body = await api(`/api/v1/admin/review-cases?${parameters}`);
      const rows = byId("case-rows");
      rows.replaceChildren();
      for (const item of body.cases) {
        const row = document.createElement("tr");
        for (const value of [
          item.case_type === "contribution" ? "Synced contribution" : "Legacy case",
          item.case_ref,
          `${item.bird_type || "Poultry"}: ${item.visible_symptoms || "No symptom text recorded"}`,
          item.is_assigned ? "Assigned" : "Unassigned",
          `${item.review_count} review event(s)`,
        ]) {
          const cell = document.createElement("td");
          cell.textContent = value;
          row.append(cell);
        }
        rows.append(row);
      }
      pages = body.pages;
      byId("page-summary").textContent = `Page ${body.page} of ${body.pages} · ${body.total} case(s)`;
      byId("previous").disabled = body.page <= 1;
      byId("next").disabled = body.page >= body.pages;
      status("Case summaries loaded.");
    } catch (error) {
      status(error.message);
    }
  }

  byId("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    status("Signing in…");
    try {
      const response = await fetch("/api/v1/login", {
        method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store",
        body: JSON.stringify({ username: byId("username").value, password: byId("password").value }),
      });
      if (!response.ok) throw new Error("Sign-in failed. Check the administrator account.");
      const body = await response.json();
      if (body.role !== "administrator") throw new Error("An administrator account is required.");
      token = body.access_token;
      byId("password").value = "";
      byId("login-panel").hidden = true;
      byId("workspace").hidden = false;
      page = 1;
      await loadCases();
    } catch (error) {
      token = null;
      status(error.message);
    }
  });

  byId("filters").addEventListener("submit", (event) => {
    event.preventDefault();
    page = 1;
    void loadCases();
  });
  byId("previous").addEventListener("click", () => { if (page > 1) { page -= 1; void loadCases(); } });
  byId("next").addEventListener("click", () => { if (page < pages) { page += 1; void loadCases(); } });
  byId("logout").addEventListener("click", () => {
    token = null;
    byId("workspace").hidden = true;
    byId("login-panel").hidden = false;
    byId("case-rows").replaceChildren();
    status("Signed out.");
  });
})();
