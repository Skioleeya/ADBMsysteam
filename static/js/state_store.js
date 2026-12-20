export function createStateStore(config) {
  const {
    initialTier,
    baseIntervalSec,
    defaultAlertBmThreshold,
    defaultAlertNetChangeThreshold,
    alertDebounceSec,
    authEnabled,
  } = config;

  if (!Number.isInteger(initialTier) || initialTier <= 0) {
    throw new Error(`Invalid initialTier: ${initialTier}`);
  }
  if (!Number.isInteger(baseIntervalSec) || baseIntervalSec <= 0) {
    throw new Error(`Invalid baseIntervalSec: ${baseIntervalSec}`);
  }

  const state = {
    mode: "live",
    tier: initialTier,
    baseIntervalSec,
    authEnabled: Boolean(authEnabled),
    bmThreshold: defaultAlertBmThreshold,
    netChangeThreshold: defaultAlertNetChangeThreshold,
    alertDebounceSec,
    soundEnabled: true,
    lastAlertAtMs: 0,
    pendingAudioAlertId: 0,
    archiveDates: [],
    selectedArchiveDate: "",
    tradeDate: null,
    sessionStatus: "IDLE",
    statusReason: null,
    nextSlotTs: null,
    lastLatencyMs: null,
    ticks: [],
    hoverSlotTs: null,
    lastUpdateKind: "init",
    lastTickDelta: null,
  };

  const listeners = new Set();

  function notify(kind = "ui", tickDelta = null) {
    state.lastUpdateKind = kind;
    state.lastTickDelta = tickDelta;
    for (const fn of listeners) {
      fn(state);
    }
  }

  function evaluateLiveAlert(tick) {
    if (state.mode !== "live") return;
    const nowMs = Date.now();
    if (nowMs - state.lastAlertAtMs < state.alertDebounceSec * 1000) return;

    const triggered =
      Math.abs(tick.bm) > state.bmThreshold ||
      (tick.delta_5m !== null &&
        tick.delta_5m !== undefined &&
        Math.abs(tick.delta_5m) > state.netChangeThreshold);
    if (!triggered) return;

    state.lastAlertAtMs = nowMs;
    state.pendingAudioAlertId += 1;
  }

  return {
    getState() {
      return state;
    },
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    setMode(mode) {
      state.mode = mode;
      state.hoverSlotTs = null;
      notify("mode");
    },
    setTier(tier) {
      state.tier = tier;
      state.hoverSlotTs = null;
      notify("tier");
    },
    setBmThreshold(val) {
      if (Number.isFinite(val) && val > 0) {
        state.bmThreshold = val;
        notify("bm_threshold");
      }
    },
    setSoundEnabled(enabled) {
      state.soundEnabled = Boolean(enabled);
      notify("ui");
    },
    setArchiveDates(dates) {
      state.archiveDates = Array.isArray(dates) ? dates : [];
      if (!state.selectedArchiveDate && state.archiveDates.length > 0) {
        state.selectedArchiveDate = state.archiveDates[0];
      }
      notify("ui");
    },
    setSelectedArchiveDate(dateStr) {
      state.selectedArchiveDate = dateStr;
      state.hoverSlotTs = null;
      notify("ui");
    },
    applySnapshot(payload) {
      state.tradeDate = payload.trade_date || null;
      state.sessionStatus = payload.session_status || "IDLE";
      state.statusReason = payload.reason || null;
      state.nextSlotTs = payload.next_slot_ts || null;
      state.lastLatencyMs = payload.last_latency_ms ?? null;
      state.ticks = Array.isArray(payload.ticks) ? payload.ticks.slice() : [];
      state.hoverSlotTs = null;
      notify("snapshot");
    },
    appendOrReplaceTick(tick) {
      const nextTicks = state.ticks.slice();
      const idx = nextTicks.findIndex((item) => item.slot_ts === tick.slot_ts);
      if (idx >= 0) {
        nextTicks[idx] = tick;
      } else {
        nextTicks.push(tick);
        nextTicks.sort((a, b) => a.slot_ts - b.slot_ts);
      }
      state.ticks = nextTicks;
      state.lastLatencyMs = tick.latency_ms ?? state.lastLatencyMs;
      state.nextSlotTs = tick.slot_ts + state.tier;
      evaluateLiveAlert(tick);
      notify("tick", tick);
    },
    applyStatusEvent(payload) {
      state.sessionStatus = payload.session_status || state.sessionStatus;
      state.statusReason = payload.reason || null;
      if (payload.next_slot_ts !== undefined) {
        state.nextSlotTs = payload.next_slot_ts;
      }
      notify("status");
    },
    applyReplayArchive(payload) {
      this.applyReplaySlice(payload.trade_date || null, payload.ticks || []);
    },
    applyReplaySlice(tradeDate, sliceTicks) {
      state.tradeDate = tradeDate || null;
      state.sessionStatus = "REPLAY";
      state.statusReason = null;
      state.nextSlotTs = null;
      state.ticks = Array.isArray(sliceTicks) ? sliceTicks.slice() : [];
      state.lastLatencyMs =
        state.ticks.length > 0 ? state.ticks[state.ticks.length - 1].latency_ms : null;
      state.hoverSlotTs = null;
      notify("replay");
    },
    appendReplayTicks(deltaTicks) {
      if (!Array.isArray(deltaTicks) || deltaTicks.length === 0) return;
      state.sessionStatus = "REPLAY";
      state.statusReason = null;
      state.nextSlotTs = null;
      state.ticks = state.ticks.concat(deltaTicks);
      const tail = deltaTicks[deltaTicks.length - 1];
      state.lastLatencyMs = tail.latency_ms ?? state.lastLatencyMs;
      state.hoverSlotTs = null;
      notify("replay_step", deltaTicks);
    },
    setHoverSlotTs(slotTs) {
      if (state.hoverSlotTs === slotTs) return;
      state.hoverSlotTs = slotTs;
      notify("hover");
    },
  };
}
