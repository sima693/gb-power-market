import { useMemo, useState } from "react";
import { londonDateKey, londonHour, londonTime, londonWeekday } from "./time";

// One continuous timeline from the current half-hour to the last published
// slot. Bars start at zero (negative prices go below the line), bars are
// shaded by level, the chosen window is marked, and "now" is a line.

export type TimelinePoint = { start: string; end: string; value: number };

type Props = {
  points: TimelinePoint[];
  format: (value: number) => string;
  unitLabel: string;
  windowStart?: string;
  windowEnd?: string;
  windowLabel: string;
  ariaLabel: string;
  now?: Date;
};

const HALF_HOUR_MS = 30 * 60 * 1000;
const STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500];

function niceStep(span: number): number {
  const target = span / 4;
  return STEPS.find((step) => step >= target) ?? STEPS[STEPS.length - 1];
}

export function Timeline({ points, format, unitLabel, windowStart, windowEnd, windowLabel, ariaLabel, now }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const current = now ?? new Date();

  const upcoming = useMemo(
    () => points.filter((point) => new Date(point.end).getTime() > current.getTime()),
    [points, current],
  );

  if (upcoming.length === 0) {
    return <p className="empty">Nothing published from now onwards yet.</p>;
  }

  const values = upcoming.map((point) => point.value);
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const step = niceStep(Math.max(high - low, 1));
  const top = Math.ceil(high / step) * step || step;
  const bottom = Math.floor(low / step) * step;
  const span = top - bottom;
  const y = (value: number) => ((value - bottom) / span) * 100;
  const ticks: number[] = [];
  for (let value = bottom; value <= top + 1e-9; value += step) ticks.push(Number(value.toFixed(6)));

  const sorted = [...values].sort((a, b) => a - b);
  const cheapCut = sorted[Math.floor(sorted.length / 3)];
  const dearCut = sorted[Math.floor((sorted.length * 2) / 3)];
  const level = (value: number) => (value <= cheapCut ? "low" : value >= dearCut ? "high" : "mid");
  const inWindow = (point: TimelinePoint) =>
    Boolean(windowStart && windowEnd && point.start >= windowStart && point.start < windowEnd);

  const first = new Date(upcoming[0].start).getTime();
  const nowOffset = Math.min(Math.max((current.getTime() - first) / HALF_HOUR_MS, 0), 1);
  const nowLeft = (nowOffset / upcoming.length) * 100;
  const hovered = hover === null ? null : upcoming[hover];

  return (
    <div className="timeline">
      <div className="tl-frame">
        <div className="tl-scale" aria-hidden="true">
          {ticks.map((tick) => (
            <span key={tick} style={{ bottom: `${y(tick)}%` }}>
              {format(tick)}
            </span>
          ))}
        </div>
        <div
          className="tl-plot"
          role="img"
          aria-label={ariaLabel}
          onMouseLeave={() => setHover(null)}
          onMouseMove={(event) => {
            const box = event.currentTarget.getBoundingClientRect();
            const index = Math.floor(((event.clientX - box.left) / box.width) * upcoming.length);
            setHover(Math.min(Math.max(index, 0), upcoming.length - 1));
          }}
        >
          {ticks.map((tick) => (
            <i key={tick} className={tick === 0 ? "tl-grid tl-zero" : "tl-grid"} style={{ bottom: `${y(tick)}%` }} />
          ))}
          <div className="tl-bars">
            {upcoming.map((point, index) => {
              const dayStart =
                index > 0 && londonDateKey(point.start) !== londonDateKey(upcoming[index - 1].start);
              const base = y(Math.max(Math.min(point.value, 0), bottom));
              const height = Math.abs(y(point.value) - y(0));
              const classes = [
                "tl-bar",
                level(point.value),
                inWindow(point) ? "chosen" : "",
                hover === index ? "hovered" : "",
              ]
                .filter(Boolean)
                .join(" ");
              return (
                <div key={point.start} className={dayStart ? "tl-slot day-start" : "tl-slot"}>
                  {dayStart ? <span className="tl-day">{londonWeekday(point.start)}</span> : null}
                  <div className={classes} style={{ bottom: `${base}%`, height: `${Math.max(height, 0.8)}%` }} />
                </div>
              );
            })}
          </div>
          <div className="tl-now" style={{ left: `${nowLeft}%` }}>
            <span>Now</span>
          </div>
          {hovered ? (
            <div
              className="tl-tip"
              style={{ left: `${(((hover ?? 0) + 0.5) / upcoming.length) * 100}%` }}
            >
              <strong>{format(hovered.value)}</strong>
              <span>
                {londonWeekday(hovered.start)} {londonTime(hovered.start)}–{londonTime(hovered.end)}
              </span>
            </div>
          ) : null}
        </div>
      </div>
      <div className="tl-axis" aria-hidden="true">
        {upcoming.map((point, index) => {
          const hour = londonHour(point.start);
          if (hour % 6 !== 0 || point.start.slice(14, 16) !== "00") return null;
          // Midnight shows the day; 06:00 and 18:00 are hidden on narrow screens.
          const minor = hour === 6 || hour === 18;
          return (
            <span
              key={point.start}
              className={minor ? "minor" : undefined}
              style={{ left: `${(index / upcoming.length) * 100}%` }}
            >
              {hour === 0 ? londonWeekday(point.start) : londonTime(point.start)}
            </span>
          );
        })}
      </div>
      <ul className="tl-key">
        <li>
          <i className="chosen" /> {windowLabel}
        </li>
        <li>
          <i className="low" /> Lowest third
        </li>
        <li>
          <i className="mid" /> Middle third
        </li>
        <li>
          <i className="high" /> Highest third
        </li>
      </ul>
      <p className="note">
        {unitLabel}, from now until {londonWeekday(upcoming[upcoming.length - 1].end)}{" "}
        {londonTime(upcoming[upcoming.length - 1].end)}. Hover over a bar for its exact value.
      </p>
    </div>
  );
}
