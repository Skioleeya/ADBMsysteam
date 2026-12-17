import { postCredentialsUpdate, postLogout } from "./rest_client.js?v=20261217";

export function bindAdminControls(store) {
  const modal = document.getElementById("credModal");
  const openBtn = document.getElementById("credBtn");
  const closeBtn = document.getElementById("credCloseBtn");
  const submitBtn = document.getElementById("credSubmitBtn");
  const cookieInput = document.getElementById("credCookieInput");
  const authInput = document.getElementById("credAuthInput");
  const extraInput = document.getElementById("credExtraInput");
  const replaceChk = document.getElementById("credReplaceChk");
  const feedbackEl = document.getElementById("credFeedback");
  const logoutBtn = document.getElementById("logoutBtn");

  if (store.getState().authEnabled && logoutBtn) {
    logoutBtn.classList.remove("hidden");
    logoutBtn.addEventListener("click", () => { postLogout(); });
  }

  openBtn.addEventListener("click", () => {
    feedbackEl.textContent = "";
    feedbackEl.className = "muted mono";
    modal.classList.remove("hidden");
  });

  closeBtn.addEventListener("click", () => {
    modal.classList.add("hidden");
  });

  modal.addEventListener("click", (ev) => {
    if (ev.target === modal) modal.classList.add("hidden");
  });

  submitBtn.addEventListener("click", async () => {
    feedbackEl.textContent = "正在验证新凭证并探针检测...";
    feedbackEl.className = "color-warn mono";
    submitBtn.disabled = true;

    try {
      const headers = {};
      if (cookieInput.value.trim()) headers.cookie = cookieInput.value.trim();
      if (authInput.value.trim()) headers.authorization = authInput.value.trim();

      const extraText = extraInput.value.trim();
      if (extraText) {
        let parsedExtra;
        try {
          parsedExtra = JSON.parse(extraText);
        } catch (err) {
          throw new Error(`额外请求头 JSON 格式错误: ${err.message}`);
        }
        if (!parsedExtra || typeof parsedExtra !== "object" || Array.isArray(parsedExtra)) {
          throw new Error("额外请求头必须为 JSON 对象");
        }
        for (const [k, v] of Object.entries(parsedExtra)) {
          if (typeof v !== "string") throw new Error(`请求头 ${k} 的值必须为字符串`);
          if (v.trim()) headers[k] = v.trim();
        }
      }

      if (Object.keys(headers).length === 0) {
        throw new Error("请至少填写一项凭证字段");
      }

      const res = await postCredentialsUpdate(headers, replaceChk.checked);
      const st = res.health ? res.health.session_status : "OK";
      feedbackEl.textContent = `热更新成功！当前状态: ${st}`;
      feedbackEl.className = "color-down mono";
      cookieInput.value = "";
      authInput.value = "";
      extraInput.value = "";
      setTimeout(() => { modal.classList.add("hidden"); }, 900);
    } catch (err) {
      feedbackEl.textContent = `更新失败: ${err.message}`;
      feedbackEl.className = "color-up mono";
    } finally {
      submitBtn.disabled = false;
    }
  });
}
