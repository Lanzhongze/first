(function () {
  function isEl(x) { return x && x.nodeType === 1; }

  function setGlobalLoading(on) {
    var ov = document.getElementById("ui-loading-overlay");
    if (!ov) return;
    if (on) ov.classList.add("is-on");
    else ov.classList.remove("is-on");
  }

  function addRequiredMarks(root) {
    root = root || document;
    var labels = root.querySelectorAll("label");
    labels.forEach(function (lab) {
      if (!lab || lab.dataset.reqMarked === "1") return;
      var req = lab.querySelector("input[required], select[required], textarea[required]");
      if (!req) return;
      // avoid marking checkboxes/radios groups
      if (req.type === "checkbox" || req.type === "radio") return;

      var star = document.createElement("span");
      star.className = "required-star";
      star.textContent = "*";
      // insert after the first text node/at end of label header
      lab.insertBefore(star, lab.firstChild.nextSibling);
      lab.dataset.reqMarked = "1";
    });
  }

  function ensureInvalidFeedback(ctrl) {
    if (!ctrl || !ctrl.parentElement) return null;
    var p = ctrl.parentElement;
    // if wrapped by input-group, feedback should be after group
    var host = p.classList.contains("input-group") ? p : p;
    var fb = host.querySelector(".invalid-feedback");
    if (!fb) {
      fb = document.createElement("div");
      fb.className = "invalid-feedback";
      fb.textContent = "";
      host.appendChild(fb);
    }
    return fb;
  }

  function bindLiveValidation(root) {
    root = root || document;
    root.addEventListener("input", function (e) {
      var t = e.target;
      if (!isEl(t)) return;
      if (!(t.matches("input,select,textarea"))) return;
      if (t.disabled || t.readOnly) return;
      if (!t.required && !t.classList.contains("js-validate")) return;

      if (t.checkValidity()) {
        t.classList.remove("is-invalid");
      } else {
        t.classList.add("is-invalid");
        var fb = ensureInvalidFeedback(t);
        if (fb) fb.textContent = t.validationMessage || "请输入有效值";
      }
    }, true);

    root.addEventListener("blur", function (e) {
      var t = e.target;
      if (!isEl(t)) return;
      if (!(t.matches("input,select,textarea"))) return;
      if (t.disabled || t.readOnly) return;
      if (!t.required && !t.classList.contains("js-validate")) return;
      if (!t.checkValidity()) {
        t.classList.add("is-invalid");
        var fb = ensureInvalidFeedback(t);
        if (fb) fb.textContent = t.validationMessage || "请输入有效值";
      }
    }, true);
  }

  function formatNumberText(raw) {
    if (raw == null) return null;
    var s = String(raw).trim();
    if (!s || s === "—") return null;
    // allow commas
    var cleaned = s.replace(/,/g, "");
    if (!/^-?\d+(\.\d+)?$/.test(cleaned)) return null;
    var n = Number(cleaned);
    if (!isFinite(n)) return null;
    // keep decimals as-is (up to 6)
    var frac = (cleaned.split(".")[1] || "");
    var maxFrac = Math.min(Math.max(frac.length, 0), 6);
    return new Intl.NumberFormat("zh-CN", { maximumFractionDigits: maxFrac }).format(n);
  }

  function enhanceTables(root) {
    root = root || document;
    // tooltip for clipped long text
    function applyTitleIfClipped(el) {
      if (!el || el.getAttribute("title")) return;
      if (el.scrollWidth > el.clientWidth + 4) {
        var txt = (el.textContent || "").trim();
        if (txt) el.setAttribute("title", txt);
      }
    }

    root.querySelectorAll("table.table").forEach(function (tbl) {
      tbl.querySelectorAll("th,td").forEach(function (cell) {
        applyTitleIfClipped(cell);
      });
    });

    // numeric formatting + right align: td.mono / .js-num / .num
    root.querySelectorAll("td.mono, .js-num, td.num").forEach(function (el) {
      var txt = (el.textContent || "").trim();
      var f = formatNumberText(txt);
      if (f == null) return;
      el.textContent = f;
      el.classList.add("num");
    });
  }

  async function autoSaveForm(form) {
    if (!form || !form.action) return { ok: true, skipped: true };
    try {
      var resp = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      });
      var j = await resp.json().catch(function () { return null; });
      if (!resp.ok || !(j && j.ok)) {
        if (window.showToast) window.showToast((j && j.message) || "自动保存失败", "error");
        return { ok: false };
      }
      if (window.showToast) window.showToast(j.message || "已自动保存");
      return { ok: true };
    } catch (e) {
      if (window.showToast) window.showToast("自动保存失败：网络错误", "error");
      return { ok: false };
    }
  }

  // exposed for page scripts (e.g., acceptance)
  window.__uiAutoSaveForm = autoSaveForm;

  function boot() {
    addRequiredMarks(document);
    bindLiveValidation(document);
    enhanceTables(document);

    // 页面内导航：点击内部链接展示加载遮罩
    document.addEventListener("click", function (e) {
      var a = e.target && e.target.closest ? e.target.closest("a[href]") : null;
      if (!a) return;
      var href = a.getAttribute("href") || "";
      if (!href || href.startsWith("#") || href.startsWith("javascript:")) return;
      if (a.target === "_blank") return;
      // 仅对同源相对链接启用
      if (href.startsWith("http://") || href.startsWith("https://")) return;
      // 让浏览器正常跳转，但先展示遮罩（避免“无响应”）
      setGlobalLoading(true);
      // 若跳转被取消（如 SPA/阻止），兜底关闭
      setTimeout(function () { setGlobalLoading(false); }, 2500);
    }, true);
    window.addEventListener("pageshow", function () { setGlobalLoading(false); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();

