"use strict";

(() => {
  let token = null;
  let selectedCase = null;
  let photoUrl = null;
  const byId = (id) => document.getElementById(id);
  const status = (message) => { byId("status").textContent = message; };

  async function request(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const response = await fetch(path, { ...options, headers, cache: "no-store" });
    if (!response.ok) {
      let message = `Request failed (${response.status}).`;
      try { message = (await response.json()).error || message; } catch (_) { /* keep generic status */ }
      throw new Error(message);
    }
    return response;
  }

  function clearPhoto() {
    if (photoUrl) URL.revokeObjectURL(photoUrl);
    photoUrl = null;
    byId("photo").hidden = true;
    byId("photo").removeAttribute("src");
  }

  async function loadCases() {
    const response = await request("/api/v1/reviewer/cases");
    const body = await response.json();
    const list = byId("case-list");
    list.replaceChildren();
    if (!body.cases.length) {
      const empty = document.createElement("p");
      empty.textContent = "There are no cases currently assigned to this account.";
      list.append(empty);
      return;
    }
    for (const item of body.cases) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "case-button secondary";
      button.textContent = `${item.bird_type || item.animal_group || "Poultry case"} · ${item.created_at || "date unavailable"}`;
      button.addEventListener("click", () => selectCase(item));
      list.append(button);
    }
  }

  async function selectCase(item) {
    selectedCase = item;
    const caseRef = item.case_ref || String(item.observation_id);
    byId("case-details").textContent = [
      `Case reference: ${caseRef}`,
      `Farmer-reported observations: ${item.visible_symptoms || "Not provided"}`,
      `Reported duration: ${item.affected_duration || "Not provided"}`,
      `Farmer category: ${item.image_category || "Not provided"}`,
    ].join("\n\n");
    byId("case-details").style.whiteSpace = "pre-wrap";
    byId("review-panel").hidden = false;
    clearPhoto();
    const photoList = byId("photo-list");
    photoList.replaceChildren();
    if (item.case_type === "contribution") {
      try {
        const response = await request(`/api/v1/reviewer/contributions/${encodeURIComponent(caseRef)}/photos`);
        const body = await response.json();
        if (!body.photos.length) status("Case opened. No photographs currently have veterinary review-sharing consent.");
        for (const photo of body.photos) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "secondary";
          button.textContent = `View photo ${photo.photo_id}`;
          button.addEventListener("click", () => loadContributionPhoto(caseRef, photo.photo_id));
          photoList.append(button, document.createTextNode(" "));
        }
        if (body.photos.length) await loadContributionPhoto(caseRef, body.photos[0].photo_id);
      } catch (error) {
        status(`Case opened. Photo list unavailable: ${error.message}`);
      }
    } else {
      try {
        const response = await request(`/api/v1/reviewer/cases/${encodeURIComponent(caseRef)}/photo`);
        photoUrl = URL.createObjectURL(await response.blob());
        byId("photo").src = photoUrl;
        byId("photo").hidden = false;
      } catch (error) {
        status(`Case opened. Photograph unavailable: ${error.message}`);
      }
    }
    await loadHistory();
  }

  async function loadContributionPhoto(caseRef, photoId) {
    if (!selectedCase || selectedCase.case_ref !== caseRef) return;
    try {
      const response = await request(`/api/v1/reviewer/contributions/${encodeURIComponent(caseRef)}/photos/${encodeURIComponent(photoId)}`);
      clearPhoto();
      photoUrl = URL.createObjectURL(await response.blob());
      byId("photo").src = photoUrl;
      byId("photo").hidden = false;
    } catch (error) {
      status(`Photograph unavailable: ${error.message}`);
    }
  }

  async function loadHistory() {
    if (!selectedCase) return;
    const caseRef = selectedCase.case_ref || String(selectedCase.observation_id);
    const prefix = selectedCase.case_type === "contribution" ? "contributions" : "cases";
    const response = await request(`/api/v1/reviewer/${prefix}/${encodeURIComponent(caseRef)}/reviews`);
    const body = await response.json();
    const history = byId("history");
    const supersedes = byId("supersedes");
    history.replaceChildren();
    supersedes.replaceChildren(new Option("No earlier review", ""));
    for (const review of body.reviews) {
      const card = document.createElement("article");
      const heading = document.createElement("strong");
      heading.textContent = `${review.decision} · ${review.label_type} · ${review.created_at}`;
      const findings = document.createElement("p");
      findings.textContent = `Visible findings: ${review.visible_findings}`;
      const uncertainty = document.createElement("p");
      uncertainty.textContent = `Uncertainty: ${review.uncertainty}`;
      card.append(heading, findings, uncertainty);
      history.append(card);
      supersedes.add(new Option(`${review.created_at} · ${review.review_id}`, review.review_id));
    }
    if (!body.reviews.length) history.textContent = "No review events have been recorded.";
  }

  function updateLabelOptions() {
    const decision = byId("decision").value;
    const values = decision === "veterinarian_confirmed"
      ? [["veterinarian_confirmed", "Veterinarian-confirmed condition"], ["healthy_animal", "Healthy animal"]]
      : decision === "corrected"
        ? [["corrected", "Corrected earlier review"]]
        : decision === "rejected"
          ? [["rejected", "Rejected contribution"]]
          : [["unknown_or_inconclusive", "Unknown or inconclusive"]];
    byId("label-type").replaceChildren(...values.map(([value, label]) => new Option(label, value)));
    byId("supersedes").disabled = decision !== "corrected";
  }

  byId("decision").addEventListener("change", updateLabelOptions);
  updateLabelOptions();

  byId("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    status("Signing in…");
    try {
      const response = await fetch("/api/v1/login", {
        method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store",
        body: JSON.stringify({ username: byId("username").value, password: byId("password").value }),
      });
      if (!response.ok) throw new Error("Sign-in failed. Check your account and password.");
      const body = await response.json();
      if (body.role !== "veterinarian") throw new Error("A veterinarian account is required for this page.");
      token = body.access_token;
      byId("password").value = "";
      byId("login-panel").hidden = true;
      byId("workspace").hidden = false;
      await loadCases();
      status("Signed in. Only assigned cases are available.");
    } catch (error) {
      token = null;
      status(error.message);
    }
  });

  byId("review-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!selectedCase) return;
    const decision = byId("decision").value;
    if (decision === "corrected" && !byId("supersedes").value) {
      status("Choose the earlier review this correction supersedes.");
      return;
    }
    status("Saving review…");
    try {
      const caseRef = selectedCase.case_ref || String(selectedCase.observation_id);
      const prefix = selectedCase.case_type === "contribution" ? "contributions" : "cases";
      const response = await request(`/api/v1/reviewer/${prefix}/${encodeURIComponent(caseRef)}/reviews`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision, label_type: byId("label-type").value, label_code: byId("label-code").value,
          visible_findings: byId("findings").value, uncertainty: byId("uncertainty").value,
          review_notes: byId("notes").value,
          supersedes_review_id: decision === "corrected" ? byId("supersedes").value : null,
        }),
      });
      const body = await response.json();
      status(`Review recorded: ${body.review_id}`);
      byId("review-form").reset();
      updateLabelOptions();
      await loadHistory();
    } catch (error) {
      status(error.message);
    }
  });

  byId("logout").addEventListener("click", () => {
    token = null;
    selectedCase = null;
    clearPhoto();
    byId("workspace").hidden = true;
    byId("login-panel").hidden = false;
    byId("case-list").replaceChildren();
    byId("history").replaceChildren();
    status("Signed out.");
  });
})();
