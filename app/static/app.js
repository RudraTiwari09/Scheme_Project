(() => {
  "use strict";

  // Transient in-memory session state only (never saved to localStorage/sessionStorage/cookies)
  let schema = null;
  let formState = {};
  let lastResults = null;
  let lastSubmittedSummary = [];
  let currentTabView = "actionable";
  const fieldLookup = {};

  const viewForm = document.getElementById("viewForm");
  const viewResults = document.getElementById("viewResults");
  const viewDocuments = document.getElementById("viewDocuments");
  const topBreadcrumb = document.getElementById("topBreadcrumb");

  const coreContainer = document.getElementById("coreFields");
  const condSection = document.getElementById("conditionalSection");
  const condContainer = document.getElementById("conditionalFields");
  const formEl = document.getElementById("eligibilityForm");
  const formError = document.getElementById("formError");
  const clearBtn = document.getElementById("clearBtn");

  const editDetailsBtn = document.getElementById("editDetailsBtn");
  const startOverBtn = document.getElementById("startOverBtn");
  const submittedCriteriaChips = document.getElementById("submittedCriteriaChips");
  const disclaimerBanner = document.getElementById("disclaimerBanner");
  const coverageBanner = document.getElementById("coverageBanner");
  const summaryStrip = document.getElementById("summaryStrip");

  const backToResultsBtn = document.getElementById("backToResultsBtn");
  const docsHomeBtn = document.getElementById("docsHomeBtn");
  const docLoading = document.getElementById("docLoading");
  const docError = document.getElementById("docError");
  const docContent = document.getElementById("docContent");

  function evaluateShowIf(showIf, state) {
    if (!showIf) return true;
    const actual = state[showIf.field];
    if (actual === undefined || actual === null || actual === "" || actual === "prefer_not_to_say") {
      return false;
    }
    const op = showIf.op;
    const expected = showIf.value;
    if (op === "==") return actual === expected;
    if (op === "!=") return actual !== expected;
    if (op === "in") return Array.isArray(expected) && expected.includes(actual);
    if (op === "not_in") return Array.isArray(expected) && !expected.includes(actual);
    if (op === "<") return Number(actual) < Number(expected);
    if (op === "<=") return Number(actual) <= Number(expected);
    if (op === ">") return Number(actual) > Number(expected);
    if (op === ">=") return Number(actual) >= Number(expected);
    return false;
  }

  function formatValueLabel(fieldName, val) {
    const f = fieldLookup[fieldName];
    if (!f) return String(val);
    if (val === "prefer_not_to_say") return "Prefer not to say";
    if (f.type === "boolean") return val ? "Yes" : "No";
    if (f.type === "enum" && f.allowed_values) {
      const found = f.allowed_values.find((a) => a.value === val);
      if (found) return found.label;
    }
    return f.unit ? `${val} ${f.unit}` : String(val);
  }

  function buildSubmittedSummary(state) {
    const summary = [];
    const ordered = [...(schema?.core || []), ...(schema?.conditional || [])];
    ordered.forEach((f) => {
      const val = state[f.name];
      if (val !== undefined && val !== null && val !== "" && val !== "prefer_not_to_say") {
        summary.push({ name: f.name, label: f.label, valueLabel: formatValueLabel(f.name, val) });
      }
    });
    return summary;
  }

  function createFieldElement(field) {
    const wrapper = document.createElement("div");
    wrapper.className = "field-item";
    wrapper.dataset.fieldName = field.name;

    const label = document.createElement("label");
    label.htmlFor = `input_${field.name}`;
    label.textContent = field.label;
    if (field.unit) {
      const unitSpan = document.createElement("span");
      unitSpan.className = "unit-tag";
      unitSpan.textContent = ` (${field.unit})`;
      label.appendChild(unitSpan);
    }
    wrapper.appendChild(label);

    if (field.type === "enum" || field.type === "boolean") {
      const select = document.createElement("select");
      select.id = `input_${field.name}`;
      select.name = field.name;

      const placeholderOpt = document.createElement("option");
      placeholderOpt.value = "";
      placeholderOpt.textContent = "-- Select --";
      select.appendChild(placeholderOpt);

      if (field.type === "boolean") {
        [
          { value: "true", label: "Yes" },
          { value: "false", label: "No" },
        ].forEach((opt) => {
          const o = document.createElement("option");
          o.value = opt.value;
          o.textContent = opt.label;
          select.appendChild(o);
        });
      } else {
        (field.allowed_values || []).forEach((opt) => {
          const o = document.createElement("option");
          o.value = opt.value;
          o.textContent = opt.label;
          select.appendChild(o);
        });
      }

      if (field.allow_prefer_not_to_say) {
        const skipOpt = document.createElement("option");
        skipOpt.value = "prefer_not_to_say";
        skipOpt.textContent = "Prefer not to say / Skip";
        select.appendChild(skipOpt);
      }

      const cur = formState[field.name];
      if (cur === true) select.value = "true";
      else if (cur === false) select.value = "false";
      else if (cur !== undefined && cur !== null) select.value = String(cur);

      select.addEventListener("change", () => {
        const v = select.value;
        if (v === "") delete formState[field.name];
        else if (v === "prefer_not_to_say") formState[field.name] = "prefer_not_to_say";
        else if (field.type === "boolean") formState[field.name] = v === "true";
        else formState[field.name] = v;
        syncConditionalFields();
      });

      wrapper.appendChild(select);
    } else {
      const row = document.createElement("div");
      row.className = "input-row";

      const input = document.createElement("input");
      input.id = `input_${field.name}`;
      input.name = field.name;
      input.type = field.type === "integer" || field.type === "number" ? "number" : "text";
      if (field.type === "integer") input.step = "1";
      if (field.type === "number") input.step = "any";
      input.min = "0";
      input.placeholder = field.unit ? `Enter ${field.unit}` : "Enter value";

      const isSkipped = formState[field.name] === "prefer_not_to_say";
      if (!isSkipped && formState[field.name] !== undefined && formState[field.name] !== null) {
        input.value = String(formState[field.name]);
      }
      input.disabled = isSkipped;

      input.addEventListener("input", () => {
        const raw = input.value.trim();
        if (raw === "") delete formState[field.name];
        else if (field.type === "integer") formState[field.name] = parseInt(raw, 10);
        else if (field.type === "number") formState[field.name] = parseFloat(raw);
        else formState[field.name] = raw;
        syncConditionalFields();
      });

      row.appendChild(input);

      if (field.allow_prefer_not_to_say) {
        const skipBtn = document.createElement("button");
        skipBtn.type = "button";
        skipBtn.className = `skip-toggle${isSkipped ? " active" : ""}`;
        skipBtn.textContent = "Prefer not to say";
        skipBtn.addEventListener("click", () => {
          if (formState[field.name] === "prefer_not_to_say") {
            delete formState[field.name];
            input.disabled = false;
            skipBtn.classList.remove("active");
          } else {
            formState[field.name] = "prefer_not_to_say";
            input.value = "";
            input.disabled = true;
            skipBtn.classList.add("active");
          }
          syncConditionalFields();
        });
        row.appendChild(skipBtn);
      }

      wrapper.appendChild(row);
    }

    const help = document.createElement("p");
    help.className = "help-text";
    help.textContent =
      field.name === "state"
        ? `Filters early to Central schemes plus your state's schemes. ${field.help_text}`
        : field.help_text;
    wrapper.appendChild(help);

    return wrapper;
  }

  function renderCoreFields() {
    coreContainer.innerHTML = "";
    const orderedCore = [...schema.core].sort((a, b) => (a.name === "state" ? -1 : b.name === "state" ? 1 : 0));
    orderedCore.forEach((f) => coreContainer.appendChild(createFieldElement(f)));
  }

  function syncConditionalFields() {
    if (!schema) return;
    let visible = new Set();
    let changed = true;
    while (changed) {
      changed = false;
      const nextVisible = new Set();
      schema.conditional.forEach((f) => {
        if (evaluateShowIf(f.show_if, formState)) nextVisible.add(f.name);
      });
      schema.conditional.forEach((f) => {
        if (!nextVisible.has(f.name) && f.name in formState) {
          delete formState[f.name];
          changed = true;
        }
      });
      if (nextVisible.size !== visible.size) changed = true;
      visible = nextVisible;
    }

    const rendered = new Set(
      Array.from(condContainer.querySelectorAll(".field-item")).map((el) => el.dataset.fieldName)
    );
    const sameSet = visible.size === rendered.size && Array.from(visible).every((n) => rendered.has(n));
    if (!sameSet) {
      condContainer.innerHTML = "";
      schema.conditional.forEach((f) => {
        if (visible.has(f.name)) condContainer.appendChild(createFieldElement(f));
      });
    }
    condSection.classList.toggle("hidden", visible.size === 0);
  }

  function isValidHttpUrl(url) {
    return Boolean(url && url !== "NEEDS_USER_INPUT" && (url.startsWith("https://") || url.startsWith("http://")));
  }

  function updateBreadcrumb(screen, extraLabel) {
    topBreadcrumb.innerHTML = "";
    const homeBtn = document.createElement("button");
    homeBtn.type = "button";
    homeBtn.textContent = "Profile Form";
    homeBtn.addEventListener("click", () => navigateTo("/"));
    topBreadcrumb.appendChild(homeBtn);

    if (screen === "results" || (screen === "documents" && lastResults)) {
      const sep = document.createElement("span");
      sep.textContent = "/";
      topBreadcrumb.appendChild(sep);

      const resBtn = document.createElement("button");
      resBtn.type = "button";
      resBtn.textContent = "Results";
      resBtn.addEventListener("click", () => navigateTo("/results"));
      topBreadcrumb.appendChild(resBtn);
    }

    if (screen === "documents") {
      const sep2 = document.createElement("span");
      sep2.textContent = "/";
      topBreadcrumb.appendChild(sep2);
      const lbl = document.createElement("span");
      lbl.textContent = extraLabel || "Documents";
      topBreadcrumb.appendChild(lbl);
    }
  }

  function showScreen(screen, schemeId = null) {
    viewForm.classList.toggle("hidden", screen !== "form");
    viewResults.classList.toggle("hidden", screen !== "results");
    viewDocuments.classList.toggle("hidden", screen !== "documents");
    updateBreadcrumb(screen, schemeId ? `Scheme #${schemeId} Docs` : "");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function navigateTo(path, push = true) {
    if (push && window.location.pathname !== path) {
      window.history.pushState({}, "", path);
    }
    const docMatch = path.match(/^\/schemes\/(\d+)\/documents\/?$/);
    if (docMatch) {
      const sid = parseInt(docMatch[1], 10);
      showScreen("documents", sid);
      loadDocumentsScreen(sid);
      return;
    }
    if (path === "/results" && lastResults) {
      renderResults(lastResults);
      showScreen("results");
      return;
    }
    if (path === "/results" && !lastResults) {
      if (push) window.history.replaceState({}, "", "/");
    }
    showScreen("form");
  }

  function focusFieldFromResults(fieldName) {
    navigateTo("/");
    syncConditionalFields();
    setTimeout(() => {
      const inputEl = document.getElementById(`input_${fieldName}`);
      if (inputEl) {
        inputEl.scrollIntoView({ behavior: "smooth", block: "center" });
        if (inputEl.disabled) {
          delete formState[fieldName];
          inputEl.disabled = false;
          const btn = inputEl.parentElement.querySelector(".skip-toggle");
          if (btn) btn.classList.remove("active");
        }
        inputEl.focus();
      }
    }, 60);
  }

  function docBadgeForCard(card) {
    const span = document.createElement("span");
    if (card.doc_data_status === "available") {
      span.className = "badge badge-state";
      span.textContent = `Docs: Listed (${card.document_count})`;
    } else if (card.doc_data_status === "partial_or_vague") {
      span.className = "badge badge-warn";
      span.textContent = "Docs: Partial note — check guideline";
    } else {
      span.className = "badge badge-muted";
      span.textContent = "Docs: Missing — check official guideline";
    }
    return span;
  }

  function renderResultCard(card) {
    const el = document.createElement("article");
    el.className = `scheme-card ${card.status}`;

    const head = document.createElement("div");
    head.className = "card-header";
    const title = document.createElement("h4");
    title.textContent = card.scheme_name;
    head.appendChild(title);

    const badges = document.createElement("div");
    badges.className = "badges";
    const lvlBadge = document.createElement("span");
    const isCentral = card.level === "central";
    lvlBadge.className = `badge ${isCentral ? "badge-central" : "badge-state"}`;
    lvlBadge.textContent = isCentral ? "Central" : (card.state || card.state_code || "State");
    badges.appendChild(lvlBadge);
    badges.appendChild(docBadgeForCard(card));

    if (card.status === "eligible" && (card.is_verified === 0 || card.unverified_warning)) {
      const warn = document.createElement("span");
      warn.className = "badge badge-warn";
      warn.textContent = "Rule pending verification";
      badges.appendChild(warn);
    }
    head.appendChild(badges);
    el.appendChild(head);

    if (card.benefits && card.benefits.trim()) {
      const ben = document.createElement("p");
      ben.className = "benefits-text";
      ben.textContent = card.benefits.trim();
      el.appendChild(ben);
    }

    const reasons =
      card.status === "eligible"
        ? card.passed_reasons
        : card.status === "possibly_eligible"
        ? card.unknown_reasons
        : card.failed_reasons;

    if (reasons && reasons.length) {
      const ul = document.createElement("ul");
      ul.className = "reasons-list";
      reasons.forEach((r) => {
        const li = document.createElement("li");
        li.textContent = r;
        ul.appendChild(li);
      });
      el.appendChild(ul);
    }

    if (card.status === "possibly_eligible" && card.unknown_fields && card.unknown_fields.length) {
      const actionWrap = document.createElement("div");
      actionWrap.className = "missing-actions";
      card.unknown_fields.forEach((fname) => {
        const fspec = fieldLookup[fname];
        if (!fspec) return;
        if (fspec.tier === "conditional" && !evaluateShowIf(fspec.show_if, formState)) return;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "fill-btn";
        btn.textContent = `Fill missing info: ${fspec.label}`;
        btn.addEventListener("click", () => focusFieldFromResults(fname));
        actionWrap.appendChild(btn);
      });
      if (actionWrap.childElementCount > 0) el.appendChild(actionWrap);
    }

    const ctaRow = document.createElement("div");
    ctaRow.className = "card-doc-cta";
    const docLink = document.createElement("a");
    docLink.className = "doc-link-btn";
    docLink.href = `/schemes/${card.scheme_id}/documents`;
    docLink.textContent = "View Required & Supporting Documents";
    docLink.addEventListener("click", (ev) => {
      ev.preventDefault();
      navigateTo(`/schemes/${card.scheme_id}/documents`);
    });
    ctaRow.appendChild(docLink);
    el.appendChild(ctaRow);

    const footer = document.createElement("div");
    footer.className = "card-footer";
    if (isValidHttpUrl(card.official_apply_url)) {
      const a = document.createElement("a");
      a.className = "apply-link";
      a.href = card.official_apply_url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = "Official Apply Link";
      footer.appendChild(a);
    } else {
      const pending = document.createElement("span");
      pending.className = "badge badge-muted";
      pending.textContent = "Apply link pending verification";
      footer.appendChild(pending);
    }

    const metaRight = document.createElement("span");
    metaRight.textContent = `Last verified: ${card.last_verified_at || "N/A"}`;
    if (isValidHttpUrl(card.source_url)) {
      metaRight.appendChild(document.createTextNode(" · "));
      const srcLink = document.createElement("a");
      srcLink.href = card.source_url;
      srcLink.target = "_blank";
      srcLink.rel = "noopener noreferrer";
      srcLink.textContent = "Official source";
      metaRight.appendChild(srcLink);
    }
    footer.appendChild(metaRight);

    el.appendChild(footer);
    return el;
  }

  function applyTabFilter() {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === currentTabView);
    });
    document.getElementById("groupEligible").classList.toggle(
      "hidden",
      currentTabView !== "actionable" && currentTabView !== "eligible"
    );
    document.getElementById("groupPossibly").classList.toggle(
      "hidden",
      currentTabView !== "actionable" && currentTabView !== "possibly_eligible"
    );
    document.getElementById("groupNot").classList.toggle("hidden", currentTabView !== "not_eligible");
  }

  function renderResults(data) {
    submittedCriteriaChips.innerHTML = "";
    if (!lastSubmittedSummary.length) {
      const chip = document.createElement("span");
      chip.className = "criteria-chip";
      chip.textContent = "No specific profile answers provided (all questions skipped)";
      submittedCriteriaChips.appendChild(chip);
    } else {
      lastSubmittedSummary.forEach((item) => {
        const chip = document.createElement("span");
        chip.className = "criteria-chip";
        chip.innerHTML = `<strong></strong> ${item.valueLabel}`;
        chip.querySelector("strong").textContent = `${item.label}:`;
        submittedCriteriaChips.appendChild(chip);
      });
    }

    disclaimerBanner.textContent = data.preliminary_disclaimer;

    const counts = data.meta.counts;
    const stateCode = data.meta.state_filter;
    const stateLabel = stateCode
      ? ((fieldLookup.state?.allowed_values || []).find((a) => a.value === stateCode)?.label || stateCode)
      : "All States";

    summaryStrip.innerHTML = "";
    const left = document.createElement("span");
    left.textContent = `${counts.eligible} Eligible | ${counts.possibly_eligible} Possibly Eligible | ${counts.not_eligible} Not Eligible`;
    const right = document.createElement("span");
    right.textContent = `Filtered for: Central + ${stateLabel} (${data.meta.excluded_by_state} out-of-state skipped)`;
    summaryStrip.appendChild(left);
    summaryStrip.appendChild(right);

    const pilotCodes = schema.pilot_state_codes_with_state_schemes || [];
    const pilotNames = schema.pilot_states_with_state_schemes || [];
    if (stateCode && !pilotCodes.includes(stateCode)) {
      coverageBanner.textContent = `Pilot coverage note: State-level rules are currently loaded for ${pilotNames.join(", ")}; showing Central schemes for ${stateLabel}.`;
      coverageBanner.classList.remove("hidden");
    } else {
      coverageBanner.classList.add("hidden");
    }

    document.getElementById("cntEligible").textContent = String(counts.eligible);
    document.getElementById("cntPossibly").textContent = String(counts.possibly_eligible);
    document.getElementById("cntNot").textContent = String(counts.not_eligible);

    const fillGroup = (id, items, emptyMsg) => {
      const box = document.getElementById(id);
      box.innerHTML = "";
      if (!items.length) {
        const p = document.createElement("p");
        p.className = "help-text";
        p.textContent = emptyMsg;
        box.appendChild(p);
      } else {
        items.forEach((c) => box.appendChild(renderResultCard(c)));
      }
    };

    fillGroup("listEligible", data.eligible, "No schemes matched all criteria yet.");
    fillGroup("listPossibly", data.possibly_eligible, "No schemes in Possibly Eligible.");
    fillGroup("listNot", data.not_eligible, "No schemes disqualified.");
    applyTabFilter();
  }

  function findSessionStatus(schemeId) {
    if (!lastResults) return null;
    for (const bucket of ["eligible", "possibly_eligible", "not_eligible"]) {
      const hit = (lastResults[bucket] || []).find((c) => c.scheme_id === schemeId);
      if (hit) return hit.status;
    }
    return null;
  }

  async function loadDocumentsScreen(schemeId) {
    docError.classList.add("hidden");
    docContent.classList.add("hidden");
    docLoading.classList.remove("hidden");
    backToResultsBtn.classList.toggle("hidden", !lastResults);

    try {
      const resp = await fetch(`/api/schemes/${schemeId}/documents`);
      const data = await resp.json();
      docLoading.classList.add("hidden");
      if (!resp.ok) {
        docError.textContent = data.detail || "Unable to load document information.";
        docError.classList.remove("hidden");
        return;
      }

      const sch = data.scheme;
      document.getElementById("docSchemeName").textContent = sch.name;

      const badgesEl = document.getElementById("docHeaderBadges");
      badgesEl.innerHTML = "";

      const sessionStatus = findSessionStatus(sch.id);
      if (sessionStatus) {
        const stBadge = document.createElement("span");
        stBadge.className = `badge ${
          sessionStatus === "eligible"
            ? "badge-eligible"
            : sessionStatus === "possibly_eligible"
            ? "badge-possibly"
            : "badge-not"
        }`;
        stBadge.textContent = `Session Status: ${sessionStatus.replace("_", " ")}`;
        badgesEl.appendChild(stBadge);
      }

      const lvlBadge = document.createElement("span");
      lvlBadge.className = `badge ${sch.level === "central" ? "badge-central" : "badge-state"}`;
      lvlBadge.textContent = sch.level === "central" ? "Central" : (sch.state || sch.state_code || "State");
      badgesEl.appendChild(lvlBadge);

      const verBadge = document.createElement("span");
      verBadge.className = `badge ${sch.verified ? "badge-state" : "badge-warn"}`;
      verBadge.textContent = sch.verified ? "Verified Record" : "Unverified / Draft";
      badgesEl.appendChild(verBadge);

      const docStatusBadge = document.createElement("span");
      docStatusBadge.className = `badge ${
        data.doc_data_status === "available"
          ? "badge-state"
          : data.doc_data_status === "partial_or_vague"
          ? "badge-warn"
          : "badge-muted"
      }`;
      docStatusBadge.textContent =
        data.doc_data_status === "available"
          ? `Documents Listed (${data.document_count})`
          : data.doc_data_status === "partial_or_vague"
          ? "Partial / Vague Doc Info"
          : "Missing Doc Data";
      badgesEl.appendChild(docStatusBadge);

      const metaGrid = document.getElementById("docMetaGrid");
      metaGrid.innerHTML = "";
      [
        ["Ministry / Department", sch.ministry_department || "Not specified"],
        ["Category", sch.category || "Not specified"],
        ["Last Checked / Updated", sch.last_verified_at || sch.source_last_updated || sch.fetched_at || "N/A"],
        ["Rule Verification", sch.is_rule_verified ? "Verified" : "Unverified / Draft"],
      ].forEach(([k, v]) => {
        const div = document.createElement("div");
        div.innerHTML = `<strong></strong><div></div>`;
        div.querySelector("strong").textContent = k;
        div.querySelector("div").textContent = v;
        metaGrid.appendChild(div);
      });

      const linksRow = document.getElementById("docLinksRow");
      linksRow.innerHTML = "";
      if (isValidHttpUrl(sch.official_apply_url)) {
        const a = document.createElement("a");
        a.className = "btn-primary";
        a.href = sch.official_apply_url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = "Open Official Apply Portal";
        linksRow.appendChild(a);
      } else {
        const badge = document.createElement("span");
        badge.className = "badge badge-muted";
        badge.textContent = "Official Apply Link: Pending Verification (NEEDS_USER_INPUT)";
        linksRow.appendChild(badge);
      }
      if (isValidHttpUrl(sch.source_url)) {
        const srcA = document.createElement("a");
        srcA.className = "apply-link";
        srcA.href = sch.source_url;
        srcA.target = "_blank";
        srcA.rel = "noopener noreferrer";
        srcA.textContent = "View Official Data Source";
        linksRow.appendChild(srcA);
      }

      const gapBanner = document.getElementById("docGapBanner");
      gapBanner.textContent = data.guideline_notice;
      gapBanner.classList.toggle("verified-ok", data.doc_data_status === "available" && Boolean(sch.verified));

      const itemsBox = document.getElementById("docItemsContainer");
      itemsBox.innerHTML = "";
      const renderDocGroup = (heading, list) => {
        if (!list || !list.length) return;
        const h = document.createElement("h4");
        h.style.margin = "12px 0 8px";
        h.textContent = heading;
        itemsBox.appendChild(h);
        list.forEach((doc) => {
          const item = document.createElement("div");
          item.className = "doc-item";
          const head = document.createElement("div");
          head.className = "doc-item-head";
          const nameSpan = document.createElement("span");
          nameSpan.textContent = doc.document_name;
          const b = document.createElement("span");
          b.className = `badge ${doc.verified ? "badge-state" : "badge-warn"}`;
          const dateSuffix = doc.fetched_at ? ` · ${doc.fetched_at.slice(0, 10)}` : "";
          b.textContent = `${doc.verified ? "Verified" : "Unverified / needs official guideline check"}${dateSuffix}`;
          head.appendChild(nameSpan);
          head.appendChild(b);
          item.appendChild(head);
          if (doc.notes) {
            const p = document.createElement("p");
            p.className = "doc-item-notes";
            p.textContent = doc.notes;
            item.appendChild(p);
          }
          itemsBox.appendChild(item);
        });
      };

      if (data.documents && data.documents.length) {
        renderDocGroup("Required Documents", data.required_documents);
        renderDocGroup("Supporting / Conditional Documents", data.supporting_documents);
        renderDocGroup("Other Listed Documents", data.unspecified_documents);
      } else {
        const emptyBox = document.createElement("div");
        emptyBox.className = "doc-item";
        const emptyTitle = document.createElement("strong");
        emptyTitle.textContent = "The department hasn't published a document list for this scheme.";
        emptyBox.appendChild(emptyTitle);

        if (sch.department_contact) {
          const contactP = document.createElement("p");
          contactP.className = "doc-item-notes";
          contactP.textContent = `Department contact: ${sch.department_contact}`;
          emptyBox.appendChild(contactP);
        }
        if (isValidHttpUrl(sch.official_url || sch.source_url)) {
          const linkP = document.createElement("p");
          linkP.className = "doc-item-notes";
          const a = document.createElement("a");
          a.href = sch.official_url || sch.source_url;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.textContent = "Visit official scheme page";
          linkP.appendChild(a);
          emptyBox.appendChild(linkP);
        }
        const guidance = document.createElement("p");
        guidance.className = "doc-item-notes";
        guidance.textContent =
          "General guidance (not an official scheme-specific list): Commonly needed for schemes like this: Aadhaar, bank passbook, income certificate.";
        emptyBox.appendChild(guidance);
        itemsBox.appendChild(emptyBox);

        if (data.partial_hints && data.partial_hints.length) {
          data.partial_hints.forEach((hint) => {
            const item = document.createElement("div");
            item.className = "doc-item";
            const head = document.createElement("div");
            head.className = "doc-item-head";
            const nameSpan = document.createElement("span");
            nameSpan.textContent = hint.document_name;
            const b = document.createElement("span");
            b.className = "badge badge-warn";
            b.textContent = `Partial / Vague (${hint.source_ref})`;
            head.appendChild(nameSpan);
            head.appendChild(b);
            item.appendChild(head);
            itemsBox.appendChild(item);
          });
        }
      }

      const srcCard = document.getElementById("sourceDocsCard");
      const srcBox = document.getElementById("sourceDocsContainer");
      srcBox.innerHTML = "";
      if (data.source_documents && data.source_documents.length) {
        srcCard.classList.remove("hidden");
        data.source_documents.forEach((sd) => {
          const div = document.createElement("div");
          div.className = "doc-item";
          div.innerHTML = `<strong></strong><p class="doc-item-notes"></p>`;
          div.querySelector("strong").textContent = sd.url || sd.local_path;
          div.querySelector("p").textContent = sd.needs_ocr
            ? "PDF attached (needs OCR)."
            : (sd.text_preview || "No text extracted.");
          srcBox.appendChild(div);
        });
      } else {
        srcCard.classList.add("hidden");
      }

      docContent.classList.remove("hidden");
    } catch (err) {
      docLoading.classList.add("hidden");
      docError.textContent = "Network error loading scheme documents.";
      docError.classList.remove("hidden");
    }
  }

  function resetAllAnswers() {
    formState = {};
    lastResults = null;
    lastSubmittedSummary = [];
    formError.classList.add("hidden");
    renderCoreFields();
    syncConditionalFields();
  }

  formEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    formError.classList.add("hidden");
    syncConditionalFields();

    try {
      const resp = await fetch("/api/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile: formState }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        formError.textContent = data.detail || "Unable to evaluate profile.";
        formError.classList.remove("hidden");
        return;
      }
      lastResults = data;
      lastSubmittedSummary = buildSubmittedSummary(formState);
      renderResults(data);
      navigateTo("/results");
    } catch (err) {
      formError.textContent = "Network error while checking eligibility.";
      formError.classList.remove("hidden");
    }
  });

  clearBtn.addEventListener("click", resetAllAnswers);
  editDetailsBtn.addEventListener("click", () => navigateTo("/"));
  startOverBtn.addEventListener("click", () => {
    resetAllAnswers();
    navigateTo("/");
  });
  backToResultsBtn.addEventListener("click", () => navigateTo("/results"));
  docsHomeBtn.addEventListener("click", () => navigateTo("/"));

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentTabView = btn.dataset.view;
      applyTabFilter();
    });
  });

  window.addEventListener("popstate", () => {
    navigateTo(window.location.pathname, false);
  });

  async function init() {
    const resp = await fetch("/api/schema");
    schema = await resp.json();
    [...schema.core, ...schema.conditional].forEach((f) => {
      fieldLookup[f.name] = f;
    });
    renderCoreFields();
    syncConditionalFields();
    navigateTo(window.location.pathname, false);
  }

  init();
})();
