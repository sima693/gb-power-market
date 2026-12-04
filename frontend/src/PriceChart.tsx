import type { AgileSlot } from "./api";
import { londonDateLabel, londonTime } from "./time";

type Day = { date: string; slots: AgileSlot[] };

type Props = {
  days: Day[];
  windowStart?: string;
  windowEnd?: string;
};

function inWindow(slot: AgileSlot, start?: string, end?: string): boolean {
  if (!start || !end) return false;
  return slot.valid_from >= start && slot.valid_from < end;
}

export function PriceChart({ days, windowStart, windowEnd }: Props) {
  const slots = days.flatMap((day) => day.slots);
  if (slots.length === 0) {
    return <p className="empty">No Agile prices stored for these days.</p>;
  }
  const prices = slots.map((slot) => slot.value_inc_vat);
  const min = Math.min(0, ...prices);
  const max = Math.max(0, ...prices);
  const span = Math.max(max - min, 0.5);
  const zero = ((0 - min) / span) * 100;

  return (
    <div className="price-chart">
      {days.map((day) =>
        day.slots.length === 0 ? null : (
          <section key={day.date}>
            <h3>{londonDateLabel(day.date)}</h3>
            <div className="bars" role="img" aria-label={`Agile prices for ${londonDateLabel(day.date)}`}>
              <i className="zero" style={{ bottom: `${zero}%` }} />
              {day.slots.map((slot) => {
                const magnitude = (Math.abs(slot.value_inc_vat) / span) * 100;
                const bottom = slot.value_inc_vat >= 0 ? zero : zero - magnitude;
                const chosen = inWindow(slot, windowStart, windowEnd);
                const negative = slot.value_inc_vat < 0;
                return (
                  <div key={slot.valid_from} className="bar-slot">
                    <div
                      className={["bar", chosen ? "chosen" : "", negative ? "negative" : ""]
                        .filter(Boolean)
                        .join(" ")}
                      style={{ height: `${magnitude}%`, bottom: `${bottom}%` }}
                      title={`${londonTime(slot.valid_from)} ${slot.value_inc_vat.toFixed(2)}p`}
                    />
                  </div>
                );
              })}
            </div>
            <div className="axis">
              <span>{londonTime(day.slots[0].valid_from)}</span>
              <span>{londonTime(day.slots[Math.floor(day.slots.length / 2)].valid_from)}</span>
              <span>{londonTime(day.slots[day.slots.length - 1].valid_to)}</span>
            </div>
          </section>
        ),
      )}
      <p className="note">
        {min.toFixed(1)}p to {max.toFixed(1)}p, drawn from zero. The marked bars are the cheapest window.
      </p>
    </div>
  );
}
