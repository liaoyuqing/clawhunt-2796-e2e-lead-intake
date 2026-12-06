(function () {
  "use strict";

  var form = document.getElementById("apply-form");
  var consent = document.getElementById("consent");
  var hint = document.getElementById("consent-hint");
  var submitBtn = document.getElementById("submit-btn");
  var errorBox = document.getElementById("form-error");
  var result = document.getElementById("result");
  var resultTitle = document.getElementById("result-title");
  var resultDetail = document.getElementById("result-detail");
  var resultMark = document.getElementById("result-mark");
  var againBtn = document.getElementById("again-btn");
  var chip = document.getElementById("attr-chip");

  var params = new URLSearchParams(window.location.search);
  var utmSource = params.get("utm_source") || "";
  var utmCampaign = params.get("utm_campaign") || "";
  var utmMedium = params.get("utm_medium") || "";

  document.getElementById("utm_source").value = utmSource;
  document.getElementById("utm_campaign").value = utmCampaign;
  document.getElementById("utm_medium").value = utmMedium;
  document.getElementById("landing_path").value = window.location.pathname;

  if (utmSource || utmCampaign) {
    chip.textContent = "来源 " + (utmSource || "-") + " · 活动 " + (utmCampaign || "-");
    chip.hidden = false;
  }

  function syncConsent() {
    var checked = Boolean(consent.checked);
    submitBtn.disabled = !checked;
    hint.classList.toggle("is-hidden", checked);
  }

  consent.addEventListener("change", syncConsent);
  syncConsent();

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  function clearError() {
    errorBox.textContent = "";
    errorBox.hidden = true;
  }

  function money(n) {
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    clearError();

    var seats = Number(document.getElementById("seats_required").value || 0);
    var body = {
      company_name: document.getElementById("company_name").value.trim(),
      contact_name: document.getElementById("contact_name").value.trim(),
      phone: document.getElementById("phone").value.trim(),
      industry: document.getElementById("industry").value,
      seats_required: seats,
      intended_move_in_date: document.getElementById("intended_move_in_date").value,
      consent_privacy: Boolean(consent.checked),
      human_check_token: document.getElementById("human_check_token").value,
      attribution: {
        utm_source: utmSource,
        utm_campaign: utmCampaign,
        utm_medium: utmMedium,
        landing_path: window.location.pathname,
        referrer: document.referrer || null
      }
    };

    submitBtn.disabled = true;
    submitBtn.textContent = "提交中…";

    fetch("/api/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    })
      .then(function (res) {
        return res.json().then(function (data) {
          return { ok: res.ok, status: res.status, data: data };
        });
      })
      .then(function (outcome) {
        if (!outcome.ok) {
          var detail = outcome.data && outcome.data.detail;
          showError((detail && detail.message) || "提交失败，请稍后重试");
          return;
        }
        var due = outcome.data.first_contact_due_at || "";
        var isDuplicate = outcome.data.status === "duplicate";
        resultTitle.textContent =
          outcome.data.message ||
          (isDuplicate ? "我们已经收到您的申请" : "提交成功，预计 24 小时内联系您");
        resultMark.textContent = isDuplicate ? "i" : "✓";
        resultDetail.textContent = isDuplicate
          ? "线索编号 " + outcome.data.lead_id + "，招商顾问会按首次提交时间与您联系。"
          : "线索编号 " + outcome.data.lead_id + "，首次联系截止 " + due + "（UTC）。";
        form.hidden = true;
        result.hidden = false;
      })
      .catch(function () {
        showError("网络异常，请稍后重试");
      })
      .then(function () {
        submitBtn.textContent = "提交申请";
        submitBtn.disabled = !consent.checked;
      });
  });

  againBtn.addEventListener("click", function () {
    result.hidden = true;
    form.hidden = false;
    clearError();
    syncConsent();
  });
})();
