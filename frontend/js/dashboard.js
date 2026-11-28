/* VIZU single-page creation + project rail logic */
// Port 3005 serves both the UI and the API from one FastAPI process. Static
// servers on other ports still use the legacy split backend on 8001.
const API = window.VIZU_API_BASE || (location.port === "3005" ? "" : "http://127.0.0.1:8001");

class VizuApp {
  constructor() {
    this.bindNav();
    this.bindTabs();
    this.bindDropzone();
    this.bindDialog();
    this.bindReviewDialog();
    this.bindActions();
    this.bindPlotDiagram();
    this.updatePlotDiagram();
    this.refreshProjects();
    this.pollApiStatus();
    setInterval(() => this.refreshProjects(), 8000);
  }

  bindNav() {
    document.querySelectorAll(".nav-link").forEach((a) => {
      a.addEventListener("click", () => {
        document.querySelectorAll(".nav-link").forEach((x) => x.classList.remove("active"));
        a.classList.add("active");
      });
    });
  }

  bindTabs() {
    document.querySelectorAll(".tab").forEach((tab) => {
      tab.addEventListener("click", () => this.selectTab(tab.dataset.tab));
    });
  }

  selectTab(name) {
    const tab = name === "plan" ? "plan" : "text";
    document.querySelectorAll(".tab").forEach((t) => {
      const active = t.dataset.tab === tab;
      t.classList.toggle("active", active);
      t.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll(".tabpanel").forEach((p) => p.classList.add("hidden"));
    document.getElementById("tab-" + tab).classList.remove("hidden");
  }

  openCreate(mode = "text") {
    this.selectTab(mode);
    document.getElementById("create").scrollIntoView({ behavior: "smooth", block: "start" });
    const target = mode === "plan" ? document.getElementById("filePlan") : document.getElementById("txtDescription");
    if (target) target.focus({ preventScroll: true });
  }

  bindActions() {
    document.getElementById("btnGenerate").addEventListener("click", () => this.generate());
    document.getElementById("btnCancel").addEventListener("click", () => this.cancelGeneration());
    document.getElementById("btnRefresh").addEventListener("click", () => this.refreshProjects());
  }

  bindPlotDiagram() {
    ["plotWidth", "plotDepth", "plotUnits"].forEach((id) => {
      document.getElementById(id).addEventListener("input", () => this.updatePlotDiagram());
      document.getElementById(id).addEventListener("change", () => this.updatePlotDiagram());
    });
  }

  updatePlotDiagram() {
    const width = parseFloat(document.getElementById("plotWidth").value);
    const depth = parseFloat(document.getElementById("plotDepth").value);
    const units = document.getElementById("plotUnits").value === "ft" ? "ft" : "m";
    const valid = Number.isFinite(width) && width > 0 && Number.isFinite(depth) && depth > 0;
    const attrs = (id, values) => {
      const el = document.getElementById(id);
      Object.entries(values).forEach(([key, value]) => el.setAttribute(key, String(value)));
    };
    const fmt = (n) => Number.isInteger(n) ? String(n) : n.toFixed(1).replace(/\.0$/, "");

    const box = { x: 44, y: 30, w: 150, h: 112 };
    let x = box.x, y = box.y, w = box.w, h = box.h;
    if (valid) {
      const aspect = width / depth;
      if (aspect >= box.w / box.h) {
        w = box.w;
        h = box.w / aspect;
      } else {
        h = box.h;
        w = box.h * aspect;
      }
      x = box.x + (box.w - w) / 2;
      y = box.y + (box.h - h) / 2;
    }

    attrs("plotRect", {
      x: x.toFixed(2), y: y.toFixed(2), width: w.toFixed(2), height: h.toFixed(2),
      "stroke-dasharray": valid ? "none" : "5 4",
    });
    attrs("wLine", { x1: x.toFixed(2), y1: 16, x2: (x + w).toFixed(2), y2: 16 });
    attrs("wTickA", { x1: x.toFixed(2), y1: 10, x2: x.toFixed(2), y2: 22 });
    attrs("wTickB", { x1: (x + w).toFixed(2), y1: 10, x2: (x + w).toFixed(2), y2: 22 });
    attrs("dLine", { x1: 210, y1: y.toFixed(2), x2: 210, y2: (y + h).toFixed(2) });
    attrs("dTickA", { x1: 204, y1: y.toFixed(2), x2: 216, y2: y.toFixed(2) });
    attrs("dTickB", { x1: 204, y1: (y + h).toFixed(2), x2: 216, y2: (y + h).toFixed(2) });

    const wLabel = document.getElementById("wLabel");
    const dLabel = document.getElementById("dLabel");
    wLabel.textContent = valid ? `${fmt(width)} ${units}` : "—";
    wLabel.setAttribute("x", (x + w / 2).toFixed(2));
    dLabel.textContent = valid ? `${fmt(depth)} ${units}` : "—";
    dLabel.setAttribute("y", (y + h / 2).toFixed(2));
    dLabel.setAttribute("transform", `rotate(90 226 ${(y + h / 2).toFixed(2)})`);
    document.getElementById("plotCaption").textContent = valid
      ? `Plot ${fmt(width)} × ${fmt(depth)} ${units} · drawn to scale`
      : "Enter plot dimensions to scale the drawing.";
  }

  bindDropzone() {
    const dz = document.getElementById("dropzone");
    const input = document.getElementById("filePlan");
    const defaultText = dz.querySelector(".dz-text").textContent;
    this._dropDefault = defaultText;

    dz.addEventListener("click", () => input.click());
    input.addEventListener("change", (e) => {
      this.selectedFile = e.target.files[0] || null;
      dz.querySelector(".dz-text").textContent = this.selectedFile ? this.selectedFile.name : defaultText;
    });
    dz.addEventListener("dragover", (e) => {
      e.preventDefault();
      dz.classList.add("dragover");
    });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      if (e.dataTransfer.files.length) {
        this.selectedFile = e.dataTransfer.files[0];
        dz.querySelector(".dz-text").textContent = this.selectedFile.name;
      }
    });
  }

