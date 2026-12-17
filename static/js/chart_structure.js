import {
  computeAlignedDualZeroBounds,
  computeNiceBounds,
  formatAxisNumber,
} from "./chart_axis_scale.js?v=20261217";
import {
  aggregateToEtMinuteTimeline,
  areTickListsIdentical,
} from "./et_minute_bucket.js?v=20261217";

const GRID_LEFT = 76;
const GRID_RIGHT = 82;
const GRID_TOP = 64;
const GRID_BOTTOM = 38;
const ZOOM_IN_FACTOR = 0.85;
const ZOOM_OUT_FACTOR = 1.18;
const AXIS_FONT_FAMILY = '-apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif';
const buildAxisLabelStyle = (color) => ({
  color,
  fontFamily: AXIS_FONT_FAMILY,
  fontWeight: 600,
  fontSize: 13.5,
  margin: 10,
});

export function initStructureChart(containerEl, onHoverSlotTs) {
  const chart = window.echarts.init(containerEl, null, { renderer: "canvas" });
  chart.group = "us";

  const axisStates = [
    { name: "Count", minSpan: 50, minZoomSpan: 20, autoFit: true, min: null, max: null },
    { name: "Net Breadth", minSpan: 50, minZoomSpan: 20, autoFit: true, min: null, max: null },
  ];
  let autoBounds = [
    { min: -500, max: 500 },
    { min: -500, max: 500 },
  ];
  let axisSlotTsMap = [];
  let hasBaseOption = false;
  let dragState = null;
  let prevClosedTicks = [];
  let lastPosCounts = [];
  let lastNegCounts = [];
  let lastNetSamples = [];
  let legendSelected = {
    "Up 0-3%": false,
    "Up 3-5%": true,
    "Up >5%": true,
    "Down 0-3%": false,
    "Down 3-5%": true,
    "Down >5%": true,
    "Net Breadth": true,
  };

  function buildYAxisPatch() {
    return axisStates.map((st, idx) => {
      const useAuto = st.autoFit || st.min === null || st.max === null;
      const bounds = useAuto ? autoBounds[idx] : st;
      return {
        min: bounds.min,
        max: bounds.max,
        interval: useAuto && bounds.step ? bounds.step : null,
        axisLabel: { formatter: (v) => formatAxisNumber(v) },
      };
    });
  }

  function applyAxisBoundsOption() {
    if (!hasBaseOption) return;
    chart.setOption({ yAxis: buildYAxisPatch() });
  }

  function refreshAutoBounds() {
    if (axisStates[0].autoFit && axisStates[1].autoFit) {
      autoBounds = computeAlignedDualZeroBounds(lastPosCounts, lastNegCounts, lastNetSamples);
    } else {
      const signedCounts = [...lastPosCounts, ...lastNegCounts.map((v) => -v)];
      autoBounds = [
        computeNiceBounds(signedCounts, { minSpan: 50 }),
        computeNiceBounds(lastNetSamples, { minSpan: 50 }),
      ];
    }
    for (let idx = 0; idx < axisStates.length; idx += 1) {
      if (axisStates[idx].autoFit) {
        axisStates[idx].min = autoBounds[idx].min;
        axisStates[idx].max = autoBounds[idx].max;
      }
    }
  }

  function ensureBaseOption() {
    if (hasBaseOption) return;
    chart.setOption({
      animation: false,
      grid: { left: GRID_LEFT, right: GRID_RIGHT, top: GRID_TOP, bottom: GRID_BOTTOM },
      legend: {
        top: 2,
        left: "center",
        itemWidth: 11,
        itemHeight: 8,
        itemGap: 7,
        textStyle: { color: "#f4f4f5", fontSize: 12, fontWeight: 600 },
        selected: legendSelected,
        data: ["Up 0-3%", "Up 3-5%", "Up >5%", "Down 0-3%", "Down 3-5%", "Down >5%", "Net Breadth"],
      },
      tooltip: {
        trigger: "axis",
        transitionDuration: 0,
        backgroundColor: "#0c0c0e",
        borderColor: "#28282d",
        textStyle: { color: "#ffffff", fontSize: 13 },
        formatter(params) {
          if (!Array.isArray(params) || params.length === 0) return "";
          const header = params[0].axisValueLabel || "";
          const lines = params.map((p) => {
            if (p.value === null || p.value === undefined) return `${p.marker} ${p.seriesName}: -`;
            const val = p.seriesName === "Net Breadth" ? Number(p.value) : Math.abs(Number(p.value));
            return `${p.marker} ${p.seriesName}: <b>${val.toLocaleString("en-US")}</b>`;
          });
          return [header, ...lines].join("<br/>");
        },
      },
      xAxis: {
        type: "category",
        data: [],
        axisLine: { lineStyle: { color: "#3f3f46" } },
        axisLabel: { ...buildAxisLabelStyle("#f4f4f5"), hideOverlap: true },
      },
      yAxis: [
        {
          type: "value",
          name: "Count",
          nameGap: 12,
          nameTextStyle: { color: "#f4f4f5", fontSize: 13.5, fontWeight: 700 },
          axisLabel: buildAxisLabelStyle("#f4f4f5"),
          splitLine: { lineStyle: { color: "#222228" } },
        },
        {
          type: "value",
          name: "Net Breadth",
          nameGap: 12,
          nameTextStyle: { color: "#fde047", fontSize: 13.5, fontWeight: 700 },
          axisLabel: buildAxisLabelStyle("#fde047"),
          splitLine: { show: false },
        },
      ],
      series: [
        { name: "Up 0-3%", type: "bar", stack: "breadth", yAxisIndex: 0, barMaxWidth: 12, barCategoryGap: "12%", itemStyle: { color: "#f08080" }, data: [] },
        { name: "Up 3-5%", type: "bar", stack: "breadth", yAxisIndex: 0, barMaxWidth: 12, barCategoryGap: "12%", itemStyle: { color: "#cd5c5c" }, data: [] },
        { name: "Up >5%", type: "bar", stack: "breadth", yAxisIndex: 0, barMaxWidth: 12, barCategoryGap: "12%", itemStyle: { color: "#991b1b" }, data: [] },
        { name: "Down 0-3%", type: "bar", stack: "breadth", yAxisIndex: 0, barMaxWidth: 12, barCategoryGap: "12%", itemStyle: { color: "#32cd32" }, data: [] },
        { name: "Down 3-5%", type: "bar", stack: "breadth", yAxisIndex: 0, barMaxWidth: 12, barCategoryGap: "12%", itemStyle: { color: "#16a34a" }, data: [] },
        { name: "Down >5%", type: "bar", stack: "breadth", yAxisIndex: 0, barMaxWidth: 12, barCategoryGap: "12%", itemStyle: { color: "#065f46" }, data: [] },
        {
          name: "Net Breadth",
          type: "line",
          yAxisIndex: 1,
          z: 10,
          showSymbol: false,
          connectNulls: false,
          lineStyle: { color: "#facc15", width: 2.2 },
          itemStyle: { color: "#facc15" },
          data: [],
        },
      ],
    });
    hasBaseOption = true;
  }

  function resolvePointerZone(clientX, clientY) {
    const rect = containerEl.getBoundingClientRect();
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    const plotBottom = rect.height - GRID_BOTTOM;
    const plotHeight = plotBottom - GRID_TOP;
    if (plotHeight <= 0 || y < GRID_TOP || y > plotBottom || x < 0 || x > rect.width) return null;
    const targetIndices = x < GRID_LEFT ? [0] : x > rect.width - GRID_RIGHT ? [1] : [0, 1];
    const ratioFromBottom = Math.max(0, Math.min(1, (plotBottom - y) / plotHeight));
    return { targetIndices, y, plotHeight, ratioFromBottom };
  }

  function ensureAxisManualRange(idx) {
    const st = axisStates[idx];
    if (st.min === null || st.max === null || st.autoFit) {
      st.min = autoBounds[idx].min;
      st.max = autoBounds[idx].max;
    }
    st.autoFit = false;
  }

  function zoomAxisByFactor(idx, factor, ratioFromBottom) {
    const st = axisStates[idx];
    ensureAxisManualRange(idx);
    const oldSpan = Math.max(st.minZoomSpan, st.max - st.min);
    const anchor = st.min + ratioFromBottom * oldSpan;
    const newSpan = Math.max(st.minZoomSpan, oldSpan * factor);
    const newMin = anchor - ratioFromBottom * newSpan;
    st.min = Number(newMin.toFixed(4));
    st.max = Number((newMin + newSpan).toFixed(4));
  }

  containerEl.addEventListener("wheel", (ev) => {
    if (!hasBaseOption || ev.deltaY === 0) return;
    const zone = resolvePointerZone(ev.clientX, ev.clientY);
    if (!zone) return;
    ev.preventDefault();
    const factor = ev.deltaY < 0 ? ZOOM_IN_FACTOR : ZOOM_OUT_FACTOR;
    for (const idx of zone.targetIndices) zoomAxisByFactor(idx, factor, zone.ratioFromBottom);
    applyAxisBoundsOption();
  }, { passive: false });

  containerEl.addEventListener("mousedown", (ev) => {
    if (!hasBaseOption || ev.button !== 0) return;
    const zone = resolvePointerZone(ev.clientX, ev.clientY);
    if (!zone) return;
    dragState = {
      startY: zone.y,
      plotHeight: zone.plotHeight,
      snapshots: zone.targetIndices.map((idx) => {
        ensureAxisManualRange(idx);
        return { idx, min: axisStates[idx].min, max: axisStates[idx].max };
      }),
    };
  });

  window.addEventListener("mousemove", (ev) => {
    if (!dragState) return;
    const rect = containerEl.getBoundingClientRect();
    const dy = ev.clientY - rect.top - dragState.startY;
    for (const snap of dragState.snapshots) {
      const st = axisStates[snap.idx];
      const span = snap.max - snap.min;
      const newMin = snap.min + (dy / dragState.plotHeight) * span;
      st.min = Number(newMin.toFixed(4));
      st.max = Number((newMin + span).toFixed(4));
    }
    applyAxisBoundsOption();
  });
  window.addEventListener("mouseup", () => { dragState = null; });

  containerEl.addEventListener("dblclick", (ev) => {
    if (!hasBaseOption) return;
    const zone = resolvePointerZone(ev.clientX, ev.clientY);
    if (!zone) return;
    for (const idx of zone.targetIndices) axisStates[idx].autoFit = true;
    refreshAutoBounds();
    applyAxisBoundsOption();
  });

  chart.on("legendselectchanged", (ev) => {
    legendSelected = { ...ev.selected };
    recomputeVisibleCountSamples(prevClosedTicks);
    refreshAutoBounds();
    applyAxisBoundsOption();
  });

  chart.on("updateAxisPointer", (ev) => {
    const axisVal = ev.axesInfo && ev.axesInfo[0] ? ev.axesInfo[0].value : null;
    if (typeof axisVal === "number" && axisSlotTsMap[axisVal] !== undefined) {
      onHoverSlotTs(axisSlotTsMap[axisVal]);
    }
  });
  containerEl.addEventListener("mouseleave", () => onHoverSlotTs(null));

  function recomputeVisibleCountSamples(closedTicks) {
    const pos = [];
    const neg = [];
    for (const d of closedTicks) {
      let upSum = 0;
      let downSum = 0;
      if (legendSelected["Up 0-3%"]) upSum += d.up0_3;
      if (legendSelected["Up 3-5%"]) upSum += d.up3_5;
      if (legendSelected["Up >5%"]) upSum += d.up5;
      if (legendSelected["Down 0-3%"]) downSum += d.down0_3;
      if (legendSelected["Down 3-5%"]) downSum += d.down3_5;
      if (legendSelected["Down >5%"]) downSum += d.down5;
      pos.push(upSum);
      neg.push(downSum);
    }
    lastPosCounts = pos;
    lastNegCounts = neg;
  }

  function resetChart() {
    axisSlotTsMap = [];
    lastPosCounts = [];
    lastNegCounts = [];
    lastNetSamples = [];
    prevClosedTicks = [];
    hasBaseOption = false;
    for (const st of axisStates) { st.autoFit = true; st.min = null; st.max = null; }
    chart.clear();
  }

  function update(ticks, tier, meta) {
    if (!ticks || ticks.length === 0) { resetChart(); return; }
    const { timelineSlots, closedTicks } = aggregateToEtMinuteTimeline(ticks, tier, meta);
    if (closedTicks.length === 0) { resetChart(); return; }
    if (hasBaseOption && areTickListsIdentical(prevClosedTicks, closedTicks)) return;

    ensureBaseOption();
    const categories = [];
    const sUp03 = [];
    const sUp35 = [];
    const sUp5 = [];
    const sDn03 = [];
    const sDn35 = [];
    const sDn5 = [];
    const netLine = [];
    const netSamples = [];
    const nextSlotMap = [];

    for (const slot of timelineSlots) {
      categories.push(slot.label);
      const d = slot.tick;
      if (d) {
        sUp03.push(d.up0_3);
        sUp35.push(d.up3_5);
        sUp5.push(d.up5);
        sDn03.push(-d.down0_3);
        sDn35.push(-d.down3_5);
        sDn5.push(-d.down5);
        netLine.push(d.net);
        netSamples.push(d.net);
        nextSlotMap.push(d.slot_ts);
      } else {
        sUp03.push(null); sUp35.push(null); sUp5.push(null);
        sDn03.push(null); sDn35.push(null); sDn5.push(null);
        netLine.push(null);
        nextSlotMap.push(null);
      }
    }

    const MIN_SLOTS = 30;
    while (categories.length < MIN_SLOTS) {
      categories.push("");
      sUp03.push(null); sUp35.push(null); sUp5.push(null);
      sDn03.push(null); sDn35.push(null); sDn5.push(null);
      netLine.push(null);
      nextSlotMap.push(null);
    }

    prevClosedTicks = closedTicks;
    axisSlotTsMap = nextSlotMap;
    lastNetSamples = netSamples;
    recomputeVisibleCountSamples(closedTicks);
    refreshAutoBounds();

    chart.setOption({
      xAxis: { data: categories },
      yAxis: buildYAxisPatch(),
      series: [
        { data: sUp03 }, { data: sUp35 }, { data: sUp5 },
        { data: sDn03 }, { data: sDn35 }, { data: sDn5 },
        { data: netLine },
      ],
    });
  }

  function resetAndLoad(ticks, tier, meta) {
    resetChart();
    update(ticks, tier, meta);
  }

  function appendTicks(_deltaTicks, tier, meta, allTicks) {
    update(allTicks, tier, meta);
  }

  return { chart, resetAndLoad, appendTicks };
}
