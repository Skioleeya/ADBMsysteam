import { initIncrementalLineChart } from "./chart_line_kernel.js?v=20261220a";

function buildBmMarkLines(meta) {
  const bmThreshold = meta ? meta.bmThreshold : null;
  const markLines = [{ yAxis: 0, lineStyle: { color: "#52525b", type: "dashed" } }];
  if (Number.isFinite(bmThreshold) && bmThreshold > 0) {
    markLines.push({
      yAxis: bmThreshold,
      lineStyle: { color: "rgba(248,113,113,0.4)", type: "dotted" },
    });
    markLines.push({
      yAxis: -bmThreshold,
      lineStyle: { color: "rgba(16,185,129,0.4)", type: "dotted" },
    });
  }
  return markLines;
}

export function initBmChart(containerEl, onHoverSlotTs) {
  return initIncrementalLineChart({
    containerEl,
    onHoverSlotTs,
    buildMarkLines: buildBmMarkLines,
    seriesConfigs: [
      {
        name: "BM",
        color: "#ffa15a",
        width: 2.2,
        extract: (tick) => tick.bm,
      },
    ],
  });
}