  bindDialog() {
    const dlg = document.getElementById("confirmDialog");
    document.getElementById("confirmCancel").addEventListener("click", () => dlg.close());
    document.getElementById("confirmOk").addEventListener("click", () => {
      dlg.close();
      this.confirmDimension(this._pendingDim);
    });
    const md = document.getElementById("modifyDialog");
    document.getElementById("modifyCancel").addEventListener("click", () => md.close());
    document.getElementById("modifyOk").addEventListener("click", () => this.applyModify());
  }

  bindReviewDialog() {
    const dlg = document.getElementById("reviewDialog");
    document.getElementById("reviewSkip").addEventListener("click", () => dlg.close());
    document.getElementById("reviewSave").addEventListener("click", () => this.applyReview());
  }

  openReview(project) {
    if (!project?.spec) return;
    this._reviewId = project.id;
    const meta = project.spec.metadata || {};
    const evidence = meta.vision_evidence || {};
    const reasons = evidence.review_reasons || meta.unresolved_dimensions || [];
    document.getElementById("reviewMsg").textContent =
      "This drawing was marked uncertain. Confirm the room labels and plot scale, or keep the generated version.";
    document.getElementById("reviewReasons").innerHTML =
      (reasons || []).map(r => `<li>${escapeHtml(r)}</li>`).join("");

    const rooms = project.spec.rooms || [];
    document.getElementById("reviewRooms").innerHTML = rooms.map(room => `
      <label class="review-room" for="reviewRoom-${escapeHtml(room.id)}">
        <span>${escapeHtml(room.id)}</span>
        <input id="reviewRoom-${escapeHtml(room.id)}" data-room-id="${escapeHtml(room.id)}"
               value="${escapeHtml(room.name || "")}" maxlength="80">
      </label>`).join("") || '<p class="hint">No room labels were detected.</p>';

    document.getElementById("reviewWidth").value = project.spec.plot?.width ?? "";
    document.getElementById("reviewDepth").value = project.spec.plot?.depth ?? "";
    document.getElementById("reviewDialog").showModal();
  }

