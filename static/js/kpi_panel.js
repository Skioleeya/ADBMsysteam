const fmtInt = (n) => Number(n).toLocaleString("en-US");
const fmtSignedInt = (n) => (n >= 0 ? "+" : "") + Number(n).toLocaleString("en-US");
const fmtPct = (r) => (r >= 0 ? "+" : "") + (Number(r) * 100).toFixed(1) + "%";

let lastPlayedAudioId = 0;
const prevKpiValues = {};

function setCellToneAndFlash(valElId, tone, rawValue) {
  const valEl = document.getElementById(valElId);
  const cell = valEl ? valEl.closest(".kpi-cell") : null;
  if (!cell) return;
  cell.classList.remove("kpi-tone-up", "kpi-tone-down", "kpi-tone-warn");
  if (tone) cell.classList.add(tone);

  const prev = prevKpiValues[valElId];
  prevKpiValues[valElId] = rawValue;
  if (prev !== undefined && prev !== null && prev !== rawValue) {
    cell.classList.add("kpi-cell-changed");
    window.clearTimeout(cell._flashTimer);
    cell._flashTimer = window.setTimeout(() => cell.classList.remove("kpi-cell-changed"), 650);
  }
}

function clearAllCellTones() {
  for (const id of ["kpiRegime", "kpiBm", "kpiDelta5m", "kpiNet", "kpiAdRatio"]) {
    const cell = document.getElementById(id)?.closest(".kpi-cell");
    if (cell) cell.classList.remove("kpi-tone-up", "kpi-tone-down", "kpi-tone-warn", "kpi-cell-changed");
    prevKpiValues[id] = null;
  }
}

function applyPillTone(el, tone) {
  el.classList.remove("pill-ok", "pill-warn", "pill-err", "pill-neutral");
  el.classList.add(tone);
}

function statusPillTone(sessionStatus) {
  if (sessionStatus === "LIVE") return "pill-ok";
  if (sessionStatus === "STALE" || sessionStatus === "WAKING" || sessionStatus === "CLOSING") {
    return "pill-warn";
  }
  if (sessionStatus === "HALTED") return "pill-err";
  return "pill-neutral";
}

function playAlertAudioIfNeeded(state) {
  if (state.soundEnabled && state.pendingAudioAlertId > lastPlayedAudioId) {
    lastPlayedAudioId = state.pendingAudioAlertId;
    const audioEl = document.getElementById("alertAudio");
    if (audioEl) {
      audioEl.currentTime = 0;
      audioEl.play().catch((err) => {
        console.debug("Audio alert skipped (browser autoplay policy):", err.message);
      });
    }
  }
}

