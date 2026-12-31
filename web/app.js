"use strict";

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/service-worker.js").catch((error) => {
      console.warn("VetSense offline shell could not be registered.", error);
    });
  });
}

const form = document.querySelector("form[action='/api/sync']");
const statusNode = document.getElementById("local-case-status");
const resultNode = document.getElementById("server-result");

if (form && window.VetSenseLocalCases) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;

    const button = document.getElementById("submit-case");
    const file = form.elements.image.files[0];
    if (!file) {
      if (statusNode) statusNode.textContent = "Choose a photo before saving the case.";
      return;
    }

    button.disabled = true;
    if (statusNode) statusNode.textContent = "Saving case and photo on this device…";
    const localCase = {
      id: window.VetSenseLocalCases.createId(),
      createdAt: Date.now(),
      animalType: form.elements.animal_type.value,
      visibleSymptoms: form.elements.visible_symptoms.value.trim(),
      affectedDuration: form.elements.affected_duration.value.trim(),
      image: new Blob([file], { type: file.type }),
      imageType: file.type,
      status: "saved_locally",
    };

    try {
      await window.VetSenseLocalCases.save(localCase);
      await window.VetSenseLocalCases.render();
      if (statusNode) statusNode.textContent = "Saved on this device. Sending the saved case to the VetSense server…";
    } catch (error) {
      if (statusNode) statusNode.textContent = `The case was not sent because local saving failed: ${error.message}`;
      button.disabled = false;
      return;
    }

    let syncResult;
    try {
      syncResult = await window.VetSenseLocalCases.syncCase(localCase);
    } catch (error) {
      if (statusNode) statusNode.textContent = `The case remains saved on this device, but its sync state could not be updated: ${error.message}`;
      button.disabled = false;
      return;
    }
    const acknowledgement = syncResult.acknowledgement;
    if (syncResult.status === "submitted_to_server" && acknowledgement) {
      const responseDocument = new DOMParser().parseFromString(acknowledgement.result_html || "", "text/html");
      const serverResult = responseDocument.querySelector(".result");
      if (serverResult && resultNode) {
        resultNode.replaceChildren(document.importNode(serverResult, true));
      }
      await window.VetSenseLocalCases.render();
      if (statusNode) statusNode.textContent = acknowledgement.analysis
        ? "The server received the case. Its local copy remains saved in this browser."
        : "The server acknowledged the case. Analysis is still pending; its local copy remains saved in this browser.";
      form.reset();
    } else if (syncResult.status === "waiting") {
      if (statusNode) {
        statusNode.textContent = "The case and photo remain saved on this device. The server did not confirm receipt; an automatic retry is scheduled.";
      }
    } else if (statusNode) {
      statusNode.textContent = syncResult.acknowledgement?.error || "The case remains saved on this device and needs attention before it can be sent.";
    }
    button.disabled = false;
  });
}
