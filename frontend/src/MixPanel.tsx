import type { DemandPeriod, GenerationPeriod } from "./api";
import { EnergyTiles } from "./EnergyTiles";
import { londonTime } from "./time";

const GROUPS = ["Nuclear", "Biomass", "Gas", "Hydro", "Wind", "Other"] as const;

const COLOURS: Record<(typeof GROUPS)[number], string> = {
  Nuclear: "#3d4f73",
  Biomass: "#6e8b74",
  Gas: "#c9843d",
  Hydro: "#4f86a8",
  Wind: "#1f7a4d",
  Other: "#8a8175",
};

function groupOf(fuelType: string): (typeof GROUPS)[number] {
  if (fuelType === "WIND") return "Wind";
  if (fuelType === "CCGT" || fuelType === "OCGT") return "Gas";
  if (fuelType === "NUCLEAR") return "Nuclear";
  if (fuelType === "BIOMASS") return "Biomass";
  if (fuelType === "NPSHYD") return "Hydro";
  return "Other";
}

function grouped(period: GenerationPeriod): Record<(typeof GROUPS)[number], number> {
  const totals = { Nuclear: 0, Biomass: 0, Gas: 0, Hydro: 0, Wind: 0, Other: 0 };
  for (const fuel of period.fuels) {
    if (fuel.kind !== "generation") continue;
    totals[groupOf(fuel.fuel_type)] += fuel.generation_mw;
  }
  return totals;
}

type Props = {
  periods: GenerationPeriod[];
  demand: DemandPeriod[];
};

export function MixPanel({ periods, demand }: Props) {
  if (periods.length === 0) {
    return <p className="empty">No generation stored for today yet.</p>;
  }
  const latest = periods[periods.length - 1];
  const latestDemand = demand[demand.length - 1];
  const stacks = periods.map(grouped);
  const peak = Math.max(...stacks.map((stack) => GROUPS.reduce((sum, name) => sum + stack[name], 0)), 1);
  const fuels = [...latest.fuels].filter((fuel) => fuel.generation_mw !== 0);
  fuels.sort((a, b) => Math.abs(b.generation_mw) - Math.abs(a.generation_mw));
  const flow = latest.net_interconnector_mw;

  return (
    <div className="mix">
      <p className="mix-summary">
        Latest half-hour, {londonTime(latest.start_time)}. Plant output{" "}
        {latest.generation_mw.toLocaleString("en-GB")} MW.
        {latestDemand ? ` National demand ${latestDemand.indo_mw.toLocaleString("en-GB")} MW.` : ""}{" "}
        {flow >= 0 ? "Net import" : "Net export"} {Math.abs(flow).toLocaleString("en-GB")} MW.
      </p>
      <EnergyTiles period={latest} />
      <div className="stack-chart" role="img" aria-label="Generation through the day by fuel group">
        {stacks.map((stack, index) => {
          let cursor = 0;
          const period = periods[index];
          return (
            <div key={period.start_time} className="stack" title={londonTime(period.start_time)}>
              {GROUPS.map((name) => {
                const height = (stack[name] / peak) * 100;
                const bottom = cursor;
                cursor += height;
                if (height <= 0) return null;
                return (
                  <span
                    key={name}
                    style={{ height: `${height}%`, bottom: `${bottom}%`, background: COLOURS[name] }}
                  />
                );
              })}
            </div>
          );
        })}
      </div>
      <ul className="legend">
        {GROUPS.map((name) => (
          <li key={name}>
            <i style={{ background: COLOURS[name] }} />
            {name}
          </li>
        ))}
      </ul>
      <details className="fuel-details">
        <summary>Every source, in MW</summary>
        <ul className="fuel-list">
          {fuels.map((fuel) => (
            <li key={fuel.fuel_type}>
              <span>{fuel.label}</span>
              <span className="mw">{fuel.generation_mw.toLocaleString("en-GB")} MW</span>
            </li>
          ))}
        </ul>
      </details>
      <p className="note">FUELHH has no embedded solar series.</p>
    </div>
  );
}
