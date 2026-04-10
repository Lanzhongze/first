(function () {
  function setGlobalLoading(on) {
    var ov = document.getElementById("ui-loading-overlay");
    if (!ov) return;
    if (on) ov.classList.add("is-on");
    else ov.classList.remove("is-on");
  }

  function isFormEffectivelyEmpty(form) {
    if (!form) return true;
    var els = form.querySelectorAll("input,select,textarea");
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!el || el.disabled) continue;
      var tag = el.tagName ? el.tagName.toLowerCase() : "";
      if (!tag) continue;
      if (tag === "input") {
        var t = (el.getAttribute("type") || "text").toLowerCase();
        if (t === "hidden") continue;
        if (t === "checkbox" || t === "radio") {
          if (el.checked) return false;
          continue;
        }
      }
      // ignore readonly inputs that are just display
      if (el.readOnly && !el.required) continue;
      var v = (el.value == null ? "" : String(el.value)).trim();
      if (v) return false;
    }
    return true;
  }

  function showToast(msg, kind) {
    var layer = document.getElementById("toast-layer");
    if (!layer) {
      layer = document.createElement("div");
      layer.id = "toast-layer";
      layer.className = "toast-layer";
      document.body.appendChild(layer);
    }
    var el = document.createElement("div");
    el.className = "toast-msg toast-animate" + (kind === "error" ? " toast-error" : "");
    el.textContent = msg;
    layer.replaceChildren(el);
    el.addEventListener("animationend", function () { el.remove(); }, { once: true });
  }

  window.showToast = showToast;

  function normalizeLooseDateStr(raw) {
    if (raw == null) return "";
    var s = String(raw).trim();
    if (!s) return "";

    // yyyy-mm-dd
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
    // yyyyMMdd
    if (/^\d{8}$/.test(s)) {
      var y0 = s.slice(0, 4);
      var m0 = s.slice(4, 6);
      var d0 = s.slice(6, 8);
      s = y0 + "-" + m0 + "-" + d0;
      // fallthrough to validation
    } else {
      // yyyy.M.D or yyyy/M/D or yyyy.MM.DD
      var m = s.match(/^(\d{4})[./](\d{1,2})[./](\d{1,2})$/);
      if (!m) return null;
      var y = m[1];
      var mm = String(m[2]).padStart(2, "0");
      var dd = String(m[3]).padStart(2, "0");
      s = y + "-" + mm + "-" + dd;
    }

    // final validation & canonical formatting
    var p = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (!p) return null;
    var year = parseInt(p[1], 10);
    var month = parseInt(p[2], 10);
    var day = parseInt(p[3], 10);
    var dt = new Date(year, month - 1, day);
    if (dt.getFullYear() !== year || dt.getMonth() !== month - 1 || dt.getDate() !== day) {
      return null;
    }
    var yyyy = String(year);
    var m1 = String(month).padStart(2, "0");
    var d1 = String(day).padStart(2, "0");
    return yyyy + "-" + m1 + "-" + d1;
  }

  function normalizeLooseDatesInForm(form) {
    if (!form) return { ok: true };
    var inputs = form.querySelectorAll('input[data-loose-date="true"]');
    if (!inputs || !inputs.length) return { ok: true };
    for (var i = 0; i < inputs.length; i++) {
      var input = inputs[i];
      var norm = normalizeLooseDateStr(input.value);
      if (norm == null) {
        return { ok: false, message: "日期格式不正确，请输入 YYYY-MM-DD / YYYYMMDD / YYYY.M.D 这类格式" };
      }
      input.value = norm;
    }
    return { ok: true };
  }

  /**
   * @param {HTMLFormElement|null} form
   * @param {{ onSuccess?: (j: object, form: HTMLFormElement) => void }} [opts]
   */
  window.ajaxSubmitForm = function (form, opts) {
    if (!form) return;
    opts = opts || {};
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      // HTML5 校验：避免空值/无效值直接提交
      if (typeof form.checkValidity === "function" && !form.checkValidity()) {
        if (typeof form.reportValidity === "function") form.reportValidity();
        showToast("请先完善必填项/修正错误后再提交", "error");
        return;
      }
      // 兜底：防止“整表单全空”提交（常见于误触保存）
      if (isFormEffectivelyEmpty(form)) {
        showToast("表单没有可保存的内容，请先填写后再保存", "error");
        return;
      }
      var norm = normalizeLooseDatesInForm(form);
      if (!norm.ok) {
        var btn0 = form.querySelector('button[type="submit"]');
        if (btn0) btn0.disabled = false;
        showToast(norm.message || "日期格式不正确", "error");
        return;
      }
      var btn = form.querySelector('button[type="submit"]');
      if (btn) btn.disabled = true;
      setGlobalLoading(true);
      fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin"
      })
        .then(function (r) {
          return r.json().then(function (j) {
            return { r: r, j: j };
          });
        })
        .then(function (ref) {
          var r = ref.r;
          var j = ref.j;
          if (btn) btn.disabled = false;
          setGlobalLoading(false);
          if (!r.ok || !j.ok) {
            showToast((j && j.message) || "保存失败", "error");
            return;
          }
          showToast(j.message || "保存成功");
          if (opts.onSuccess) opts.onSuccess(j, form);
        })
        .catch(function () {
          if (btn) btn.disabled = false;
          setGlobalLoading(false);
          showToast("网络错误，请重试", "error");
        });
    });
  };

  // 支持：同一个表单里 data-loose-date="true" 的手动日期输入 + 选择器输入
  function bindLooseDateInputs() {
    // 事件委托：支持动态新增的采购品组
    document.addEventListener(
      "focusout",
      function (e) {
        var input = e.target;
        if (!input || !input.matches || !input.matches('input[data-loose-date="true"]')) return;
        var norm = normalizeLooseDateStr(input.value);
        if (norm == null) {
          showToast("日期格式不正确，请输入 YYYY-MM-DD / YYYYMMDD / YYYY.M.D 这类格式", "error");
          return;
        }
        input.value = norm;
      },
      true
    );
  }

  function bindOpenNativePickerButtons() {
    function placePickerNearTarget(picker, target) {
      var rect = target.getBoundingClientRect();
      picker.style.display = "block";
      picker.style.position = "fixed";
      picker.style.left = rect.left + "px";
      picker.style.top = rect.top + "px";
      picker.style.width = Math.max(rect.width, 140) + "px";
      picker.style.height = rect.height + "px";
      picker.style.opacity = "0";
      picker.style.pointerEvents = "none";
      picker.style.zIndex = "9999";
    }

    function resetPickerStyle(picker) {
      picker.style.display = "none";
      picker.style.position = "";
      picker.style.left = "";
      picker.style.top = "";
      picker.style.width = "";
      picker.style.height = "";
      picker.style.opacity = "";
      picker.style.pointerEvents = "";
      picker.style.zIndex = "";
    }

    // 事件委托：支持动态新增的采购品组
    document.addEventListener("click", function (e) {
      var btn =
        e.target && e.target.closest
          ? e.target.closest("[data-open-picker][data-set-target]")
          : null;
      if (!btn) return;

      var pickerId = btn.getAttribute("data-open-picker");
      var targetId = btn.getAttribute("data-set-target");
      var picker = document.getElementById(pickerId);
      var target = document.getElementById(targetId);
      if (!picker || !target) return;

      placePickerNearTarget(picker, target);

      var cleaned = false;
      var cleanup = function () {
        if (cleaned) return;
        cleaned = true;
        resetPickerStyle(picker);
        picker.removeEventListener("change", onChange);
        picker.removeEventListener("blur", onBlur);
      };

      var onChange = function () {
        if (picker.value) target.value = picker.value;
        cleanup();
      };
      var onBlur = function () {
        cleanup();
      };
      picker.addEventListener("change", onChange);
      picker.addEventListener("blur", onBlur);

      // Chrome/Edge 支持 showPicker（可选）
      if (typeof picker.showPicker === "function") picker.showPicker();
      else picker.focus();

      // 某些浏览器取消选择时不触发 change，兜底清理
      setTimeout(cleanup, 1200);
    });
  }

  // 捕获提交：若 loose 日期无法规范化则阻止提交
  document.addEventListener(
    "submit",
    function (e) {
      var form = e.target;
      if (!form || !form.tagName || form.tagName.toLowerCase() !== "form") return;
      if (!form.querySelector('input[data-loose-date="true"]')) return;
      var norm = normalizeLooseDatesInForm(form);
      if (!norm.ok) {
        e.preventDefault();
        e.stopImmediatePropagation();
        showToast(norm.message || "日期格式不正确", "error");
      }
    },
    true,
  );

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      bindLooseDateInputs();
      bindOpenNativePickerButtons();
    });
  } else {
    bindLooseDateInputs();
    bindOpenNativePickerButtons();
  }
})();
