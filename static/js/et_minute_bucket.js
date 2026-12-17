export const STRUCTURE_BUCKET_SEC = 60;

const etTimeFormatter = new Intl.DateTimeFormat("en-GB", {
  timeZone: "America/New_York",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

export function formatEtClock(unixSec) {
  return etTimeFormatter.format(new Date(unixSec * 1000));
}

export function getEtMinuteStartTs(slotTs) {
  // America/New_York (EST/EDT) is always an integer-hour offset from UTC,
  // so Unix-minute boundaries align identically across DST transitions.
  return Math.floor(slotTs / STRUCTURE_BUCKET_SEC) * STRUCTURE_BUCKET_SEC;
}

export function areTickListsIdentical(prevList, nextList) {
  if (!Array.isArray(prevList) || !Array.isArray(nextList)) return false;
  if (prevList.length !== nextList.length) return false;
  for (let i = 0; i < prevList.length; i += 1) {
    if (prevList[i] !== nextList[i]) return false;
  }
  return true;
}

export function aggregateToEtMinuteTimeline(
  ticks,
  tier,
  { sessionStatus, baseIntervalSec, nextSlotTs = null }
) {
  if (!Number.isInteger(baseIntervalSec) || baseIntervalSec <= 0) {
    throw new Error(`Invalid baseIntervalSec: ${baseIntervalSec}`);
  }
  if (STRUCTURE_BUCKET_SEC % baseIntervalSec !== 0) {
    throw new Error(
      `STRUCTURE_BUCKET_SEC (${STRUCTURE_BUCKET_SEC}) must be divisible by baseIntervalSec (${baseIntervalSec})`
    );
  }
  if (!Number.isInteger(tier) || tier <= 0) {
    throw new Error(`Invalid tier: ${tier}`);
  }
  if (!Array.isArray(ticks) || ticks.length === 0) {
    return { timelineSlots: [], closedTicks: [] };
  }

  const ordered = [...ticks].sort((a, b) => a.slot_ts - b.slot_ts);
  const byMinute = new Map();
  for (const item of ordered) {
    const minuteStart = getEtMinuteStartTs(item.slot_ts);
    byMinute.set(minuteStart, item);
  }

  const bucketKeys = Array.from(byMinute.keys()).sort((a, b) => a - b);
  const isLiveSession =
    sessionStatus === "LIVE" || sessionStatus === "STALE" || sessionStatus === "CLOSING";
  const backendClosedAlready = tier === STRUCTURE_BUCKET_SEC;

  if (isLiveSession && !backendClosedAlready && bucketKeys.length > 0) {
    const lastMinuteTs = bucketKeys[bucketKeys.length - 1];
    const lastTick = byMinute.get(lastMinuteTs);
    const closingSlotThreshold = lastMinuteTs + STRUCTURE_BUCKET_SEC - baseIntervalSec;
    const isClosed =
      Boolean(lastTick.is_close_final) ||
      lastTick.slot_ts >= closingSlotThreshold ||
      (typeof nextSlotTs === "number" && nextSlotTs >= lastMinuteTs + STRUCTURE_BUCKET_SEC);
    if (!isClosed) {
      bucketKeys.pop();
      byMinute.delete(lastMinuteTs);
    }
  }

  if (bucketKeys.length === 0) {
    return { timelineSlots: [], closedTicks: [] };
  }

  const firstMinuteTs = bucketKeys[0];
  const lastMinuteTs = bucketKeys[bucketKeys.length - 1];
  const timelineSlots = [];
  const closedTicks = [];

  for (
    let minuteTs = firstMinuteTs;
    minuteTs <= lastMinuteTs;
    minuteTs += STRUCTURE_BUCKET_SEC
  ) {
    const tick = byMinute.get(minuteTs) || null;
    if (tick !== null) {
      closedTicks.push(tick);
      timelineSlots.push({ minuteTs, label: tick.et_time, tick });
    } else {
      const gapLabelTs = minuteTs + STRUCTURE_BUCKET_SEC - baseIntervalSec;
      timelineSlots.push({ minuteTs, label: formatEtClock(gapLabelTs), tick: null });
    }
  }

  return { timelineSlots, closedTicks };
}
