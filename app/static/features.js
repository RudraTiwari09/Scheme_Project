/* Part A (Document Unlock Checklist) & Part B (Hindi/English Voice Input)
 * Pure DOM rendering via textContent only (never innerHTML for user/scheme text).
 * Privacy: stores selection/notice only in sessionStorage; never logs profiles, held docs, or transcripts.
 */
(function (global) {
  "use strict";

  // Pure helper (exported for Node unit tests too)
  function computeVoiceSelectionDiff(rows, getCurrentValue) {
    return (rows || []).map(function (r) {
      var cur = getCurrentValue(r.field);
      var hasCur = cur !== undefined && cur !== null && String(cur).trim() !== "" && String(cur) !== "prefer_not_to_say";
      var isDiff = r.status === "ok" && hasCur && String(cur) !== String(r.value);
      var defaultChecked = r.status === "ok" && !hasCur;
      return {
        field: r.field,
        value: r.value,
        status: r.status,
        hasCurrent: hasCur,
        currentValue: cur,
        isDifferent: isDiff,
        checked: defaultChecked,
      };
    });
  }

  function applyVoiceSelection(selections, setFieldValue) {
    var applied = [];
    (selections || []).forEach(function (item) {
      if (!item || !item.checked) return;
      if (item.value === undefined || item.value === null || item.value === "") return;
      setFieldValue(item.field, item.value);
      applied.push(item.field);
    });
    return applied;
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { computeVoiceSelectionDiff: computeVoiceSelectionDiff, applyVoiceSelection: applyVoiceSelection };
    return;
  }

  // ---- Browser runtime ----
  var i18nCache = { en: null, hi: null };
  var docMaster = null;
  var docUnlockTimer = null;
  var currentBucket = "ready";
  var currentPage = 1;
  var lastVoiceRows = [];
  var voiceRec = null;
  var voiceAutoStopTimer = null;
  var voiceTriedLocal = false;

  function getLang() {
    var hl = (document.documentElement.getAttribute("lang") || "").toLowerCase();
    if (hl.indexOf("hi") === 0) return "hi";
    try {
      var ss = sessionStorage.getItem("scheme_lang");
      if (ss === "hi" || ss === "en") return ss;
    } catch (e) {}
    return location.pathname.indexOf("/hi") === 0 ? "hi" : "en";
  }

  function t(key, params) {
    var lang = getLang();
    var bundle = i18nCache[lang] || i18nCache.en || {};
    var str = bundle[key] !== undefined ? bundle[key] : ((i18nCache.en && i18nCache.en[key]) || key);
    if (params) {
      Object.keys(params).forEach(function (k) {
        str = str.replace(new RegExp("\\{" + k + "\\}", "g"), String(params[k]));
      });
    }
    return str;
  }

  function loadBundle(lang) {
    if (i18nCache[lang]) return Promise.resolve(i18nCache[lang]);
    return fetch("/api/i18n/" + lang)
      .then(function (r) { return r.json(); })
      .then(function (d) { i18nCache[lang] = d; return d; });
  }

  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (k === "className") node.className = attrs[k];
        else if (k === "disabled" || k === "checked" || k === "open") node[k] = !!attrs[k];
        else node.setAttribute(k, attrs[k]);
      });
    }
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function readFormProfile() {
    var form = document.getElementById("eligibilityForm");
    var prof = {};
    if (!form) return prof;
    var controls = form.querySelectorAll("input, select");
    for (var i = 0; i < controls.length; i++) {
      var c = controls[i];
      var name = c.name || c.id;
      if (!name || name === "voiceLangSelect" || name === "voiceTranscript") continue;
      if (c.type === "checkbox") {
        if (c.checked) prof[name] = true;
      } else if (c.type === "radio") {
        if (c.checked) prof[name] = c.value;
      } else if (c.value !== "" && c.value !== "prefer_not_to_say") {
        prof[name] = c.value;
      }
    }
    return prof;
  }

  function getFormControl(field) {
    var form = document.getElementById("eligibilityForm");
    if (!form) return null;
    return form.querySelector('[name="' + field + '"]') || form.querySelector('#field-' + field) || document.getElementById(field);
  }

  function getFormFieldValue(field) {
    var c = getFormControl(field);
    if (!c) return "";
    if (c.type === "checkbox") return c.checked ? "true" : "";
    return c.value;
  }

  function setFormFieldValue(field, val) {
    var form = document.getElementById("eligibilityForm");
    if (!form) return;
    // Handle radio group if present
    var radios = form.querySelectorAll('input[type="radio"][name="' + field + '"]');
    if (radios && radios.length > 0) {
      var targetStr = String(val);
      for (var i = 0; i < radios.length; i++) {
        if (radios[i].value === targetStr || (val === true && radios[i].value === "true") || (val === false && radios[i].value === "false")) {
          radios[i].checked = true;
          radios[i].dispatchEvent(new Event("input", { bubbles: true }));
          radios[i].dispatchEvent(new Event("change", { bubbles: true }));
          return;
        }
      }
    }
    var c = getFormControl(field);
    if (!c) return;
    if (c.type === "checkbox") {
      c.checked = !!val;
    } else if (c.tagName === "SELECT") {
      var sVal = typeof val === "boolean" ? (val ? "true" : "false") : String(val);
      for (var j = 0; j < c.options.length; j++) {
        if (c.options[j].value === sVal) {
          c.value = sVal;
          break;
        }
      }
    } else {
      c.value = String(val);
    }
    c.dispatchEvent(new Event("input", { bubbles: true }));
    c.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function getHeldDocs() {
    try {
      var raw = sessionStorage.getItem("doc_unlock_held");
      var arr = raw ? JSON.parse(raw) : [];
      return Array.isArray(arr) ? arr : [];
    } catch (e) {
      return [];
    }
  }

  function setHeldDocs(arr) {
    try {
      sessionStorage.setItem("doc_unlock_held", JSON.stringify(arr));
    } catch (e) {}
  }

  function hasSubmittedProfile() {
    var p = readFormProfile();
    return Boolean(p.state && p.age && p.gender);
  }

  // ==================== PART A: DOCUMENT UNLOCK UI ====================
  function renderDocChecklist(container) {
    while (container.firstChild) container.removeChild(container.firstChild);
    if (!docMaster) return;
    var heldSet = {};
    getHeldDocs().forEach(function (id) { heldSet[id] = true; });
    var lang = getLang();
    var groups = {};
    var catOrder = ["identity", "income_category", "residence", "bank", "education", "work_land", "family", "other"];
    docMaster.forEach(function (d) {
      if (!groups[d.category]) groups[d.category] = [];
      groups[d.category].push(d);
    });

    catOrder.forEach(function (cat) {
      var list = groups[cat];
      if (!list || !list.length) return;
      var grp = el("div", { className: "doc-cat-group" });
      grp.appendChild(el("h4", { className: "doc-cat-heading" }, t("doc_cat_" + cat)));
      var grid = el("div", { className: "doc-check-grid" });
      list.forEach(function (d) {
        var wrap = el("div", { className: "doc-check-item" });
        var lbl = el("label", { className: "doc-check-label" });
        var cb = el("input", { type: "checkbox", value: d.id, "aria-label": lang === "hi" ? d.name_hi : d.name_en });
        cb.checked = !!heldSet[d.id];
        cb.addEventListener("change", function () {
          var cur = getHeldDocs().filter(function (x) { return x !== d.id; });
          if (cb.checked) cur.push(d.id);
          setHeldDocs(cur);
          currentPage = 1;
          scheduleDocUnlock();
        });
        lbl.appendChild(cb);
        lbl.appendChild(el("span", null, lang === "hi" ? d.name_hi : d.name_en));
        wrap.appendChild(lbl);
        var htg = lang === "hi" ? d.how_to_get_hi : d.how_to_get_en;
        if (htg) {
          var det = el("details", { className: "doc-htg" });
          det.appendChild(el("summary", null, t("doc_how_to_get")));
          det.appendChild(el("p", null, htg));
          wrap.appendChild(det);
        }
        grid.appendChild(wrap);
      });
      grp.appendChild(grid);
      container.appendChild(grp);
    });
  }

  function scheduleDocUnlock() {
    if (docUnlockTimer) clearTimeout(docUnlockTimer);
    docUnlockTimer = setTimeout(runDocUnlock, 300);
  }

  function runDocUnlock() {
    var out = document.getElementById("docUnlockOutput");
    var chips = document.getElementById("docUnlockChips");
    var suggestBox = document.getElementById("docUnlockSuggest");
    var statusEl = document.getElementById("docUnlockStatus");
    if (!out || !chips || !suggestBox || !statusEl) return;

    if (!hasSubmittedProfile()) {
      statusEl.textContent = t("doc_fill_form_first");
      while (out.firstChild) out.removeChild(out.firstChild);
      while (chips.firstChild) chips.removeChild(chips.firstChild);
      while (suggestBox.firstChild) suggestBox.removeChild(suggestBox.firstChild);
      return;
    }

    var strongOnly = !!(document.getElementById("docStrongOnly") && document.getElementById("docStrongOnly").checked);
    statusEl.textContent = t("doc_loading");
    fetch("/api/doc_unlock", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        profile: readFormProfile(),
        held: getHeldDocs(),
        bucket: currentBucket,
        page: currentPage,
        strong_only: strongOnly,
        lang: getLang(),
      }),
    })
      .then(function (r) {
        if (!r.ok) throw new Error("bad status");
        return r.json();
      })
      .then(function (data) {
        statusEl.textContent = "";
        renderDocUnlockResults(data);
      })
      .catch(function () {
        statusEl.textContent = t("doc_error");
      });
  }

  function renderDocUnlockResults(data) {
    var chips = document.getElementById("docUnlockChips");
    var suggestBox = document.getElementById("docUnlockSuggest");
    var out = document.getElementById("docUnlockOutput");
    while (chips.firstChild) chips.removeChild(chips.firstChild);
    while (suggestBox.firstChild) suggestBox.removeChild(suggestBox.firstChild);
    while (out.firstChild) out.removeChild(out.firstChild);

    // Suggestions / Plan
    if (data.suggestions && data.suggestions.length) {
      suggestBox.appendChild(el("h4", null, data.held_empty ? t("doc_most_needed_title") : t("doc_best_next_title")));
      var ul = el("ul", { className: "doc-suggest-list" });
      data.suggestions.forEach(function (s) {
        var msg = (!data.held_empty && s.unlocks > 0)
          ? t("doc_unlocks_msg", { name: s.name, n: s.unlocks, needed: s.needed_by })
          : t("doc_needed_only_msg", { name: s.name, needed: s.needed_by });
        var li = el("li", null, msg);
        if (s.how_to_get) {
          var det = el("details", { className: "doc-htg" });
          det.appendChild(el("summary", null, t("doc_how_to_get")));
          det.appendChild(el("p", null, s.how_to_get));
          li.appendChild(det);
        }
        ul.appendChild(li);
      });
      suggestBox.appendChild(ul);
    }
    if (data.plan && data.plan.length) {
      suggestBox.appendChild(el("h4", null, t("doc_plan_title")));
      var pl = el("ol", { className: "doc-plan-list" });
      data.plan.forEach(function (step, idx) {
        var txt = step.progress_step
          ? t("doc_plan_progress", { i: idx + 1, name: step.name, needed: step.needed_by })
          : t("doc_plan_step", { i: idx + 1, name: step.name, n: step.newly_ready });
        pl.appendChild(el("li", null, txt));
      });
      suggestBox.appendChild(pl);
    }

    if (data.held_empty) {
      return; // A5: when held is empty, show most-needed list instead of buckets
    }

    // Bucket chips
    var bOrder = ["ready", "ready_listed", "missing_1", "missing_2", "missing_3plus", "check_manually"];
    bOrder.forEach(function (b) {
      var cnt = (data.counts && data.counts[b]) || 0;
      var btn = el("button", {
        type: "button",
        className: "tab-btn" + (currentBucket === b ? " active" : ""),
        "aria-pressed": currentBucket === b ? "true" : "false",
      }, t("doc_bkt_" + b) + " (" + cnt + ")");
      btn.addEventListener("click", function () {
        currentBucket = b;
        currentPage = 1;
        runDocUnlock();
      });
      chips.appendChild(btn);
    });

    // Scheme cards
    if (!data.schemes || !data.schemes.length) {
      out.appendChild(el("p", { className: "section-note" }, t("doc_empty_bucket")));
      return;
    }

    data.schemes.forEach(function (sc) {
      var card = el("div", { className: "card doc-unlock-card" });
      var head = el("div", { className: "card-header" });
      head.appendChild(el("h4", null, sc.name));
      var badges = el("div", { className: "badges" });
      badges.appendChild(el("span", { className: "badge" }, sc.eligibility_status));
      var rLabel = sc.readiness === "ready" ? t("doc_ready_label")
        : sc.readiness === "ready_listed" ? t("doc_ready_listed_label")
        : sc.readiness === "check_manually" ? t("doc_check_manually_label")
        : t("doc_missing_n_label", { n: sc.missing_count });
      badges.appendChild(el("span", { className: "badge doc-rbadge-" + (sc.readiness.indexOf("missing") === 0 ? "missing" : sc.readiness) }, rLabel));
      head.appendChild(badges);
      card.appendChild(head);

      if (sc.missing && sc.missing.length) {
        var mRow = el("div", { className: "criteria-chips" });
        sc.missing.forEach(function (m) {
          var txt = m.any_of ? t("doc_any_one_of", { items: m.options.join(" / ") }) : m.label;
          mRow.appendChild(el("span", { className: "chip doc-missing-chip" }, txt));
        });
        card.appendChild(mRow);
      }
      if (sc.may_be_needed && sc.may_be_needed.length) {
        card.appendChild(el("p", { className: "section-note" }, t("doc_may_be_needed", { items: sc.may_be_needed.join(", ") })));
      }
      if (sc.trivial && sc.trivial.length) {
        card.appendChild(el("p", { className: "section-note" }, t("doc_also_keep_ready", { items: sc.trivial.join(", ") })));
      }
      if (sc.gaps && sc.gaps.length) {
        sc.gaps.forEach(function (g) {
          card.appendChild(el("p", { className: "doc-gap-note" }, t("doc_gap_" + g)));
        });
      }

      // Raw document text with machine translation label + original English toggle
      var hasHi = getLang() === "hi" && sc.translation_status === "ok" && sc.documents_text_hi;
      if (sc.documents_text || sc.documents_text_hi) {
        var det = el("details", { className: "doc-raw-box" });
        det.appendChild(el("summary", null, t("doc_raw_toggle")));
        var pre = el("pre", { className: "pre-text" }, hasHi ? sc.documents_text_hi : sc.documents_text);
        if (hasHi) {
          var mtRow = el("div", { className: "mt-note" });
          mtRow.appendChild(el("span", null, t("doc_mt_label")));
          var tog = el("button", { type: "button", className: "mt-toggle" }, t("doc_mt_orig_toggle"));
          var showingOrig = false;
          tog.addEventListener("click", function () {
            showingOrig = !showingOrig;
            pre.textContent = showingOrig ? sc.documents_text : sc.documents_text_hi;
          });
          mtRow.appendChild(tog);
          det.appendChild(mtRow);
        }
        det.appendChild(pre);
        card.appendChild(det);
      }

      var foot = el("div", { className: "doc-card-foot" });
      if (sc.url) {
        foot.appendChild(el("a", { href: sc.url, target: "_blank", rel: "noopener noreferrer", className: "doc-official-link" }, t("doc_open_official")));
      }
      foot.appendChild(el("span", { className: "section-note" }, t("doc_check_official")));
      card.appendChild(foot);
      out.appendChild(card);
    });

    // Pagination
    var pages = Math.max(1, Math.ceil((data.total_in_bucket || 0) / (data.page_size || 20)));
    if (pages > 1) {
      var pg = el("div", { className: "pagination-bar" });
      var prev = el("button", { type: "button", className: "btn-back", disabled: currentPage <= 1 }, t("doc_prev_page"));
      var next = el("button", { type: "button", className: "btn-forward", disabled: currentPage >= pages }, t("doc_next_page"));
      prev.addEventListener("click", function () { if (currentPage > 1) { currentPage--; runDocUnlock(); } });
      next.addEventListener("click", function () { if (currentPage < pages) { currentPage++; runDocUnlock(); } });
      pg.appendChild(prev);
      pg.appendChild(el("span", { className: "page-info" }, t("doc_page_info", { page: currentPage, pages: pages, total: data.total_in_bucket })));
      pg.appendChild(next);
      out.appendChild(pg);
    }
  }

  function initDocUnlockUI() {
    var openBtn = document.getElementById("openDocUnlockBtn");
    var panel = document.getElementById("docUnlockPanel");
    var checklist = document.getElementById("docUnlockChecklist");
    var clearBtn = document.getElementById("docQuickClearBtn");
    var basicBtn = document.getElementById("docQuickBasicBtn");
    var strongCb = document.getElementById("docStrongOnly");
    if (!openBtn || !panel || !checklist) return;

    function refreshTexts() {
      openBtn.textContent = t("doc_my_docs_btn");
      var title = document.getElementById("docUnlockTitle");
      if (title) title.textContent = t("doc_panel_title");
      var note = document.getElementById("docUnlockNote");
      if (note) note.textContent = t("doc_panel_note");
      if (clearBtn) clearBtn.textContent = t("doc_quick_clear");
      if (basicBtn) basicBtn.textContent = t("doc_quick_basic");
      var sLbl = document.getElementById("docStrongOnlyLabel");
      if (sLbl) sLbl.textContent = t("doc_strong_only");
    }
    refreshTexts();

    openBtn.addEventListener("click", function () {
      var opening = panel.classList.contains("hidden");
      panel.classList.toggle("hidden");
      openBtn.setAttribute("aria-expanded", opening ? "true" : "false");
      if (opening) {
        if (!docMaster) {
          fetch("/api/doc_master")
            .then(function (r) { return r.json(); })
            .then(function (d) {
              docMaster = d.documents || [];
              renderDocChecklist(checklist);
              runDocUnlock();
            });
        } else {
          renderDocChecklist(checklist);
          runDocUnlock();
        }
      }
    });
    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        setHeldDocs([]);
        renderDocChecklist(checklist);
        currentPage = 1;
        runDocUnlock();
      });
    }
    if (basicBtn) {
      basicBtn.addEventListener("click", function () {
        setHeldDocs(["aadhaar", "bank_account"]);
        renderDocChecklist(checklist);
        currentPage = 1;
        runDocUnlock();
      });
    }
    if (strongCb) {
      strongCb.addEventListener("change", function () {
        currentPage = 1;
        runDocUnlock();
      });
    }
  }

  // ==================== PART B: VOICE INPUT UI ====================
  function announce(msg) {
    var live = document.getElementById("voiceLiveRegion");
    if (live) live.textContent = msg;
  }

  function startRecognition() {
    var SR = global.SpeechRecognition || global.webkitSpeechRecognition;
    if (!SR) return;
    var micBtn = document.getElementById("voiceMicBtn");
    var langSel = document.getElementById("voiceLangSelect");
    var box = document.getElementById("voiceTranscript");
    var errEl = document.getElementById("voiceError");
    if (errEl) { errEl.textContent = ""; errEl.classList.add("hidden"); }

    var existing = box ? box.value.trim() : "";
    var finalText = "";
    var lastConf = null;

    var rec = new SR();
    voiceRec = rec;
    rec.lang = langSel ? langSel.value : (getLang() === "hi" ? "hi-IN" : "en-IN");
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    var usingLocal = false;
    if ("processLocally" in rec && !voiceTriedLocal) {
      try { rec.processLocally = true; usingLocal = true; } catch (e) {}
    }

    if (micBtn) {
      micBtn.setAttribute("aria-pressed", "true");
      micBtn.classList.add("listening");
      micBtn.textContent = t("voice_mic_stop");
    }
    announce(t("voice_status_listening"));

    if (voiceAutoStopTimer) clearTimeout(voiceAutoStopTimer);
    voiceAutoStopTimer = setTimeout(function () {
      try { rec.stop(); } catch (e) {}
    }, 25000);

    rec.onresult = function (ev) {
      var interim = "";
      for (var i = ev.resultIndex; i < ev.results.length; i++) {
        var r = ev.results[i];
        var tr = r[0] && r[0].transcript ? r[0].transcript : "";
        if (r.isFinal) {
          finalText += (finalText ? " " : "") + tr.trim();
          if (typeof r[0].confidence === "number" && r[0].confidence > 0) {
            lastConf = r[0].confidence;
          }
        } else {
          interim += tr;
        }
      }
      if (box) {
        var combined = [existing, finalText, interim.trim()].filter(Boolean).join(" ");
        box.value = combined;
      }
    };

    rec.onerror = function (ev) {
      var code = ev && ev.error ? ev.error : "";
      if (code === "language-not-supported" && usingLocal && !voiceTriedLocal) {
        voiceTriedLocal = true;
        try { rec.processLocally = false; } catch (e) {}
        setTimeout(startRecognition, 100);
        return;
      }
      if (code === "aborted") return;
      var msgKey = "voice_err_" + code.replace(/-/g, "_");
      var msg = t(msgKey);
      if (msg === msgKey) msg = t("voice_err_parse");
      if (errEl) { errEl.textContent = msg; errEl.classList.remove("hidden"); }
      announce(msg);
    };

    rec.onend = function () {
      if (voiceAutoStopTimer) { clearTimeout(voiceAutoStopTimer); voiceAutoStopTimer = null; }
      if (micBtn) {
        micBtn.setAttribute("aria-pressed", "false");
        micBtn.classList.remove("listening");
        micBtn.textContent = t("voice_mic_btn");
      }
      voiceRec = null;
      if (finalText && box && box.value.trim()) {
        runVoiceParse(lastConf);
      }
    };

    try { rec.start(); } catch (e) {
      if (errEl) { errEl.textContent = t("voice_err_service_not_allowed"); errEl.classList.remove("hidden"); }
    }
  }

  function runVoiceParse(asrConf) {
    var box = document.getElementById("voiceTranscript");
    var errEl = document.getElementById("voiceError");
    var confirmArea = document.getElementById("voiceConfirmArea");
    if (!box || !confirmArea) return;
    var text = box.value.trim();
    if (!text) return;
    if (errEl) { errEl.textContent = ""; errEl.classList.add("hidden"); }

    fetch("/api/voice_parse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript: text, lang: getLang(), asr_confidence: asrConf || null }),
    })
      .then(function (r) {
        if (!r.ok) throw new Error("parse error");
        return r.json();
      })
      .then(function (data) {
        announce(t("voice_status_understood"));
        renderVoiceConfirm(data);
      })
      .catch(function () {
        if (errEl) { errEl.textContent = t("voice_err_parse"); errEl.classList.remove("hidden"); }
      });
  }

  function renderVoiceConfirm(data) {
    var confirmArea = document.getElementById("voiceConfirmArea");
    while (confirmArea.firstChild) confirmArea.removeChild(confirmArea.firstChild);
    confirmArea.classList.remove("hidden");

    var rows = data.fields || [];
    var diffed = computeVoiceSelectionDiff(rows, getFormFieldValue);
    lastVoiceRows = rows.map(function (r, idx) {
      return Object.assign({}, r, { _diff: diffed[idx], _selectedValue: diffed[idx].value, _checked: diffed[idx].checked });
    });

    var table = el("table", { className: "voice-confirm-table" });
    var thead = el("thead");
    var htr = el("tr");
    ["voice_col_field", "voice_col_value", "voice_col_conf", "voice_col_evidence", "voice_col_use"].forEach(function (k) {
      htr.appendChild(el("th", null, t(k)));
    });
    thead.appendChild(htr);
    table.appendChild(thead);

    var tbody = el("tbody");
    lastVoiceRows.forEach(function (r, idx) {
      var tr = el("tr");
      var fieldLabel = t("field_" + r.field);
      if (fieldLabel === "field_" + r.field) fieldLabel = r.field;
      tr.appendChild(el("td", null, fieldLabel));

      var valTd = el("td");
      if (r.status === "needs_choice" && r.options && r.options.length) {
        r.options.forEach(function (opt, oidx) {
          var lbl = el("label", { className: "voice-radio-opt" });
          var rad = el("input", { type: "radio", name: "voice_choice_" + idx, value: String(opt.value) });
          rad.addEventListener("change", function () {
            r._selectedValue = opt.value;
            r._checked = true;
          });
          lbl.appendChild(rad);
          lbl.appendChild(el("span", null, " " + (opt.label || String(opt.value))));
          valTd.appendChild(lbl);
        });
      } else {
        valTd.appendChild(el("span", null, r.display || String(r.value)));
        if (r._diff.isDifferent) {
          valTd.appendChild(el("div", { className: "voice-diff-warn" }, t("voice_diff_warn", { old: r._diff.currentValue, new: r.display || r.value })));
        }
      }
      if (r.note) valTd.appendChild(el("div", { className: "section-note" }, r.note));
      tr.appendChild(valTd);

      var confBadge = el("span", { className: "badge voice-conf-" + r.confidence }, t("voice_conf_" + r.confidence));
      var confTd = el("td");
      confTd.appendChild(confBadge);
      tr.appendChild(confTd);

      tr.appendChild(el("td", null, r.evidence || ""));

      var useTd = el("td");
      if (r.status === "ok") {
        var cb = el("input", { type: "checkbox", "aria-label": t("voice_col_use") + ": " + fieldLabel });
        cb.checked = !!r._checked;
        cb.addEventListener("change", function () { r._checked = cb.checked; });
        useTd.appendChild(cb);
      }
      tr.appendChild(useTd);
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    confirmArea.appendChild(table);

    if (data.skipped && data.skipped.length) {
      confirmArea.appendChild(el("h4", null, t("voice_skipped_title")));
      var skUl = el("ul", { className: "section-note" });
      data.skipped.forEach(function (s) { skUl.appendChild(el("li", null, s)); });
      confirmArea.appendChild(skUl);
    }
    if (data.missing_required && data.missing_required.length) {
      confirmArea.appendChild(el("h4", null, t("voice_missing_title")));
      var missTxt = data.missing_required.map(function (m) {
        var lbl = t(m.label_key);
        return lbl === m.label_key ? m.label : lbl;
      }).join(", ");
      confirmArea.appendChild(el("p", { className: "section-note" }, missTxt));
    }

    var btns = el("div", { className: "actions" });
    var fillBtn = el("button", { type: "button", className: "btn-primary" }, t("voice_fill_btn"));
    var againBtn = el("button", { type: "button", className: "btn-secondary" }, t("voice_speak_again_btn"));
    var cancelBtn = el("button", { type: "button", className: "btn-back" }, t("voice_cancel_btn"));

    fillBtn.addEventListener("click", function () {
      var sels = lastVoiceRows.map(function (r) {
        return { field: r.field, value: r._selectedValue, checked: !!r._checked };
      });
      applyVoiceSelection(sels, setFormFieldValue);
      var banner = document.getElementById("voiceFilledBanner");
      if (banner) {
        banner.textContent = t("voice_filled_banner");
        banner.classList.remove("hidden");
      }
      confirmArea.classList.add("hidden");
      // Focus first empty required field (never auto-submit)
      var reqIds = ["state", "age", "gender"];
      for (var i = 0; i < reqIds.length; i++) {
        var ctrl = getFormControl(reqIds[i]);
        if (ctrl && !getFormFieldValue(reqIds[i])) {
          ctrl.focus();
          break;
        }
      }
    });
    againBtn.addEventListener("click", function () {
      confirmArea.classList.add("hidden");
      startRecognition();
    });
    cancelBtn.addEventListener("click", function () {
      confirmArea.classList.add("hidden");
    });

    btns.appendChild(fillBtn);
    btns.appendChild(againBtn);
    btns.appendChild(cancelBtn);
    confirmArea.appendChild(btns);
  }

  function initVoiceUI() {
    var title = document.getElementById("voicePanelTitle");
    var micBtn = document.getElementById("voiceMicBtn");
    var langSel = document.getElementById("voiceLangSelect");
    var box = document.getElementById("voiceTranscript");
    var boxLbl = document.getElementById("voiceTranscriptLabel");
    var langLbl = document.getElementById("voiceLangLabel");
    var undBtn = document.getElementById("voiceUnderstandBtn");
    var clrBtn = document.getElementById("voiceClearBtn");
    var noSr = document.getElementById("voiceNoSrNote");
    var noticeBox = document.getElementById("voiceNoticeBox");
    var privAdd = document.getElementById("voicePrivacyAdd");
    if (!title || !box || !undBtn) return;

    function refreshTexts() {
      title.textContent = t("voice_panel_title");
      if (micBtn) micBtn.textContent = voiceRec ? t("voice_mic_stop") : t("voice_mic_btn");
      if (langLbl) langLbl.textContent = t("voice_lang_label");
      if (boxLbl) boxLbl.textContent = t("voice_transcript_label");
      box.setAttribute("placeholder", t("voice_transcript_ph"));
      undBtn.textContent = t("voice_understand_btn");
      if (clrBtn) clrBtn.textContent = t("voice_clear_btn");
      if (noSr) noSr.textContent = t("voice_no_sr");
      if (privAdd) privAdd.textContent = t("voice_privacy_add");
      if (langSel) {
        langSel.options[0].textContent = t("voice_lang_hi");
        langSel.options[1].textContent = t("voice_lang_en");
        langSel.value = getLang() === "hi" ? "hi-IN" : "en-IN";
      }
    }
    refreshTexts();

    var SR = global.SpeechRecognition || global.webkitSpeechRecognition;
    if (!SR) {
      if (micBtn) micBtn.classList.add("hidden");
      if (noSr) noSr.classList.remove("hidden");
    } else if (micBtn) {
      micBtn.addEventListener("click", function () {
        if (voiceRec) {
          try { voiceRec.stop(); } catch (e) {}
          return;
        }
        var accepted = false;
        try { accepted = sessionStorage.getItem("voice_notice_accepted") === "1"; } catch (e) {}
        if (!accepted && noticeBox) {
          while (noticeBox.firstChild) noticeBox.removeChild(noticeBox.firstChild);
          noticeBox.appendChild(el("h4", null, t("voice_notice_title")));
          noticeBox.appendChild(el("p", null, t("voice_notice_body")));
          var act = el("div", { className: "actions" });
          var cont = el("button", { type: "button", className: "btn-primary" }, t("voice_notice_continue"));
          var typeBtn = el("button", { type: "button", className: "btn-secondary" }, t("voice_notice_type"));
          cont.addEventListener("click", function () {
            try { sessionStorage.setItem("voice_notice_accepted", "1"); } catch (e) {}
            noticeBox.classList.add("hidden");
            startRecognition();
          });
          typeBtn.addEventListener("click", function () {
            noticeBox.classList.add("hidden");
            box.focus();
          });
          act.appendChild(cont);
          act.appendChild(typeBtn);
          noticeBox.appendChild(act);
          noticeBox.classList.remove("hidden");
          return;
        }
        startRecognition();
      });
    }

    undBtn.addEventListener("click", function () { runVoiceParse(null); });
    if (clrBtn) {
      clrBtn.addEventListener("click", function () {
        box.value = "";
        var ca = document.getElementById("voiceConfirmArea");
        if (ca) { while (ca.firstChild) ca.removeChild(ca.firstChild); ca.classList.add("hidden"); }
        var banner = document.getElementById("voiceFilledBanner");
        if (banner) banner.classList.add("hidden");
      });
    }
  }

  function initGoalPills() {
    var wrap = document.getElementById("quickGoalPills");
    if (!wrap) return;
    var labelMap = {
      goalAll: "goal_all",
      goalEdu: "goal_edu",
      goalFarm: "goal_farm",
      goalPension: "goal_pension",
      goalWomen: "goal_women",
      goalHealth: "goal_health",
      goalHousing: "goal_housing",
      goalLoan: "goal_loan",
      goalSkill: "goal_skill",
    };
    Object.keys(labelMap).forEach(function (id) {
      var b = document.getElementById(id);
      if (b) b.textContent = t(labelMap[id]);
    });
    var buttons = wrap.querySelectorAll("button[data-goal]");
    buttons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        buttons.forEach(function (x) { x.classList.remove("active"); });
        btn.classList.add("active");
        var search = document.getElementById("resSearch");
        var btype = document.getElementById("resBenefitType");
        var goal = btn.getAttribute("data-goal") || "";
        var bt = btn.getAttribute("data-btype") || "";
        if (btype) {
          btype.value = bt;
          btype.dispatchEvent(new Event("change", { bubbles: true }));
        }
        if (search) {
          search.value = bt ? "" : goal;
          search.dispatchEvent(new Event("input", { bubbles: true }));
        }
      });
    });
  }

  function boot() {
    Promise.all([loadBundle("en"), loadBundle("hi")]).then(function () {
      initVoiceUI();
      initDocUnlockUI();
      initGoalPills();
      if (typeof MutationObserver !== "undefined") {
        var mo = new MutationObserver(function () {
          var vTitle = document.getElementById("voicePanelTitle");
          var dTitle = document.getElementById("docUnlockTitle");
          if (vTitle) vTitle.textContent = t("voice_panel_title");
          var mic = document.getElementById("voiceMicBtn");
          if (mic) mic.textContent = voiceRec ? t("voice_mic_stop") : t("voice_mic_btn");
          var lLbl = document.getElementById("voiceLangLabel");
          if (lLbl) lLbl.textContent = t("voice_lang_label");
          var bLbl = document.getElementById("voiceTranscriptLabel");
          if (bLbl) bLbl.textContent = t("voice_transcript_label");
          var box = document.getElementById("voiceTranscript");
          if (box) box.setAttribute("placeholder", t("voice_transcript_ph"));
          var uBtn = document.getElementById("voiceUnderstandBtn");
          if (uBtn) uBtn.textContent = t("voice_understand_btn");
          var cBtn = document.getElementById("voiceClearBtn");
          if (cBtn) cBtn.textContent = t("voice_clear_btn");
          var openBtn = document.getElementById("openDocUnlockBtn");
          if (openBtn) openBtn.textContent = t("doc_my_docs_btn");
          if (dTitle) dTitle.textContent = t("doc_panel_title");
          var dNote = document.getElementById("docUnlockNote");
          if (dNote) dNote.textContent = t("doc_panel_note");
          var dClr = document.getElementById("docQuickClearBtn");
          if (dClr) dClr.textContent = t("doc_quick_clear");
          var dBas = document.getElementById("docQuickBasicBtn");
          if (dBas) dBas.textContent = t("doc_quick_basic");
          var sLbl = document.getElementById("docStrongOnlyLabel");
          if (sLbl) sLbl.textContent = t("doc_strong_only");
          var cl = document.getElementById("docUnlockChecklist");
          if (cl && docMaster) renderDocChecklist(cl);
          var gMap = { goalAll: "goal_all", goalEdu: "goal_edu", goalFarm: "goal_farm", goalPension: "goal_pension", goalWomen: "goal_women", goalHealth: "goal_health", goalHousing: "goal_housing", goalLoan: "goal_loan", goalSkill: "goal_skill" };
          Object.keys(gMap).forEach(function (id) { var b = document.getElementById(id); if (b) b.textContent = t(gMap[id]); });
          var p = document.getElementById("docUnlockPanel");
          if (p && !p.classList.contains("hidden") && hasSubmittedProfile()) runDocUnlock();
        });
        mo.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})(typeof window !== "undefined" ? window : globalThis);