  async applyReview() {
    if (!this._reviewId) return;
    const body = { room_names: {} };
    document.querySelectorAll("#reviewRooms input[data-room-id]").forEach(input => {
      const name = input.value.trim();
      if (name) body.room_names[input.dataset.roomId] = name;
    });
    const width = parseFloat(document.getElementById("reviewWidth").value);
    const depth = parseFloat(document.getElementById("reviewDepth").value);
    if (Number.isFinite(width) && width > 0) body.plot_width = width;
    if (Number.isFinite(depth) && depth > 0) body.plot_depth = depth;

    const dlg = document.getElementById("reviewDialog");
    dlg.close();
    this.setGenerating(true);
    try {
      const res = await fetch(API + "/api/projects/" + this._reviewId + "/review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        mode: "cors",
      });
      if (!res.ok) throw new Error((await res.text()) || "Review save failed");
      const project = await res.json();
      this.setGenerating(false);
      this.showResult(project);
      this.refreshProjects();
    } catch (e) {
      this.setGenerating(false);
      alert("Could not save the review: " + e.message);
    }
  }

  openModify(projectId) {
    this._modifyId = projectId;
    document.getElementById("modifyInstruction").value = "";
    document.getElementById("modifyDialog").showModal();
  }

  async applyModify() {
    const instruction = document.getElementById("modifyInstruction").value.trim();
    if (!instruction) return;
    document.getElementById("modifyDialog").close();
    this.setGenerating(true);
    try {
      const res = await fetch(API + "/api/projects/" + this._modifyId + "/modify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ instruction }),
        mode: "cors",
      });
      if (!res.ok) throw new Error((await res.text()) || "Modification failed");
      await res.json();
      const regen = await fetch(API + "/api/projects/" + this._modifyId + "/generate-model", { method: "POST", mode: "cors" });
      if (!regen.ok) throw new Error("Model regeneration failed");
      this.setGenerating(false);
      this.refreshProjects();
      alert("House modified. Open it in the 3D viewer to see changes.");
    } catch (e) {
      this.setGenerating(false);
      alert("Modification failed: " + e.message);
    }
  }

  async pollApiStatus() {
    const dot = document.querySelector("#apiStatus .dot");
    try {
      await fetch(API + "/health", { mode: "cors" });
      dot.className = "dot online";
      document.getElementById("apiStatus").textContent = "Backend: online";
      document.getElementById("apiStatus").appendChild(dot);
    } catch (e) {
      dot.className = "dot";
      document.getElementById("apiStatus").textContent = "Backend: offline";
      document.getElementById("apiStatus").appendChild(dot);
    }
    setTimeout(() => this.pollApiStatus(), 5000);
  }

  async refreshProjects() {
    const list = document.getElementById("projectList");
    try {
      const res = await fetch(API + "/api/projects", { mode: "cors" });
      const projects = await res.json();
      const ready = projects.filter((p) => p.has_model).length;
      document.getElementById("projectCount").textContent = projects.length
        ? `${projects.length} · ${ready} ready`
        : "";
      list.innerHTML = "";
      if (!projects.length) {
        list.innerHTML = '<div class="empty">No projects yet. Create your first house.</div>';
        return;
      }
      for (const p of projects) {
        const el = document.createElement("div");
        el.className = "project";
        const title = (p.spec?.architectural_style || "House").replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
        const rooms = (p.spec?.rooms || []).length;
        const showcase = p.spec?.metadata?.showcase === true;
        el.innerHTML = `
          <div class="proj-name">${escapeHtml(title)} ${showcase ? '<span class="pill example">Example</span>' : ""} <span class="pill${p.has_model ? "" : " pending"}">${p.has_model ? "3D ready" : "pending"}</span></div>
          <div class="proj-meta">${escapeHtml(p.id)} &bull; ${rooms} room${rooms === 1 ? "" : "s"}</div>
          <div class="row-actions">
            ${p.has_model ? `<a href="/frontend/vizu-viewer.html?house=${p.id}" target="_blank" class="btn btn-primary btn-small">Open in 3D</a>` : `<button class="btn btn-small" onclick="app.generateModel('${p.id}')">Generate 3D</button>`}
            <button class="btn btn-small" onclick="app.openModify('${p.id}')">Modify</button>
            <button class="btn btn-small" style="color:var(--danger)" onclick="app.delProject('${p.id}')">Delete</button>
          </div>`;
        list.appendChild(el);
      }
    } catch (e) {
      list.innerHTML = '<div class="empty">Cannot load projects (backend offline).</div>';
    }
  }

  async delProject(id) {
    if (!confirm("Delete this project?")) return;
    try {
      await fetch(API + "/api/projects/" + id, { method: "DELETE", mode: "cors" });
      this.refreshProjects();
    } catch (e) { alert("Delete failed"); }
  }

  async generate() {
    const tab = document.querySelector(".tab.active")?.dataset.tab || "text";
    const style = document.getElementById("archStyle").value;
    const width = document.getElementById("plotWidth").value;
    const depth = document.getElementById("plotDepth").value;
    const units = document.getElementById("plotUnits").value;

    const form = new FormData();
    form.append("architectural_style", style);
    if (width) form.append("plot_width", width);
    if (depth) form.append("plot_depth", depth);
    if (units) form.append("plot_units", units);

    let description = "";
    if (tab === "text") {
      description = document.getElementById("txtDescription").value.trim();
      if (!description) { alert("Please describe your house."); return; }
      form.append("description", description);
    } else {
      if (!this.selectedFile) { alert("Please upload a floor plan."); return; }
      form.append("file", this.selectedFile);
    }

    this.setGenerating(true);
    try {
      const res = await fetch(API + "/api/projects", { method: "POST", body: form, mode: "cors" });
      if (!res.ok) throw new Error((await res.text()) || "Creation failed");
      const project = await res.json();
      this.setGenerating(false);
      this.showResult(project);
      this.refreshProjects();
    } catch (e) {
      this.setGenerating(false);
      alert("Generation failed: " + e.message);
    }
  }

  setGenerating(on) {
    document.getElementById("btnGenerate").hidden = on;
    document.getElementById("btnCancel").hidden = !on;
    document.getElementById("progress").classList.toggle("hidden", !on);
    document.getElementById("result").classList.add("hidden");
    if (on) {
      let w = 0;
      const iv = setInterval(() => {
        w += 5;
        document.getElementById("progress").querySelector(".bar").style.width = Math.min(w, 70) + "%";
        if (w >= 70) clearInterval(iv);
      }, 120);
      this._genIv = iv;
    } else {
      clearInterval(this._genIv);
      document.getElementById("progress").querySelector(".bar").style.width = "100%";
    }
  }

  cancelGeneration() {
    clearInterval(this._genIv);
    document.getElementById("btnCancel").hidden = true;
    document.getElementById("btnGenerate").hidden = false;
    document.getElementById("progress").classList.add("hidden");
    document.getElementById("progress").querySelector(".bar").style.width = "0%";
    document.getElementById("result").classList.add("hidden");
  }

  resetForm() {
    this.cancelGeneration();
    document.getElementById("txtDescription").value = "";
    document.getElementById("filePlan").value = "";
    document.getElementById("dropzone").querySelector(".dz-text").textContent = this._dropDefault;
    this.selectedFile = null;
    this.openCreate("text");
  }

  showResult(project) {
    const result = document.getElementById("result");
    result.classList.remove("hidden");
    this._lastProject = project;
    const needsReview = Boolean(project.spec?.metadata?.needs_review);
    if (needsReview) this._reviewProject = project;
    const warnings = (project.warnings || []).map(w => `<p class="hint">${escapeHtml(w)}</p>`).join("");
    result.innerHTML = `
      <div class="proj-name">Project ${escapeHtml(project.id)} created</div>
      <div class="proj-meta">${escapeHtml(project.spec?.architectural_style || "")} &bull; ${project.spec?.rooms?.length || 0} rooms &bull; ${project.has_model ? "3D ready" : "model pending"}</div>
      ${warnings}
      <div class="actions">
        ${project.has_model ? `<button class="btn btn-primary" onclick="app.openViewer('${project.id}')">Open in 3D viewer</button>` : `<button class="btn btn-primary" onclick="app.generateModel('${project.id}').then(() => app.openViewer('${project.id}'))">Generate &amp; open 3D</button>`}
        ${needsReview ? '<button class="btn" onclick="app.openReview(app._reviewProject)">Review extracted plan</button>' : ""}
        <button class="btn" onclick="app.resetForm()">Create another</button>
      </div>`;
    if (needsReview) this.openReview(project);
  }

  async generateModel(id) {
    try {
      const res = await fetch(API + "/api/projects/" + id + "/generate-model", { method: "POST", mode: "cors" });
      if (!res.ok) throw new Error((await res.text()) || "Model generation failed");
      this.refreshProjects();
      return true;
    } catch (e) {
      alert("Could not generate the 3D model: " + e.message);
      return false;
    }
  }

  openViewer(id) {
    window.open("/frontend/vizu-viewer.html?house=" + id, "_blank");
  }

  confirmDimension(dim) {
    // Placeholder for a future dimension-confirmation step; generation continues.
    this.generate();
  }
}

function escapeHtml(s) {
  if (!s) return "";
  return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
