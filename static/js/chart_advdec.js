import { initIncrementalLineChart } from "./chart_line_kernel.js?v=20261220a";

export function initAdvDecChart(containerEl, onHoverSlotTs) {
  return initIncrementalLineChart({
    containerEl,
    onHoverSlotTs,
    seriesConfigs: [
      {
        name: "Adv",
        color: "#f87171",
        width: 2.1,
        extract: (tick) => tick.adv,
      },
      {
        name: "Dec",
        color: "#10b981",
        width: 2.1,
        extract: (tick) => tick.dec,
      },
    ],
  });
}
