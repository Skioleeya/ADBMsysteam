import { createStateStore } from "./state_store.js?v=20261220a";
import { fetchArchiveDates, fetchArchivedDay, fetchAuthStatus, fetchHealthInfo } from "./rest_client.js?v=20261220a";
import { createStreamClient } from "./stream_client.js?v=20261220a";
import { renderCountdown, renderKpiAndStatus } from "./kpi_panel.js?v=20261220a";
import { initStructureChart } from "./chart_structure.js?v=20261220a";
import { initBmChart } from "./chart_bm.js?v=20261220a";
import { initAdvDecChart } from "./chart_advdec.js?v=20261220a";
import { bindAdminControls } from "./admin_modal.js?v=20261220a";
import { createArchiveCalendar } from "./archive_calendar.js?v=20261220a";
import { createReplayPlayer } from "./replay_player.js?v=20261220a";
import { STRUCTURE_BUCKET_SEC } from "./et_minute_bucket.js?v=20261220a";

async function bootstrap() {
  const authStatus = await fetchAuthStatus();
  const health = await fetchHealthInfo();
  if (!Number.isInteger(health.default_tier) || !Number.isInteger(health.base_interval_sec)) {
    throw new Error("健康接口缺少有效的 default_tier 或 base_interval_sec");
  }

  const initialTier = health.default_tier;
  document.querySelectorAll(".tier-btn").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.tier) === initialTier);
  });

  const store = createStateStore({
    initialTier,
    baseIntervalSec: health.base_interval_sec,
    defaultAlertBmThreshold: health.default_alert_bm_threshold,
    defaultAlertNetChangeThreshold: health.default_alert_net_change_threshold,
    alertDebounceSec: health.alert_debounce_sec,
    authEnabled: authStatus.auth_enabled,
  });

  const bmThresholdInput = document.getElementById("bmThresholdInput");
  bmThresholdInput.value = String(health.default_alert_bm_threshold);
  const soundToggleBtn = document.getElementById("soundToggleBtn");

  const stream = createStreamClient(store);
  bindAdminControls(store);

  const structureEl = document.getElementById("structureChartContainer");
  const bmEl = document.getElementById("bmChartContainer");
  const advDecEl = document.getElementById("advDecChartContainer");

  const onChartHover = (slotTs) => store.setHoverSlotTs(slotTs);
  const structureView = initStructureChart(structureEl, onChartHover);
  const bmView = initBmChart(bmEl, onChartHover);
  const advDecView = initAdvDecChart(advDecEl, onChartHover);

  const syncChartGroupLink = (tier) => {
    structureView.chart.group = tier === STRUCTURE_BUCKET_SEC ? "us" : "us_structure";
    bmView.chart.group = "us";
    advDecView.chart.group = "us";
    window.echarts.connect("us");
  };
  syncChartGroupLink(initialTier);

  const chartViews = [
    { el: structureEl, chart: structureView.chart },
    { el: bmEl, chart: bmView.chart },
    { el: advDecEl, chart: advDecView.chart },
  ];
  let resizeRafId = 0;

  const syncAllChartSizes = () => {
    let anyResized = false;
    for (const { el, chart } of chartViews) {
      const w = el.clientWidth;
      const h = el.clientHeight;
      if (w > 0 && h > 0 && (chart.getWidth() !== w || chart.getHeight() !== h)) {
        chart.resize();
        anyResized = true;
      }
    }
    return anyResized;
  };

  const scheduleChartResize = () => {
    if (resizeRafId) window.cancelAnimationFrame(resizeRafId);
    resizeRafId = window.requestAnimationFrame(() => {
      resizeRafId = 0;
      if (syncAllChartSizes()) {
        resizeRafId = window.requestAnimationFrame(() => {
          resizeRafId = 0;
          syncAllChartSizes();
        });
      }
    });
  };

  if (typeof window.ResizeObserver === "function") {
    const observer = new window.ResizeObserver(() => scheduleChartResize());
    for (const { el } of chartViews) observer.observe(el);
  }
  window.addEventListener("resize", scheduleChartResize);

  let lastRenderedTier = null;
  let hasInitialRender = false;
  let isHoverFrozen = false;
  let pendingDeltaTicks = [];

  function buildMeta(state) {
    return {
      sessionStatus: state.sessionStatus,
      baseIntervalSec: state.baseIntervalSec,
      nextSlotTs: state.nextSlotTs,
      bmThreshold: state.bmThreshold,
    };
  }

  function syncFreezeDataset() {
    document.body.dataset.hoverFrozen = isHoverFrozen ? "true" : "false";
    document.body.dataset.pendingDeltas = String(pendingDeltaTicks.length);
  }

  function flushPendingDeltas() {
    if (pendingDeltaTicks.length === 0) {
      syncFreezeDataset();
      return;
    }
    const batch = pendingDeltaTicks.splice(0, pendingDeltaTicks.length);
    syncFreezeDataset();
    const state = store.getState();
    const meta = buildMeta(state);
    bmView.appendTicks(batch, state.tier, meta, state.ticks);
    advDecView.appendTicks(batch, state.tier, meta, state.ticks);
    structureView.appendTicks(batch, state.tier, meta, state.ticks);
  }

  for (const el of [structureEl, bmEl, advDecEl]) {
    el.addEventListener("mouseenter", () => {
      isHoverFrozen = true;
      syncFreezeDataset();
    });
    el.addEventListener("mouseleave", () => {
      isHoverFrozen = false;
      flushPendingDeltas();
    });
  }
  window.addEventListener("blur", () => {
    if (!isHoverFrozen) return;
    isHoverFrozen = false;
    flushPendingDeltas();
  });
  syncFreezeDataset();

  store.subscribe((state) => {
    renderKpiAndStatus(state);
    renderCountdown(state);

    const tierChanged = state.tier !== lastRenderedTier;
    if (tierChanged) {
      syncChartGroupLink(state.tier);
      for (const { chart } of chartViews) {
        chart.dispatchAction({ type: "hideTip" });
      }
    }

    const meta = buildMeta(state);
    const kind = state.lastUpdateKind;

    if (kind === "bm_threshold") {
      bmView.updateMeta(meta);
      return;
    }

    const needsFullReset =
      !hasInitialRender ||
      tierChanged ||
      kind === "snapshot" ||
      kind === "replay" ||
      (kind === "status" && state.ticks.length === 0);

    if (needsFullReset) {
      pendingDeltaTicks = [];
      syncFreezeDataset();
      syncAllChartSizes();
      bmView.resetAndLoad(state.ticks, state.tier, meta);
      advDecView.resetAndLoad(state.ticks, state.tier, meta);
      structureView.resetAndLoad(state.ticks, state.tier, meta);
      hasInitialRender = true;
      lastRenderedTier = state.tier;
      return;
    }

    if (kind === "tick" && state.lastTickDelta) {
      if (isHoverFrozen) {
        pendingDeltaTicks.push(state.lastTickDelta);
        syncFreezeDataset();
        return;
      }
      syncAllChartSizes();
      const batch = [state.lastTickDelta];
      bmView.appendTicks(batch, state.tier, meta, state.ticks);
      advDecView.appendTicks(batch, state.tier, meta, state.ticks);
      structureView.appendTicks(batch, state.tier, meta, state.ticks);
      lastRenderedTier = state.tier;
      return;
    }

    if (kind === "replay_step" && Array.isArray(state.lastTickDelta) && state.lastTickDelta.length > 0) {
      syncAllChartSizes();
      const batch = state.lastTickDelta;
      bmView.appendTicks(batch, state.tier, meta, state.ticks);
      advDecView.appendTicks(batch, state.tier, meta, state.ticks);
      structureView.appendTicks(batch, state.tier, meta, state.ticks);
      lastRenderedTier = state.tier;
      return;
    }

    if (kind === "status" && state.ticks.length > 0) {
      structureView.appendTicks([], state.tier, meta, state.ticks);
    }
  });

  const reconnectBtn = document.getElementById("reconnectBtn");
  let lastLoadedReplayDate = null;
  const replayPlayer = createReplayPlayer({
    barEl: document.getElementById("replayControlBar"),
    playBtn: document.getElementById("replayPlayBtn"),
    stepBtn: document.getElementById("replayStepBtn"),
    restartBtn: document.getElementById("replayRestartBtn"),
    fullBtn: document.getElementById("replayFullBtn"),
    scrubberEl: document.getElementById("replayScrubber"),
    cursorTextEl: document.getElementById("replayCursorText"),
    speedBtns: Array.from(document.querySelectorAll(".speed-btn")),
    onSlice: (tradeDate, sliceTicks) => store.applyReplaySlice(tradeDate, sliceTicks),
    onAppend: (deltaTicks) => store.appendReplayTicks(deltaTicks),
  });

  const archiveCalendar = createArchiveCalendar({
    triggerBtn: document.getElementById("archiveDateBtn"),
    labelEl: document.getElementById("archiveDateLabel"),
    popoverEl: document.getElementById("archiveCalendarPopover"),
    onSelectDate: async (dateStr) => {
      store.setSelectedArchiveDate(dateStr);
      if (store.getState().mode === "replay") {
        await loadCurrentReplay();
      }
    },
  });

  function syncCalendarControl() {
    const st = store.getState();
    archiveCalendar.setState({
      dates: st.archiveDates,
      selectedDate: st.selectedArchiveDate,
      enabled: st.mode === "replay",
    });
  }

  async function refreshArchiveDropdown() {
    const dates = await fetchArchiveDates();
    store.setArchiveDates(dates);
    syncCalendarControl();
  }

  async function loadCurrentReplay() {
    const st = store.getState();
    replayPlayer.setActive(true);
    if (!st.selectedArchiveDate) {
      lastLoadedReplayDate = null;
      replayPlayer.loadArchive(null, []);
      return;
    }
    const preserve = st.selectedArchiveDate === lastLoadedReplayDate && !replayPlayer.isAtEnd();
    const prevSlotTs = preserve ? replayPlayer.currentSlotTs() : null;
    const payload = await fetchArchivedDay(st.selectedArchiveDate, st.tier);
    const loadedDate = payload.trade_date || st.selectedArchiveDate;
    lastLoadedReplayDate = loadedDate;
    replayPlayer.loadArchive(loadedDate, payload.ticks || [], {
      targetSlotTs: prevSlotTs,
      preservePosition: preserve,
    });
  }

  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const mode = btn.dataset.mode;
      document.querySelectorAll(".mode-btn").forEach((b) => b.classList.toggle("active", b === btn));
      store.setMode(mode);
      if (mode === "live") {
        replayPlayer.setActive(false);
        lastLoadedReplayDate = null;
        syncCalendarControl();
        reconnectBtn.disabled = false;
        stream.connect(store.getState().tier);
      } else {
        stream.disconnect();
        reconnectBtn.disabled = true;
        replayPlayer.setActive(true);
        await refreshArchiveDropdown();
        await loadCurrentReplay();
      }
    });
  });

  document.querySelectorAll(".tier-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const tier = Number(btn.dataset.tier);
      document.querySelectorAll(".tier-btn").forEach((b) => b.classList.toggle("active", b === btn));
      store.setTier(tier);
      if (store.getState().mode === "live") {
        stream.connect(tier);
      } else {
        await loadCurrentReplay();
      }
    });
  });

  bmThresholdInput.addEventListener("change", () => {
    const parsed = Number(bmThresholdInput.value);
    store.setBmThreshold(parsed);
  });

  soundToggleBtn.addEventListener("click", () => {
    const next = !store.getState().soundEnabled;
    store.setSoundEnabled(next);
    soundToggleBtn.textContent = next ? "🔊 告警音开" : "🔇 告警音关";
  });

  reconnectBtn.addEventListener("click", () => {
    if (store.getState().mode === "live") {
      stream.connect(store.getState().tier);
    }
  });

  setInterval(() => renderCountdown(store.getState()), 1000);

  await refreshArchiveDropdown();
  stream.connect(initialTier);
}

bootstrap().catch((err) => {
  const tag = document.getElementById("freshTag");
  if (tag) tag.textContent = `前端启动异常: ${err.message}`;
});