export function renderKpiAndStatus(state) {
  const sessionPill = document.getElementById("sessionPill");
  const sessionText = document.getElementById("sessionStatusText");
  const latencyPill = document.getElementById("latencyPill");
  const latencyText = document.getElementById("connStatusText");
  const freshTag = document.getElementById("freshTag");
  const credBtn = document.getElementById("credBtn");

  const statusLabel = state.sessionStatus === "LIVE" ? "LIVE · FRESH" : state.sessionStatus;
  sessionText.textContent = statusLabel;
  applyPillTone(sessionPill, statusPillTone(state.sessionStatus));
  credBtn.classList.toggle("pro-btn-alert", state.sessionStatus === "HALTED");

  if (state.lastLatencyMs !== null && state.lastLatencyMs !== undefined) {
    latencyText.textContent = `200 · ${state.lastLatencyMs}ms`;
    applyPillTone(latencyPill, state.sessionStatus === "HALTED" ? "pill-err" : "pill-ok");
  } else {
    latencyText.textContent = "-- ms";
    applyPillTone(latencyPill, "pill-neutral");
  }

  const datePrefix = state.tradeDate ? `${state.tradeDate} · ` : "";
  const reasonSuffix = state.statusReason ? ` · ${state.statusReason}` : "";
  freshTag.textContent = `${datePrefix}[${state.sessionStatus}] · 档位 ${state.tier}s${reasonSuffix}`;

  playAlertAudioIfNeeded(state);

  const ticks = state.ticks;
  if (!ticks || ticks.length === 0) {
    document.getElementById("clockReadout").textContent = "ET --:--:--";
    document.getElementById("totalSampleText").textContent = "--";
    document.getElementById("kpiRegime").textContent = "--";
    document.getElementById("kpiRegimeSub").textContent = "Ratio --";
    document.getElementById("kpiBm").textContent = "--";
    document.getElementById("kpiBmSub").textContent = "ΔBM --";
    document.getElementById("kpiAdv").textContent = "--";
    document.getElementById("kpiAdvSub").textContent = "Up>5%: --";
    document.getElementById("kpiDec").textContent = "--";
    document.getElementById("kpiDecSub").textContent = "Dn>5%: --";
    document.getElementById("kpiDelta5m").textContent = "--";
    document.getElementById("kpiNet").textContent = "--";
    document.getElementById("kpiUp5").textContent = "--";
    document.getElementById("kpiDown5").textContent = "--";
    document.getElementById("kpiAdRatio").textContent = "--";
    document.getElementById("hoverReadoutMain").textContent = "暂无当日点位数据";
    document.getElementById("bmSubReadout").textContent = "动量指标";
    document.getElementById("adSubReadout").textContent = "涨跌对比";
    clearAllCellTones();
    return;
  }

  let cur = ticks[ticks.length - 1];
  if (state.hoverSlotTs !== null && state.hoverSlotTs !== undefined) {
    const hovered = ticks.find((item) => item.slot_ts === state.hoverSlotTs);
    if (hovered) cur = hovered;
  }

  document.getElementById("clockReadout").textContent = `ET ${cur.et_time}`;
  document.getElementById("totalSampleText").textContent = fmtInt(cur.total);

  const regEl = document.getElementById("kpiRegime");
  regEl.textContent = cur.regime;
  regEl.style.color = cur.regime === "Bull" ? "#f87171" : cur.regime === "Bear" ? "#10b981" : "#facc15";
  const regTone = cur.regime === "Bull" ? "kpi-tone-up" : cur.regime === "Bear" ? "kpi-tone-down" : "kpi-tone-warn";
  setCellToneAndFlash("kpiRegime", regTone, cur.regime);
  document.getElementById("kpiRegimeSub").textContent = `Ratio ${fmtPct(cur.ratio)}`;

  const bmEl = document.getElementById("kpiBm");
  bmEl.textContent = fmtSignedInt(cur.bm);
  bmEl.style.color = cur.bm >= 0 ? "#f87171" : "#10b981";
  setCellToneAndFlash("kpiBm", cur.bm >= 0 ? "kpi-tone-up" : "kpi-tone-down", cur.bm);
  const dbmTxt = cur.delta_bm === null || cur.delta_bm === undefined ? "N/A" : fmtSignedInt(cur.delta_bm);
  document.getElementById("kpiBmSub").textContent = `ΔBM ${dbmTxt}`;

  document.getElementById("kpiAdv").textContent = fmtInt(cur.adv);
  document.getElementById("kpiAdvSub").textContent = `Up>5%: ${fmtInt(cur.up5)}`;
  document.getElementById("kpiDec").textContent = fmtInt(cur.dec);
  document.getElementById("kpiDecSub").textContent = `Dn>5%: ${fmtInt(cur.down5)}`;

  const d5El = document.getElementById("kpiDelta5m");
  if (cur.delta_5m === null || cur.delta_5m === undefined) {
    d5El.textContent = "N/A";
    d5El.style.color = "#e4e4e7";
    setCellToneAndFlash("kpiDelta5m", null, null);
  } else {
    d5El.textContent = fmtSignedInt(cur.delta_5m);
    d5El.style.color = cur.delta_5m >= 0 ? "#f87171" : "#10b981";
    setCellToneAndFlash("kpiDelta5m", cur.delta_5m >= 0 ? "kpi-tone-up" : "kpi-tone-down", cur.delta_5m);
  }

  const netEl = document.getElementById("kpiNet");
  netEl.textContent = fmtSignedInt(cur.net);
  netEl.style.color = cur.net >= 0 ? "#f87171" : "#10b981";
  setCellToneAndFlash("kpiNet", cur.net >= 0 ? "kpi-tone-up" : "kpi-tone-down", cur.net);

  document.getElementById("kpiUp5").textContent = fmtInt(cur.up5);
  document.getElementById("kpiDown5").textContent = fmtInt(cur.down5);

  const adEl = document.getElementById("kpiAdRatio");
  adEl.textContent = cur.ad_ratio === null || cur.ad_ratio === undefined ? "N/A" : cur.ad_ratio.toFixed(2);
  setCellToneAndFlash("kpiAdRatio", cur.ad_ratio !== null && cur.ad_ratio >= 1 ? "kpi-tone-up" : "kpi-tone-down", cur.ad_ratio);

  document.getElementById("hoverReadoutMain").textContent =
    `${cur.et_time} | Net ${fmtSignedInt(cur.net)} | Ratio ${fmtPct(cur.ratio)} | BM ${fmtSignedInt(cur.bm)}`;
  document.getElementById("bmSubReadout").textContent =
    `BM ${fmtSignedInt(cur.bm)} (ΔBM ${dbmTxt}) | 阈值 ±${state.bmThreshold}`;
  document.getElementById("adSubReadout").textContent =
    `Adv ${fmtInt(cur.adv)} vs Dec ${fmtInt(cur.dec)} (${cur.units_captured}/${state.tier / state.baseIntervalSec}u)`;
}

export function renderCountdown(state) {
  const el = document.getElementById("nextPollText");
  if (state.mode !== "live") {
    el.textContent = `回测归档: ${state.selectedArchiveDate || "--"}`;
    return;
  }
  if (!state.nextSlotTs || (state.sessionStatus !== "LIVE" && state.sessionStatus !== "STALE" && state.sessionStatus !== "CLOSING")) {
    el.textContent = `会话状态: ${state.sessionStatus}`;
    return;
  }
  const nowSec = Math.floor(Date.now() / 1000);
  const remain = Math.max(0, state.nextSlotTs - nowSec);
  el.textContent = `下次时隙: ${remain}s`;
}
