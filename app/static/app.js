(() => {
  "use strict";

  // Transient in-memory session state only (never saved to localStorage/sessionStorage/cookies)
  let schema = null;
  let formState = {};
  let lastResults = null;
  let lastSubmittedSummary = [];
  let currentTabView = "actionable";
  const fieldLookup = {};

  // i18n state (language only stored in URL + sessionStorage)
  function detectInitialLang() {
    const p = window.location.pathname;
    if (p === "/hi" || p.startsWith("/hi/")) return "hi";
    if (p === "/en" || p.startsWith("/en/")) return "en";
    const qs = new URLSearchParams(window.location.search).get("lang");
    if (qs === "hi" || qs === "en") return qs;
    try {
      const saved = sessionStorage.getItem("app_lang");
      if (saved === "hi" || saved === "en") return saved;
    } catch (_) {}
    return "en";
  }

  let currentLang = detectInitialLang();
  let i18nDict = {};
  let glossaryHi = {};

  function applyGlossaryHi(text) {
    if (currentLang !== "hi" || !text) return text;
    let out = String(text);
    const terms = Object.keys(glossaryHi).sort((a, b) => b.length - a.length);
    terms.forEach((enTerm) => {
      const esc = enTerm.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      out = out.replace(new RegExp(`\\b${esc}\\b`, "gi"), glossaryHi[enTerm]);
    });
    return out;
  }

  function tTarget(val) {
    return val ? tOrFallback(`tb_${val}`, val) : val;
  }

  function t(key, params = {}) {
    let val = i18nDict[key];
    if (typeof val !== "string") return key;
    Object.keys(params).forEach((k) => {
      val = val.replaceAll(`{${k}}`, String(params[k]));
    });
    return val;
  }

  async function loadI18n(lang) {
    currentLang = lang === "hi" ? "hi" : "en";
    document.documentElement.lang = currentLang;
    try { sessionStorage.setItem("app_lang", currentLang); } catch (_) {}
    try {
      const r = await fetch(`/api/i18n/${currentLang}`);
      if (r.ok) i18nDict = await r.json();
    } catch (_) {}
    if (currentLang === "hi" && !Object.keys(glossaryHi).length) {
      try {
        const gr = await fetch("/api/glossary/hi");
        if (gr.ok) glossaryHi = await gr.json();
      } catch (_) {}
    }
    const enBtn = document.getElementById("langBtnEn");
    const hiBtn = document.getElementById("langBtnHi");
    if (enBtn) enBtn.classList.toggle("active", currentLang === "en");
    if (hiBtn) hiBtn.classList.toggle("active", currentLang === "hi");
    applyStaticTranslations();
  }

  function tOrFallback(key, fallback) {
    return i18nDict[key] ? i18nDict[key] : fallback;
  }

  function tState(val) {
    return val ? tOrFallback(`state_${val}`, val) : val;
  }
  function tLevel(val) {
    return val ? tOrFallback(`level_${val}`, val) : val;
  }
  function tCategory(val) {
    return val ? tOrFallback(`cat_${val}`, val) : val;
  }
  function tMinistry(val) {
    return val ? tOrFallback(`min_${val}`, val) : val;
  }
  function tTier(tier) {
    if (tier === "Top match") return tOrFallback("tier_top", tier);
    if (tier === "Strong match") return tOrFallback("tier_strong", tier);
    if (tier === "Good match") return tOrFallback("tier_good", tier);
    if (tier === "General match") return tOrFallback("tier_general", tier);
    return tier;
  }
  function tStatusLabel(card) {
    if (card.status === "possibly_eligible") return tOrFallback("status_unverified", card.status_label || card.status);
    if (card.status === "not_eligible") {
      if ((card.status_label || "").includes("state")) return tOrFallback("status_not_state", card.status_label);
      if ((card.status_label || "").includes("age")) return tOrFallback("status_not_age", card.status_label);
    }
    return card.status_label || card.status;
  }
  function tMatchReason(mr) {
    if (mr === "Central / All-India scheme") return tOrFallback("mr_central", mr);
    if (mr === "Documents list published") return tOrFallback("mr_docs_published", mr);
    if (mr === "Matches disability / PwD") return tOrFallback("mr_match_disability", mr);
    if (mr === "Matches minority community") return tOrFallback("mr_match_minority", mr);
    if (mr === "Matches student status") return tOrFallback("mr_match_student", mr);
    if (mr === "Matches BPL status") return tOrFallback("mr_match_bpl", mr);
    if (mr === "Financial / DBT benefit") return tOrFallback("mr_adv_dbt", mr);
    if (mr === "Scholarship / education support") return tOrFallback("mr_adv_scholarship", mr);
    if (mr === "Subsidy / grant") return tOrFallback("mr_adv_subsidy", mr);
    if (mr === "Recurring pension / allowance") return tOrFallback("mr_adv_pension", mr);
    if (mr === "Insurance / health cover") return tOrFallback("mr_adv_insurance", mr);
    if (mr === "Loan / credit support") return tOrFallback("mr_adv_loan", mr);
    if (mr === "Housing support") return tOrFallback("mr_adv_housing", mr);
    if (mr === "Skill / employment support") return tOrFallback("mr_adv_skill", mr);
    if (mr.startsWith("State-specific: ")) {
      const st = mr.slice("State-specific: ".length);
      return t("mr_state_specific", { state: tState(st) });
    }
    if (mr.startsWith("Matches occupation: ")) {
      const v = mr.slice("Matches occupation: ".length);
      return t("mr_match_occupation", { value: tOrFallback(`opt_${v}`, v) });
    }
    if (mr.startsWith("Matches gender: ")) {
      const v = mr.slice("Matches gender: ".length);
      return t("mr_match_gender", { value: tOrFallback(`opt_${v}`, v) });
    }
    if (mr.startsWith("Matches social category: ")) {
      const v = mr.slice("Matches social category: ".length);
      return t("mr_match_social_category", { value: tOrFallback(`opt_${v}`, v) });
    }
    if (mr.startsWith("Matches ") && mr.endsWith(" area")) {
      const area = mr.slice("Matches ".length, -" area".length);
      return t("mr_match_area", { area: tOrFallback(`opt_${area}`, area) });
    }
    return mr;
  }

  function applyStaticTranslations() {
    const setText = (sel, key, params) => {
      const el = typeof sel === "string" ? document.querySelector(sel) : sel;
      if (el && i18nDict[key]) el.textContent = t(key, params);
    };
    const setAttr = (sel, attr, key) => {
      const el = document.querySelector(sel);
      if (el && i18nDict[key]) el.setAttribute(attr, t(key));
    };
    document.title = t("app_title");
    setText("#mainHeader h1", "app_title");
    if (schema && typeof schema.total_schemes === "number") {
      setText("#headerSubtitle", "app_subtitle", { count: schema.total_schemes.toLocaleString() });
    }
    setText("#navModeChecker", "nav_checker");
    setText("#navModeCatalog", "nav_catalog");
    setText("#form-heading", "form_heading");
    setText("#submitBtn", "form_submit");
    setText("#clearBtn", "form_clear");
    setText(".privacy-note", "form_privacy_note");
    setText(".hint-banner", "form_hint_required");
    setText("#editDetailsBtn", "results_edit_details");
    setText("#startOverBtn", "results_start_over");
    setText("#resultsFilterBar h3", "results_filter_heading");
    setText("#resultsFilterBar .section-note", "results_filter_note");
    setAttr("#resSearch", "placeholder", "results_filter_search");
    setText("#resResetBtn", "results_filter_reset");
    setText("#groupEligible .group-heading", "results_group_eligible");
    setText("#groupPossibly .group-heading", "results_group_possibly");
    setText("#groupNot .group-heading", "results_group_not");
    setText(".criteria-summary-card h2", "results_heading");
    setText(".criteria-summary-card .section-note", "results_note");
    setText("#refineSection h3", "results_refine_heading");
    setText("#refineSection .section-note", "results_refine_note");

    // Translate "Only show schemes with published documents list" checkbox label text node
    const docsChk = document.getElementById("resHasDocs");
    if (docsChk && docsChk.parentElement) {
      const textNodes = Array.from(docsChk.parentElement.childNodes).filter((n) => n.nodeType === 3);
      if (textNodes.length) textNodes[textNodes.length - 1].textContent = ` ${t("results_filter_docs_only")}`;
    }

    // Translate Match Tier dropdown options
    const tierSel = document.getElementById("resTier");
    if (tierSel) {
      const map = {
        "": "results_filter_tier_all",
        "Top match": "results_filter_tier_top",
        "Strong match": "results_filter_tier_strong",
        "Good match": "results_filter_tier_good",
        "General match": "results_filter_tier_general",
      };
      Array.from(tierSel.options).forEach((opt) => {
        if (map[opt.value]) opt.textContent = t(map[opt.value]);
      });
    }

    // Translate Benefit Type dropdown options
    const btSel = document.getElementById("resBenefitType");
    if (btSel) {
      const btMap = {
        "": "bt_all",
        "scholarship": "bt_scholarship",
        "subsidy_grant": "bt_subsidy_grant",
        "pension": "bt_pension",
        "loan": "bt_loan",
        "insurance": "bt_insurance",
        "housing": "bt_housing",
        "training_skill": "bt_training_skill",
      };
      Array.from(btSel.options).forEach((opt) => {
        if (btMap[opt.value]) opt.textContent = t(btMap[opt.value]);
      });
    }

    // Translate top outcome tabs while keeping count spans intact
    const tabPoss = document.querySelector('.tab-btn[data-view="actionable"]');
    const tabElig = document.querySelector('.tab-btn[data-view="eligible"]');
    const tabNot = document.getElementById("toggleWhyNotBtn");
    const cPoss = document.getElementById("cntPossibly")?.textContent || "0";
    const cElig = document.getElementById("cntEligible")?.textContent || "0";
    const cNot = document.getElementById("cntNot")?.textContent || "0";
    if (tabPoss) tabPoss.innerHTML = `${t("results_tab_possibly", { count: `<span id="cntPossibly">${cPoss}</span>` })}`;
    if (tabElig) tabElig.innerHTML = `${t("results_tab_eligible", { count: `<span id="cntEligible">${cElig}</span>` })}`;
    if (tabNot) tabNot.innerHTML = `${t("results_tab_why_not", { count: `<span id="cntNot">${cNot}</span>` })}`;

    setText("#viewCatalog h2", "catalog_heading");
    setAttr("#catSearch", "placeholder", "catalog_search_placeholder");
    setText("#catalogResetBtn", "catalog_reset");
    setText("#catState option[value='']", "catalog_state_all");
    setText("#catCategory option[value='']", "catalog_cat_all");
    setText("#catLevel option[value='']", "catalog_lvl_all");
    setText("#catMinistry option[value='']", "catalog_min_all");
    setText("#backToCatalogBtn", "detail_back_catalog");
    setText("#backToPrevBottomBtn", "detail_prev_page");
    setText("#openCatChecklistBtn", "detail_checklist");
    setText("#catDetailLoading", "detail_loading");
    setText("#viewCatalogDetail .disclaimer-banner", "detail_disclaimer");
    setText("#catDetailContent h3", "detail_eligibility");
    setText("#catDetailExclusionsCard h3", "detail_exclusions");
    setText("#catDetailDocuments", "card_not_published");
    setText("#checklistBackBtn", "checklist_back");
    const detailCards = document.querySelectorAll("#catDetailContent .doc-list-card h3");
    if (detailCards[0]) detailCards[0].textContent = tOrFallback("detail_eligibility", "Eligibility Criteria");
    if (detailCards[1]) detailCards[1].textContent = tOrFallback("detail_exclusions", "Exclusions");
    if (detailCards[2]) detailCards[2].textContent = tOrFallback("detail_documents", "Documents Required");
  }

  const viewForm = document.getElementById("viewForm");
  const viewResults = document.getElementById("viewResults");
  const viewDocuments = document.getElementById("viewDocuments");
  const viewCatalog = document.getElementById("viewCatalog");
  const viewCatalogDetail = document.getElementById("viewCatalogDetail");
  const viewChecklist = document.getElementById("viewChecklist");
  const mainHeader = document.getElementById("mainHeader");
  const checklistTitle = document.getElementById("checklistTitle");
  const checklistItems = document.getElementById("checklistItems");
  const checklistBackBtn = document.getElementById("checklistBackBtn");
  const openDocChecklistBtn = document.getElementById("openDocChecklistBtn");
  const openCatChecklistBtn = document.getElementById("openCatChecklistBtn");
  const topBreadcrumb = document.getElementById("topBreadcrumb");
  const navModeChecker = document.getElementById("navModeChecker");
  const navModeCatalog = document.getElementById("navModeCatalog");

  let catalogFiltersLoaded = false;
  let catalogPage = 1;
  let catalogTimer = null;
  let currentDocSchemeId = null;
  let currentCatalogSlug = null;
  let lastChecklistBackPath = "/";
  let lastCatalogBackPath = "/catalog";

  const catSearch = document.getElementById("catSearch");
  const catState = document.getElementById("catState");
  const catCategory = document.getElementById("catCategory");
  const catLevel = document.getElementById("catLevel");
  const catMinistry = document.getElementById("catMinistry");
  const headerSubtitle = document.getElementById("headerSubtitle");
  const refineSection = document.getElementById("refineSection");
  const refineFieldsContainer = document.getElementById("refineFields");
  const resSearch = document.getElementById("resSearch");
  const resTier = document.getElementById("resTier");
  const resCategory = document.getElementById("resCategory");
  const resLevel = document.getElementById("resLevel");
  const resMinistry = document.getElementById("resMinistry");
  const resBenefitType = document.getElementById("resBenefitType");
  const resHasDocs = document.getElementById("resHasDocs");
  const resResetBtn = document.getElementById("resResetBtn");
  const catDocsChecklist = document.getElementById("catDocsChecklist");
  const catalogStatsNote = document.getElementById("catalogStatsNote");
  const catalogStatusBar = document.getElementById("catalogStatusBar");
  const catalogList = document.getElementById("catalogList");
  const catalogPagination = document.getElementById("catalogPagination");
  const catPrevBtn = document.getElementById("catPrevBtn");
  const catNextBtn = document.getElementById("catNextBtn");
  const catPageInfo = document.getElementById("catPageInfo");
  const catalogResetBtn = document.getElementById("catalogResetBtn");
  const backToCatalogBtn = document.getElementById("backToCatalogBtn");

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

    const isRequired = Boolean(field.required);
    const label = document.createElement("label");
    label.htmlFor = `input_${field.name}`;
    label.textContent = tOrFallback(`field_${field.name}`, field.label);
    if (field.unit) {
      const unitSpan = document.createElement("span");
      unitSpan.className = "unit-tag";
      const unitKey = field.unit === "years" ? "unit_years" : field.unit === "INR/year" ? "unit_inr_year" : null;
      unitSpan.textContent = ` (${unitKey ? tOrFallback(unitKey, field.unit) : field.unit})`;
      label.appendChild(unitSpan);
    }
    if (isRequired) {
      const star = document.createElement("span");
      star.className = "req-star";
      star.setAttribute("aria-hidden", "true");
      star.textContent = "*";
      label.appendChild(star);
    }
    wrapper.appendChild(label);

    if (field.type === "enum" || field.type === "boolean") {
      const select = document.createElement("select");
      select.id = `input_${field.name}`;
      select.name = field.name;

      const placeholderOpt = document.createElement("option");
      placeholderOpt.value = "";
      placeholderOpt.textContent = tOrFallback("form_select_placeholder", "-- Select --");
      select.appendChild(placeholderOpt);

      if (field.type === "boolean") {
        [
          { value: "true", label: tOrFallback("form_yes", "Yes") },
          { value: "false", label: tOrFallback("form_no", "No") },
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
          o.textContent =
            field.name === "state"
              ? tState(opt.value)
              : tOrFallback(`opt_${opt.value}`, opt.label);
          select.appendChild(o);
        });
      }

      if (field.allow_prefer_not_to_say && !isRequired) {
        const skipOpt = document.createElement("option");
        skipOpt.value = "prefer_not_to_say";
        skipOpt.textContent = tOrFallback("form_prefer_not_to_say_skip", "Prefer not to say / Skip");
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
      const unitKey = field.unit === "years" ? "unit_years" : field.unit === "INR/year" ? "unit_inr_year" : null;
      const unitTxt = field.unit ? (unitKey ? tOrFallback(unitKey, field.unit) : field.unit) : "";
      input.placeholder = unitTxt ? t("form_enter_unit", { unit: unitTxt }) : tOrFallback("form_enter_value", "Enter value");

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

      if (field.allow_prefer_not_to_say && !isRequired) {
        const skipBtn = document.createElement("button");
        skipBtn.type = "button";
        skipBtn.className = `skip-toggle${isSkipped ? " active" : ""}`;
        skipBtn.textContent = tOrFallback("form_prefer_not_to_say", "Prefer not to say");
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

    if (isRequired) {
      const errMsg = document.createElement("p");
      errMsg.className = "field-error hidden";
      errMsg.id = `err_${field.name}`;
      errMsg.setAttribute("role", "alert");
      wrapper.appendChild(errMsg);
    }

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
    homeBtn.textContent = tOrFallback("nav_profile_form", "Profile Form");
    homeBtn.addEventListener("click", () => navigateTo("/"));
    topBreadcrumb.appendChild(homeBtn);

    if (screen === "results" || (screen === "documents" && lastResults)) {
      const sep = document.createElement("span");
      sep.textContent = "/";
      topBreadcrumb.appendChild(sep);

      const resBtn = document.createElement("button");
      resBtn.type = "button";
      resBtn.textContent = tOrFallback("nav_results", "Results");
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
    const isChecklist = screen === "checklist";
    mainHeader.classList.toggle("hidden", isChecklist);
    viewForm.classList.toggle("hidden", screen !== "form");
    viewResults.classList.toggle("hidden", screen !== "results");
    viewDocuments.classList.toggle("hidden", screen !== "documents");
    viewCatalog.classList.toggle("hidden", screen !== "catalog");
    viewCatalogDetail.classList.toggle("hidden", screen !== "catalog_detail");
    viewChecklist.classList.toggle("hidden", !isChecklist);

    const isCatalogMode = screen === "catalog" || screen === "catalog_detail";
    navModeChecker.classList.toggle("active", !isCatalogMode);
    navModeCatalog.classList.toggle("active", isCatalogMode);

    updateBreadcrumb(screen, schemeId ? `Scheme #${schemeId} Docs` : "");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function navigateTo(path, push = true) {
    if (push && window.location.pathname !== path) {
      window.history.pushState({}, "", path);
    }
    const schemeChkMatch = path.match(/^\/schemes\/(\d+)\/checklist\/?$/);
    if (schemeChkMatch) {
      const sid = parseInt(schemeChkMatch[1], 10);
      lastChecklistBackPath = `/schemes/${sid}/documents`;
      showScreen("checklist", sid);
      loadChecklistScreen({ schemeId: sid });
      return;
    }
    const catChkMatch = path.match(/^\/catalog\/([^/]+)\/checklist\/?$/);
    if (catChkMatch) {
      const slug = decodeURIComponent(catChkMatch[1]);
      lastChecklistBackPath = `/catalog/${encodeURIComponent(slug)}`;
      showScreen("checklist");
      loadChecklistScreen({ slug });
      return;
    }
    const catDetailMatch = path.match(/^\/catalog\/([^/]+)\/?$/);
    if (catDetailMatch) {
      const slug = decodeURIComponent(catDetailMatch[1]);
      currentCatalogSlug = slug;
      showScreen("catalog_detail");
      loadCatalogDetail(slug);
      return;
    }
    if (path === "/catalog" || path === "/catalog/") {
      showScreen("catalog");
      initCatalogView();
      return;
    }
    const docMatch = path.match(/^\/schemes\/(\d+)\/documents\/?$/);
    if (docMatch) {
      const sid = parseInt(docMatch[1], 10);
      currentDocSchemeId = sid;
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
    const rankPrefix = card.rank ? `#${card.rank} ` : "";
    if (card.slug) {
      const titleBtn = document.createElement("button");
      titleBtn.type = "button";
      titleBtn.textContent = `${rankPrefix}${card.name || card.scheme_name || card.slug}`;
      titleBtn.style.cssText =
        "background:none;border:none;padding:0;margin:0;color:inherit;font:inherit;text-align:left;cursor:pointer;";
      titleBtn.title = "View scheme details and checklist";
      titleBtn.addEventListener("click", () => {
        lastCatalogBackPath = "/results";
        navigateTo(`/catalog/${encodeURIComponent(card.slug)}`);
      });
      title.appendChild(titleBtn);
    } else {
      title.textContent = `${rankPrefix}${card.name || card.scheme_name || card.slug}`;
    }
    head.appendChild(title);
    const badgesWrap = document.createElement("div");
    badgesWrap.className = "badges";
    if (typeof card.match_score === "number") {
      const scoreBadge = document.createElement("span");
      scoreBadge.className = card.match_score >= 70 ? "badge badge-state" : card.match_score >= 52 ? "badge badge-central" : "badge badge-warn";
      scoreBadge.textContent = `${tTier(card.match_tier || "Match")} • ${card.match_score}/100`;
      badgesWrap.appendChild(scoreBadge);
    }
    const badge = document.createElement("span");
    badge.className = card.status === "eligible" ? "badge badge-state" : card.status === "not_eligible" ? "badge badge-muted" : "badge badge-warn";
    badge.textContent = tStatusLabel(card);
    badgesWrap.appendChild(badge);
    head.appendChild(badgesWrap);
    el.appendChild(head);

    if (card.match_reasons && card.match_reasons.length) {
      const rChips = document.createElement("div");
      rChips.className = "criteria-chips";
      card.match_reasons.forEach((mr) => {
        const chip = document.createElement("span");
        chip.className = "criteria-chip";
        chip.textContent = tMatchReason(mr);
        rChips.appendChild(chip);
      });
      el.appendChild(rChips);
    }

    const gov = document.createElement("p");
    gov.className = "gov-label";
    gov.textContent = card.is_central
      ? tOrFallback("gov_central", "Central Government / All India")
      : t("gov_state_suffix", {
          state: (card.states && card.states.length ? card.states.map(tState).join(", ") : tLevel("State")),
          level: tLevel(card.level || "State"),
        });
    el.appendChild(gov);

    if (card.reasons && card.reasons.length) {
      const reasonP = document.createElement("p");
      reasonP.className = "scheme-summary";
      reasonP.textContent = t("card_reason_prefix", { reason: card.reasons.join(" ") });
      el.appendChild(reasonP);
    }

    if (card.conservative_warnings && card.conservative_warnings.length) {
      const wBox = document.createElement("div");
      wBox.className = "hint-banner";
      wBox.style.margin = "8px 0";
      wBox.style.borderColor = "#f59e0b";
      const wTitle = document.createElement("strong");
      wTitle.textContent = tOrFallback("cons_warn_title", "May not match — check eligibility text");
      wBox.appendChild(wTitle);
      card.conservative_warnings.forEach((w) => {
        const wp = document.createElement("p");
        wp.className = "section-note";
        wp.style.margin = "4px 0 0";
        wp.textContent = `${w.var} (${w.op} ${Array.isArray(w.value) ? w.value.join("/") : w.value}): "${w.evidence}"`;
        wBox.appendChild(wp);
      });
      const rBtn = document.createElement("button");
      rBtn.type = "button";
      rBtn.className = "mt-toggle";
      rBtn.style.marginLeft = "0";
      rBtn.style.marginTop = "6px";
      rBtn.textContent = tOrFallback("cons_report_wrong_btn", "This is wrong");
      rBtn.addEventListener("click", () => {
        const first = card.conservative_warnings[0] || {};
        rBtn.disabled = true;
        fetch("/api/report_wrong", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ slug: card.slug || "", var: first.var || "", op: first.op || "", note: "" }),
        })
          .then((resp) => {
            rBtn.textContent = resp.ok
              ? tOrFallback("cons_report_saved", "Reported — thank you")
              : tOrFallback("cons_report_wrong_btn", "This is wrong");
            if (!resp.ok) rBtn.disabled = false;
          })
          .catch(() => { rBtn.disabled = false; });
      });
      wBox.appendChild(rBtn);
      el.appendChild(wBox);
    }

    if (card.eligibility) {
      const eligDetails = document.createElement("details");
      const eligSum = document.createElement("summary");
      eligSum.textContent = tOrFallback("card_eligibility", "Eligibility criteria");
      const eligPre = document.createElement("div");
      eligPre.className = "pre-text";
      eligPre.textContent = card.eligibility;
      eligDetails.append(eligSum, eligPre);
      el.appendChild(eligDetails);
    }

    if (card.exclusions) {
      const exclDetails = document.createElement("details");
      const exclSum = document.createElement("summary");
      exclSum.textContent = tOrFallback("card_exclusions", "Exclusions");
      const exclPre = document.createElement("div");
      exclPre.className = "pre-text";
      exclPre.textContent = card.exclusions;
      exclDetails.append(exclSum, exclPre);
      el.appendChild(exclDetails);
    }

    const docsDetails = document.createElement("details");
    const docsSum = document.createElement("summary");
    docsSum.textContent = card.documents_missing
      ? tOrFallback("card_documents_missing", "Documents required (not published)")
      : tOrFallback("card_documents", "Documents required");
    const docsPre = document.createElement("div");
    docsPre.className = "pre-text";
    docsPre.textContent = card.documents_missing
      ? tOrFallback("card_not_published", "not published")
      : (card.documents_text || tOrFallback("card_not_published", "not published"));
    docsDetails.append(docsSum, docsPre);
    el.appendChild(docsDetails);

    const metaP = document.createElement("p");
    metaP.className = "section-note";
    metaP.textContent = `${tOrFallback("card_verify_note", "Verify on myScheme before applying.")} • ${t("card_collected", { date: card.fetched_at || "unknown" })}`;
    el.appendChild(metaP);

    const ctaRow = document.createElement("div");
    ctaRow.className = "card-doc-cta";
    const offLink = document.createElement("a");
    offLink.className = "official-link";
    offLink.href = card.url;
    offLink.target = "_blank";
    offLink.rel = "noopener noreferrer";
    offLink.textContent = tOrFallback("card_official_link", "Official myScheme Page ↗");
    ctaRow.appendChild(offLink);
    el.appendChild(ctaRow);

    return el;
  }

  function applyTabFilter() {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === currentTabView);
    });
    const gElig = document.getElementById("groupEligible");
    const gLikely = document.getElementById("groupLikely");
    const gPoss = document.getElementById("groupPossibly");
    const gNot = document.getElementById("groupNot");
    if (gElig) gElig.classList.toggle("hidden", currentTabView !== "eligible" && !(currentTabView === "actionable" && (lastResults?.eligible || []).length));
    if (gLikely) gLikely.classList.toggle("hidden", currentTabView !== "actionable" && currentTabView !== "likely_eligible");
    if (gPoss) gPoss.classList.toggle("hidden", currentTabView !== "actionable" && currentTabView !== "possibly_eligible");
    if (gNot) gNot.classList.toggle("hidden", currentTabView !== "not_eligible");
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

    disclaimerBanner.textContent = tOrFallback("disclaimer_preliminary", data.preliminary_disclaimer);

    const meta = data.meta || {};
    const eligCount = meta.eligible_count ?? (data.eligible || []).length;
    const likelyCount = meta.likely_eligible_count ?? (data.likely_eligible || []).length;
    const possCount = meta.possibly_eligible_count ?? (data.possibly_eligible || []).length;
    const notCount = meta.not_eligible_count ?? (data.not_eligible || []).length;
    const stateLabel = meta.state ? tState(meta.state) : tOrFallback("catalog_state_all", "All States");

    summaryStrip.innerHTML = "";
    const left = document.createElement("span");
    left.textContent = `${eligCount} Eligible | ${likelyCount} Likely | ${possCount} Possibly | ${notCount} Not Eligible`;
    const right = document.createElement("span");
    right.textContent = t("results_summary_filter", { state: stateLabel, total: meta.total_evaluated || 0 });
    summaryStrip.appendChild(left);
    summaryStrip.appendChild(right);

    coverageBanner.classList.add("hidden");

    // Show refine questions ONLY when verified rule sets are present in results
    const hasRuleMatches = Boolean(meta.has_rule_set_matches) && (schema.refine_fields || []).length > 0;
    refineSection.classList.toggle("hidden", !hasRuleMatches);
    if (hasRuleMatches) {
      refineFieldsContainer.innerHTML = "";
      schema.refine_fields.forEach((f) => refineFieldsContainer.appendChild(createFieldElement(f)));
    }

    document.getElementById("cntEligible").textContent = String(eligCount);
    const cntLikelyEl = document.getElementById("cntLikely");
    if (cntLikelyEl) cntLikelyEl.textContent = String(likelyCount);
    document.getElementById("cntPossibly").textContent = String(likelyCount + possCount);
    document.getElementById("cntNot").textContent = String(notCount);

    populateResultsFilterOptions([...(data.likely_eligible || []), ...(data.possibly_eligible || [])]);
    applyResultsFilters();
  }

  function populateResultsFilterOptions(items) {
    const fillSelect = (sel, values, defaultLabel, labelFn) => {
      if (!sel) return;
      const prev = sel.value;
      sel.innerHTML = `<option value="">${defaultLabel}</option>`;
      values.forEach((v) => {
        const opt = document.createElement("option");
        opt.value = v;
        opt.textContent = labelFn ? labelFn(v) : v;
        sel.appendChild(opt);
      });
      if (values.includes(prev)) sel.value = prev;
    };
    const cats = new Set();
    const lvls = new Set();
    const mins = new Set();
    items.forEach((c) => {
      (c.categories || []).forEach((x) => x && cats.add(x));
      if (c.level) lvls.add(c.level);
      if (c.ministry) mins.add(c.ministry);
    });
    fillSelect(resCategory, Array.from(cats).sort(), tOrFallback("results_filter_cat_all", "All Categories"), tCategory);
    fillSelect(resLevel, Array.from(lvls).sort(), tOrFallback("results_filter_lvl_all", "All Levels"), tLevel);
    fillSelect(resMinistry, Array.from(mins).sort(), tOrFallback("results_filter_min_all", "All Ministries"), tMinistry);
  }

  function applyResultsFilters() {
    if (!lastResults) return;
    const q = (resSearch && resSearch.value.trim().toLowerCase()) || "";
    const tier = (resTier && resTier.value) || "";
    const cat = (resCategory && resCategory.value) || "";
    const lvl = (resLevel && resLevel.value) || "";
    const min = (resMinistry && resMinistry.value) || "";
    const btype = (resBenefitType && resBenefitType.value) || "";
    const docsOnly = Boolean(resHasDocs && resHasDocs.checked);

    const filterList = (items) =>
      (items || []).filter((c) => {
        if (tier && c.match_tier !== tier) return false;
        if (cat && !(c.categories || []).includes(cat)) return false;
        if (lvl && c.level !== lvl) return false;
        if (min && c.ministry !== min) return false;
        if (btype && !(c.benefit_types || []).includes(btype)) return false;
        if (docsOnly && c.documents_missing) return false;
        if (q) {
          const hay = `${c.name || ""} ${c.brief_description || ""} ${c.eligibility || ""} ${(c.categories || []).join(" ")}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

    const filteredLikely = filterList(lastResults.likely_eligible);
    const filteredPoss = filterList(lastResults.possibly_eligible);
    const fillGroup = (id, items, emptyMsg) => {
      const box = document.getElementById(id);
      if (!box) return;
      box.innerHTML = "";
      if (!items.length) {
        const p = document.createElement("p");
        p.className = "help-text";
        p.textContent = emptyMsg;
        box.appendChild(p);
      } else {
        items.slice(0, 100).forEach((c) => box.appendChild(renderResultCard(c)));
        if (items.length > 100) {
          const note = document.createElement("p");
          note.className = "section-note";
          note.textContent = `Showing top 100 of ${items.length.toLocaleString()} ranked matches. Use the filters above to narrow further.`;
          box.appendChild(note);
        }
      }
    };

    fillGroup("listEligible", lastResults.eligible || [], tOrFallback("results_empty_eligible", "No schemes have approved verified rule sets yet."));
    fillGroup("listLikely", filteredLikely, "No auto-extracted schemes passed every rule with zero open items for these filters.");
    fillGroup("listPossibly", filteredPoss, tOrFallback("results_empty_possibly", "No schemes match the current filters."));
    fillGroup("listNot", lastResults.not_eligible || [], tOrFallback("results_empty_not", "No schemes excluded by state or age."));
    const cntLikelyEl = document.getElementById("cntLikely");
    if (cntLikelyEl) cntLikelyEl.textContent = String(filteredLikely.length);
    const cntPossEl = document.getElementById("cntPossibly");
    if (cntPossEl) cntPossEl.textContent = String(filteredLikely.length + filteredPoss.length);
    if (currentTabView === "eligible" && !(lastResults.eligible || []).length && (filteredLikely.length + filteredPoss.length)) {
      currentTabView = "actionable";
    }
    const meta = lastResults.meta || {};
    const eligCount = meta.eligible_count ?? (lastResults.eligible || []).length;
    const notCount = meta.not_eligible_count ?? (lastResults.not_eligible || []).length;
    const stateLabel = meta.state ? tState(meta.state) : tOrFallback("catalog_state_all", "All States");
    if (summaryStrip) {
      summaryStrip.innerHTML = "";
      const left = document.createElement("span");
      left.textContent = `${eligCount} Eligible | ${filteredLikely.length} Likely | ${filteredPoss.length} Possibly | ${notCount} Not Eligible`;
      const right = document.createElement("span");
      right.textContent = t("results_summary_filter", { state: stateLabel, total: meta.total_evaluated || 0 });
      summaryStrip.appendChild(left);
      summaryStrip.appendChild(right);
    }
    applyTabFilter();
  }

  if (resSearch) resSearch.addEventListener("input", applyResultsFilters);
  [resTier, resCategory, resLevel, resMinistry, resBenefitType, resHasDocs].forEach((el) => {
    if (el) el.addEventListener("change", applyResultsFilters);
  });
  if (resResetBtn) {
    resResetBtn.addEventListener("click", () => {
      if (resSearch) resSearch.value = "";
      if (resTier) resTier.value = "";
      if (resCategory) resCategory.value = "";
      if (resLevel) resLevel.value = "";
      if (resMinistry) resMinistry.value = "";
      if (resBenefitType) resBenefitType.value = "";
      if (resHasDocs) resHasDocs.checked = false;
      applyResultsFilters();
    });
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

  function validateRequiredFields() {
    if (!schema) return true;
    const requiredFields = schema.core.filter((f) => Boolean(f.required));
    let firstInvalidEl = null;

    requiredFields.forEach((f) => {
      const wrapper = formEl.querySelector(`.field-item[data-field-name="${f.name}"]`);
      const errEl = document.getElementById(`err_${f.name}`);
      const inputEl = document.getElementById(`input_${f.name}`);
      const val = formState[f.name];
      let error = "";

      if (val === undefined || val === null || val === "" || val === "prefer_not_to_say") {
        error = `${f.label} is required.`;
      } else if (f.type === "integer" && (Number.isNaN(val) || !Number.isInteger(val) || val < 0)) {
        error = `Please enter a valid whole number for ${f.label}.`;
      } else if (f.type === "number" && (Number.isNaN(val) || val < 0)) {
        error = `Please enter a valid number for ${f.label}.`;
      }

      if (error) {
        if (wrapper) wrapper.classList.add("field-invalid");
        if (errEl) {
          errEl.textContent = error;
          errEl.classList.remove("hidden");
        }
        if (!firstInvalidEl && inputEl) firstInvalidEl = inputEl;
      } else {
        if (wrapper) wrapper.classList.remove("field-invalid");
        if (errEl) {
          errEl.textContent = "";
          errEl.classList.add("hidden");
        }
      }
    });

    if (firstInvalidEl) {
      firstInvalidEl.scrollIntoView({ behavior: "smooth", block: "center" });
      firstInvalidEl.focus();
      return false;
    }
    return true;
  }

  formEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    formError.classList.add("hidden");
    syncConditionalFields();
    if (!validateRequiredFields()) {
      return;
    }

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

  async function initCatalogView() {
    if (!catalogFiltersLoaded) {
      catalogFiltersLoaded = true;
      const resp = await fetch("/api/catalog/filters");
      const data = await resp.json();
      catalogStatsNote.textContent =
        `${data.total_schemes.toLocaleString()} total schemes indexed (${data.has_documents_count.toLocaleString()} with documents text). Showing 20 per page.`;

      data.states.forEach((st) => {
        const opt = document.createElement("option");
        opt.value = st;
        opt.textContent = tState(st);
        catState.appendChild(opt);
      });
      data.categories.forEach((cat) => {
        const opt = document.createElement("option");
        opt.value = cat;
        opt.textContent = tCategory(cat);
        catCategory.appendChild(opt);
      });
      data.levels.forEach((lvl) => {
        const opt = document.createElement("option");
        opt.value = lvl;
        opt.textContent = tLevel(lvl);
        catLevel.appendChild(opt);
      });
      (data.ministries || []).forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = tMinistry(m);
        catMinistry.appendChild(opt);
      });

      catDocsChecklist.innerHTML = "";
      (data.document_tags || []).forEach((tag) => {
        const lbl = document.createElement("label");
        lbl.className = "docs-check-item";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.value = tag;
        cb.addEventListener("change", () => loadCatalogSchemes(1));
        const span = document.createElement("span");
        span.textContent = tag;
        lbl.append(cb, span);
        catDocsChecklist.appendChild(lbl);
      });
    }
    await loadCatalogSchemes(catalogPage);
  }

  function getSelectedDocsFilter() {
    return Array.from(catDocsChecklist.querySelectorAll("input:checked")).map((cb) => cb.value);
  }

  async function loadCatalogSchemes(page = 1) {
    catalogPage = page;
    const params = new URLSearchParams({
      state: catState.value,
      category: catCategory.value,
      level: catLevel.value,
      ministry: catMinistry.value,
      q: catSearch.value.trim(),
      page: String(page),
      page_size: "20",
    });

    catalogStatusBar.textContent = "Loading schemes...";
    const resp = await fetch(`/api/catalog/schemes?${params.toString()}`);
    const data = await resp.json();

    catalogStatusBar.innerHTML = `<span class="stat-pill">Showing ${data.items.length} of <strong>${data.total.toLocaleString()}</strong> matching schemes</span>` +
      (data.total_pages ? `<span class="stat-pill">Page ${data.page} of ${data.total_pages}</span>` : "");

    catalogList.innerHTML = "";
    if (!data.items.length) {
      catalogList.innerHTML = `<div class="card"><p class="section-note">No schemes matched your current filters.</p></div>`;
    } else {
      data.items.forEach((item) => {
        const card = document.createElement("article");
        const isCentral = (item.level || "").toLowerCase() === "central";
        card.className = `scheme-card ${isCentral ? "catalog-central" : "catalog-state"}`;

        const head = document.createElement("div");
        head.className = "card-header";
        const title = document.createElement("h4");
        title.textContent = item.name;
        const badges = document.createElement("div");
        badges.className = "badges";
        if (item.level) {
          const bLvl = document.createElement("span");
          bLvl.className = `badge ${isCentral ? "badge-central" : "badge-state"}`;
          bLvl.textContent = item.level;
          badges.appendChild(bLvl);
        }
        head.append(title, badges);
        card.appendChild(head);

        const gov = document.createElement("p");
        gov.className = "gov-label";
        gov.textContent = isCentral
          ? "Central Government"
          : `${(item.states && item.states.length ? item.states.slice(0, 2).join(", ") : "State")} Government`;
        card.appendChild(gov);

        if (item.ministry || (item.categories && item.categories.length)) {
          const meta = document.createElement("p");
          meta.className = "section-note";
          meta.textContent = [item.ministry, ...(item.categories || [])].filter(Boolean).join(" • ");
          card.appendChild(meta);
        }

        if (item.brief_description) {
          const desc = document.createElement("p");
          desc.className = "scheme-summary";
          desc.textContent = item.brief_description.slice(0, 240) + (item.brief_description.length > 240 ? "..." : "");
          card.appendChild(desc);
        }

        if (item.document_tags && item.document_tags.length) {
          const chips = document.createElement("div");
          chips.className = "criteria-chips";
          item.document_tags.forEach((t) => {
            const c = document.createElement("span");
            c.className = "criteria-chip";
            c.textContent = t;
            chips.appendChild(c);
          });
          card.appendChild(chips);
        }

        const foot = document.createElement("div");
        foot.className = "card-footer";
        const detailBtn = document.createElement("button");
        detailBtn.type = "button";
        detailBtn.className = "btn-primary";
        detailBtn.textContent = "View Eligibility & Documents";
        detailBtn.addEventListener("click", () => navigateTo(`/catalog/${encodeURIComponent(item.slug)}`));

        const extLink = document.createElement("a");
        extLink.href = item.url;
        extLink.target = "_blank";
        extLink.rel = "noopener noreferrer";
        extLink.className = "official-link";
        extLink.textContent = "Official myScheme Page ↗";

        foot.append(detailBtn, extLink);
        card.appendChild(foot);
        catalogList.appendChild(card);
      });
    }

    if (data.total_pages > 1) {
      catalogPagination.classList.remove("hidden");
      catPageInfo.textContent = `Page ${data.page} of ${data.total_pages}`;
      catPrevBtn.disabled = data.page <= 1;
      catNextBtn.disabled = data.page >= data.total_pages;
    } else {
      catalogPagination.classList.add("hidden");
    }
  }

  async function loadCatalogDetail(slug) {
    const loading = document.getElementById("catDetailLoading");
    const errBox = document.getElementById("catDetailError");
    const content = document.getElementById("catDetailContent");
    loading.classList.remove("hidden");
    errBox.classList.add("hidden");
    content.classList.add("hidden");

    try {
      const resp = await fetch(`/api/catalog/schemes/${encodeURIComponent(slug)}`);
      const d = await resp.json();
      if (!resp.ok) {
        throw new Error(d.detail || "Unable to load scheme details.");
      }

      document.getElementById("catDetailName").textContent =
        currentLang === "hi" ? (d.name_hi || applyGlossaryHi(d.name)) : d.name;
      document.getElementById("catDetailBrief").textContent =
        currentLang === "hi" ? (d.brief_description_hi || applyGlossaryHi(d.brief_description || "")) : (d.brief_description || "");

      const badges = document.getElementById("catDetailBadges");
      badges.innerHTML = "";
      if (d.level) {
        const b = document.createElement("span");
        b.className = "badge badge-level";
        b.textContent = tLevel(d.level);
        badges.appendChild(b);
      }
      if (d.scheme_type) {
        const b = document.createElement("span");
        b.className = "badge";
        b.textContent = d.scheme_type;
        badges.appendChild(b);
      }

      const meta = document.getElementById("catDetailMeta");
      meta.innerHTML = "";
      [
        [tOrFallback("detail_label_states", "States"), (d.states || []).map(tState).join(", ") || tState("All India")],
        [tOrFallback("detail_label_ministry", "Ministry"), d.ministry ? tMinistry(d.ministry) : "—"],
        [tOrFallback("detail_label_categories", "Categories"), (d.categories || []).map(tCategory).join(", ") || "—"],
        [tOrFallback("detail_label_targets", "Target Beneficiaries"), (d.target_beneficiaries || []).map(tTarget).join(", ") || "—"],
      ].forEach(([k, v]) => {
        const box = document.createElement("div");
        box.innerHTML = `<strong>${k}:</strong> <span></span>`;
        box.querySelector("span").textContent = v;
        meta.appendChild(box);
      });

      const links = document.getElementById("catDetailLinks");
      links.innerHTML = "";
      const a = document.createElement("a");
      a.href = d.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.className = "btn-primary";
      a.style.textDecoration = "none";
      a.textContent = tOrFallback("detail_open_official", "Open Official myScheme Page ↗");
      links.appendChild(a);

      const eligRaw = (d.eligibility && d.eligibility.trim()) ? d.eligibility : tOrFallback("detail_elig_fallback", "See the official myScheme page for eligibility details.");
      document.getElementById("catDetailEligibility").textContent =
        currentLang === "hi"
          ? `${tOrFallback("mt_fallback", "")}\n\n${applyGlossaryHi(eligRaw)}`
          : eligRaw;

      const excCard = document.getElementById("catDetailExclusionsCard");
      if (d.exclusions && d.exclusions.trim()) {
        excCard.classList.remove("hidden");
        document.getElementById("catDetailExclusions").textContent =
          currentLang === "hi" ? applyGlossaryHi(d.exclusions) : d.exclusions;
      } else {
        excCard.classList.add("hidden");
      }

      const tagBox = document.getElementById("catDetailDocTags");
      tagBox.innerHTML = "";
      (d.document_tags || []).forEach((tg) => {
        const chip = document.createElement("span");
        chip.className = "criteria-chip";
        chip.textContent = applyGlossaryHi(tg);
        tagBox.appendChild(chip);
      });

      const docsRaw = (d.documents_text && d.documents_text.trim() && d.documents_text !== "not published")
        ? d.documents_text
        : tOrFallback("detail_docs_fallback", "Documents list not published — check the official myScheme page.");
      document.getElementById("catDetailDocuments").textContent =
        currentLang === "hi" ? applyGlossaryHi(docsRaw) : docsRaw;

      content.classList.remove("hidden");
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    } finally {
      loading.classList.add("hidden");
    }
  }

  function parseChecklistFromText(rawText) {
    if (!rawText || !rawText.trim()) return [];
    const lines = rawText
      .split(/\r?\n/)
      .map((ln) => ln.replace(/^\s*(?:[-•*]|\d+[.)])\s*/, "").trim())
      .filter(Boolean);
    if (lines.length > 1) return lines;
    const numbered = rawText
      .split(/(?:^|\s+)\d+[.)]\s+/)
      .map((p) => p.replace(/^[;,.\s]+|[;,\s]+$/g, "").trim())
      .filter(Boolean);
    if (numbered.length > 1) return numbered;
    return [rawText.replace(/^\s*(?:[-•*]|\d+[.)])\s*/, "").trim()].filter(Boolean);
  }

  function renderChecklistRows(names) {
    checklistItems.innerHTML = "";
    if (!names.length) {
      const li = document.createElement("li");
      li.className = "checklist-row";
      li.textContent = tOrFallback("checklist_empty", "No documents listed");
      checklistItems.appendChild(li);
      return;
    }

    names.forEach((docName, rowIdx) => {
      const li = document.createElement("li");
      li.className = "checklist-row";

      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.id = `chk_doc_${rowIdx}`;

      const lbl = document.createElement("label");
      lbl.className = "checklist-label";
      lbl.htmlFor = cb.id;

      const displayName = currentLang === "hi" ? applyGlossaryHi(docName) : docName;
      const words = displayName.split(/\s+/).filter(Boolean);
      words.forEach((word, wIdx) => {
        const span = document.createElement("span");
        span.className = "checklist-word";
        span.style.setProperty("--word-delay", `${wIdx * 100}ms`);
        span.textContent = word;
        lbl.appendChild(span);
      });

      li.append(cb, lbl);
      checklistItems.appendChild(li);
    });
  }

  function cleanDocName(raw) {
    return String(raw || "")
      .replace(/^\s*(?:[-•*]|\d+[.)])\s*/, "")
      .trim();
  }

  function extractLiteralHintNames(partialHints) {
    const found = [];
    const seen = new Set();
    const patterns = [
      [/apply in plain paper/i, "Application in plain paper"],
      [/societies registration act/i, "Societies registration certificate"],
      [/against specific proposal/i, "Specific proposal"],
      [/online registration/i, "Online registration"],
      [/pgs certification/i, "PGS certification"],
      [/organic certification/i, "Organic certification"],
      [/certification charges/i, "Certification charges receipt"],
    ];
    (partialHints || []).forEach((h) => {
      const txt = String(h && h.document_name ? h.document_name : "");
      patterns.forEach(([re, label]) => {
        if (re.test(txt) && !seen.has(label.toLowerCase())) {
          seen.add(label.toLowerCase());
          found.push(label);
        }
      });
    });
    return found;
  }

  async function loadChecklistScreen({ schemeId = null, slug = null }) {
    checklistTitle.textContent = "Checklist";
    checklistItems.innerHTML = "";
    try {
      if (schemeId !== null) {
        const resp = await fetch(`/api/schemes/${schemeId}/documents`);
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || "Unable to load checklist.");
        if (data.scheme && data.scheme.name) checklistTitle.textContent = data.scheme.name;
        const combined = [
          ...(data.required_documents || []),
          ...(data.supporting_documents || []),
          ...(data.unspecified_documents || []),
          ...(data.documents || []),
        ];
        const seen = new Set();
        const names = [];
        combined.forEach((d) => {
          const clean = cleanDocName(d.document_name);
          const key = clean.toLowerCase();
          if (clean && !seen.has(key)) {
            seen.add(key);
            names.push(clean);
          }
        });
        if (!names.length && data.partial_hints && data.partial_hints.length) {
          names.push(...extractLiteralHintNames(data.partial_hints));
        }
        renderChecklistRows(names);
      } else if (slug) {
        const resp = await fetch(`/api/catalog/schemes/${encodeURIComponent(slug)}`);
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || "Unable to load checklist.");
        if (d.name) checklistTitle.textContent = d.name;
        let names = parseChecklistFromText(d.documents_text);
        if (!names.length && d.document_tags && d.document_tags.length) {
          names = d.document_tags.map((t) => String(t).trim()).filter(Boolean);
        }
        renderChecklistRows(names);
      }
    } catch (err) {
      renderChecklistRows([]);
    }
  }

  openDocChecklistBtn.addEventListener("click", () => {
    if (currentDocSchemeId !== null) {
      navigateTo(`/schemes/${currentDocSchemeId}/checklist`);
    }
  });
  openCatChecklistBtn.addEventListener("click", () => {
    if (currentCatalogSlug) {
      navigateTo(`/catalog/${encodeURIComponent(currentCatalogSlug)}/checklist`);
    }
  });
  checklistBackBtn.addEventListener("click", () => {
    navigateTo(lastChecklistBackPath || "/");
  });

  navModeChecker.addEventListener("click", () => navigateTo("/"));
  navModeCatalog.addEventListener("click", () => navigateTo("/catalog"));
  backToCatalogBtn.addEventListener("click", () => navigateTo(lastCatalogBackPath || "/catalog"));
  const backToPrevBottomBtn = document.getElementById("backToPrevBottomBtn");
  if (backToPrevBottomBtn) {
    backToPrevBottomBtn.addEventListener("click", () => navigateTo(lastCatalogBackPath || "/catalog"));
  }

  catSearch.addEventListener("input", () => {
    clearTimeout(catalogTimer);
    catalogTimer = setTimeout(() => loadCatalogSchemes(1), 220);
  });
  [catState, catCategory, catLevel, catMinistry].forEach((el) =>
    el.addEventListener("change", () => loadCatalogSchemes(1))
  );
  catPrevBtn.addEventListener("click", () => {
    if (catalogPage > 1) loadCatalogSchemes(catalogPage - 1);
  });
  catNextBtn.addEventListener("click", () => loadCatalogSchemes(catalogPage + 1));
  catalogResetBtn.addEventListener("click", () => {
    catSearch.value = "";
    catState.value = "";
    catCategory.value = "";
    catLevel.value = "";
    catMinistry.value = "";
    catDocsChecklist.querySelectorAll("input:checked").forEach((cb) => {
      cb.checked = false;
    });
    loadCatalogSchemes(1);
  });

  window.addEventListener("popstate", () => {
    navigateTo(window.location.pathname, false);
  });

  async function switchLanguage(lang) {
    if (lang === currentLang) return;
    await loadI18n(lang);
    renderCoreFields();
    syncConditionalFields();
    if (lastResults) {
      renderResults(lastResults);
    }
    const screen = !viewResults.classList.contains("hidden") ? "results"
      : !viewCatalog.classList.contains("hidden") ? "catalog"
      : !viewCatalogDetail.classList.contains("hidden") ? "catalog_detail"
      : "form";
    updateBreadcrumb(screen);
  }

  const langBtnEn = document.getElementById("langBtnEn");
  const langBtnHi = document.getElementById("langBtnHi");
  if (langBtnEn) langBtnEn.addEventListener("click", () => switchLanguage("en"));
  if (langBtnHi) langBtnHi.addEventListener("click", () => switchLanguage("hi"));

  async function init() {
    await loadI18n(currentLang);
    const resp = await fetch("/api/schema");
    schema = await resp.json();
    if (headerSubtitle && typeof schema.total_schemes === "number") {
      headerSubtitle.textContent = t("app_subtitle", { count: schema.total_schemes.toLocaleString() });
    }
    [...(schema.core || []), ...(schema.conditional || []), ...(schema.refine_fields || [])].forEach((f) => {
      fieldLookup[f.name] = f;
    });
    renderCoreFields();
    syncConditionalFields();
    navigateTo(window.location.pathname, false);
  }

  init();
})();
