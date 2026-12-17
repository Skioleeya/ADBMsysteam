const AUTO_PAD_RATIO = 0.12;
const TARGET_TICKS = 6;
const NICE_FACTORS = [1, 2, 2.5, 3, 4, 5, 8, 10];

function pickNiceStep(rawStep) {
  if (rawStep <= 0) return 1;
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const norm = rawStep / mag;
  const found = NICE_FACTORS.find((f) => f >= norm - 1e-9) || 10;
  return Number((found * mag).toFixed(6));
}

export function computeNiceBounds(values, { floorMin = null, minSpan = 10 }) {
  if (!values || values.length === 0) {
    return floorMin !== null
      ? { min: floorMin, max: floorMin + minSpan, step: undefined }
      : { min: -minSpan, max: minSpan, step: undefined };
  }
  const rawMin = Math.min(...values);
  const rawMax = Math.max(...values);
  const rawSpan = Math.max(minSpan, rawMax - rawMin);
  const pad = rawSpan * AUTO_PAD_RATIO;

  let targetMin = rawMin - pad;
  const targetMax = rawMax + pad;
  if (floorMin !== null) targetMin = Math.max(floorMin, targetMin);

  const step = pickNiceStep(Math.max(minSpan, targetMax - targetMin) / TARGET_TICKS);
  let niceMin = Number((Math.floor(targetMin / step) * step).toFixed(6));
  const niceMax = Number((Math.ceil(targetMax / step) * step).toFixed(6));
  if (floorMin !== null) niceMin = Math.max(floorMin, niceMin);
  return {
    min: niceMin,
    max: niceMax <= niceMin ? Number((niceMin + step).toFixed(6)) : niceMax,
    step: undefined,
  };
}

// Align Count = 0 (left axis) and Net Breadth = 0 (right axis) on the exact same horizontal gridline
export function computeAlignedDualZeroBounds(posCounts, negCounts, netValues) {
  const maxPos = posCounts.length ? Math.max(50, ...posCounts) : 100;
  const maxNeg = negCounts.length ? Math.max(50, ...negCounts) : 100;
  const countSym = Math.max(maxPos, maxNeg) * (1 + AUTO_PAD_RATIO);
  const stepL = pickNiceStep((2 * countSym) / TARGET_TICKS);
  const halfSteps = Math.max(2, Math.ceil(countSym / stepL));

  const maxNetAbs = netValues.length
    ? Math.max(50, ...netValues.map((v) => Math.abs(v))) * (1 + AUTO_PAD_RATIO)
    : 100;
  const stepR = pickNiceStep((2 * maxNetAbs) / (2 * halfSteps));
  const finalStepR = Math.max(stepR, Math.ceil(maxNetAbs / halfSteps));
  const niceStepR = pickNiceStep(finalStepR);

  return [
    { min: -halfSteps * stepL, max: halfSteps * stepL, step: stepL },
    { min: -halfSteps * niceStepR, max: halfSteps * niceStepR, step: niceStepR },
  ];
}

export function formatAxisNumber(val) {
  const rounded = Math.round(Number(val));
  return rounded.toLocaleString("en-US");
}
