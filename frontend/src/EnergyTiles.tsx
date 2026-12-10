import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import type { GenerationPeriod } from "./api";
import { CHEAP, FUEL } from "./colours";

// Each icon moves at a speed taken from the latest half-hour, so the motion
// carries the data: more wind spins the turbine faster, a bigger
// interconnector flow moves the arrow faster, and the arrow points the way
// power is flowing. Motion pauses off-screen and for reduced-motion users.

type Tile = {
  key: string;
  label: string;
  value: string;
  detail: string;
  share?: number;
  colour: string;
  icon: ReactNode;
};

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));
const mw = (value: number) => `${Math.round(Math.abs(value)).toLocaleString("en-GB")} MW`;

function seconds(value: number | null): CSSProperties | undefined {
  return value === null ? { animation: "none" } : { animationDuration: `${value.toFixed(2)}s` };
}

function Turbine({ period }: { period: number | null }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <path d="M16 13 L15 30 H17 Z" fill="currentColor" />
      <g className="spin" style={{ ...seconds(period), transformOrigin: "16px 12px" }}>
        <path d="M16 12 C14 8 14.6 4 16 1.5 C17.4 4 18 8 16 12 Z" fill="currentColor" />
        <path d="M16 12 C14 8 14.6 4 16 1.5 C17.4 4 18 8 16 12 Z" fill="currentColor" transform="rotate(120 16 12)" />
        <path d="M16 12 C14 8 14.6 4 16 1.5 C17.4 4 18 8 16 12 Z" fill="currentColor" transform="rotate(240 16 12)" />
      </g>
      <circle cx="16" cy="12" r="1.6" fill="currentColor" />
    </svg>
  );
}

function Flame({ period }: { period: number | null }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <g className="flicker" style={{ ...seconds(period), transformOrigin: "16px 29px" }}>
        <path d="M16 3 C21 10 25 14 25 20 A9 9 0 0 1 7 20 C7 15 10 12 12 9 C12.5 13 14 15 16 15 C15 11 15 7 16 3 Z" fill="currentColor" />
      </g>
    </svg>
  );
}

function Atom({ period }: { period: number | null }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <g className="spin" style={{ ...seconds(period), transformOrigin: "16px 16px" }} fill="none" stroke="currentColor" strokeWidth="1.6">
        <ellipse cx="16" cy="16" rx="12" ry="4.5" />
        <ellipse cx="16" cy="16" rx="12" ry="4.5" transform="rotate(60 16 16)" />
        <ellipse cx="16" cy="16" rx="12" ry="4.5" transform="rotate(120 16 16)" />
      </g>
      <circle cx="16" cy="16" r="2.4" fill="currentColor" />
    </svg>
  );
}

function Leaf({ period }: { period: number | null }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <g className="sway" style={{ ...seconds(period), transformOrigin: "9px 27px" }}>
        <path d="M9 27 C7 16 13 6 27 5 C27 18 20 26 9 27 Z" fill="currentColor" />
        <path d="M9 27 C14 20 18 14 23 9" stroke="var(--tile-bg)" strokeWidth="1.4" fill="none" />
      </g>
    </svg>
  );
}

function Droplet({ period }: { period: number | null }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <g className="bob" style={seconds(period)}>
        <path d="M16 4 C20 11 24 15 24 20 A8 8 0 0 1 8 20 C8 15 12 11 16 4 Z" fill="currentColor" />
      </g>
    </svg>
  );
}

function Storage({ period, pumping }: { period: number | null; pumping: boolean }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <rect x="8" y="6" width="16" height="22" rx="3" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <rect x="13" y="3" width="6" height="3" rx="1" fill="currentColor" />
      <g className={pumping ? "rise" : "fall"} style={seconds(period)}>
        <path d={pumping ? "M16 11 L20 17 H17.5 V23 H14.5 V17 H12 Z" : "M16 23 L20 17 H17.5 V11 H14.5 V17 H12 Z"} fill="currentColor" />
      </g>
    </svg>
  );
}

function Flow({ period, importing }: { period: number | null; importing: boolean }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <g transform={importing ? undefined : "rotate(180 16 16)"}>
        <line className="dash" x1="3" y1="16" x2="22" y2="16" stroke="currentColor" strokeWidth="2.4" strokeDasharray="4 3" style={seconds(period)} />
        <path d="M21 9 L29 16 L21 23 Z" fill="currentColor" />
      </g>
    </svg>
  );
}

function Bolt({ period }: { period: number | null }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <g className="pulse" style={seconds(period)}>
        <path d="M18 3 L7 18 H15 L13 29 L25 13 H17 Z" fill="currentColor" />
      </g>
    </svg>
  );
}

function totals(period: GenerationPeriod) {
  const sum = { wind: 0, gas: 0, nuclear: 0, biomass: 0, hydro: 0, other: 0 };
  for (const fuel of period.fuels) {
    if (fuel.kind !== "generation") continue;
    const code = fuel.fuel_type;
    if (code === "WIND") sum.wind += fuel.generation_mw;
    else if (code === "CCGT" || code === "OCGT") sum.gas += fuel.generation_mw;
    else if (code === "NUCLEAR") sum.nuclear += fuel.generation_mw;
    else if (code === "BIOMASS") sum.biomass += fuel.generation_mw;
    else if (code === "NPSHYD") sum.hydro += fuel.generation_mw;
    else sum.other += fuel.generation_mw;
  }
  return sum;
}

export function buildTiles(period: GenerationPeriod): Tile[] {
  const sum = totals(period);
  const output = Math.max(period.generation_mw, 1);
  const fraction = (value: number) => Math.max(value, 0) / output;
  const share = (value: number) => `${Math.round(fraction(value) * 100)}%`;
  const active = (value: number) => Math.abs(value) >= 50;
  const flow = period.net_interconnector_mw;
  const storage = period.storage_mw;

  const tiles: Tile[] = [
    {
      key: "wind",
      label: "Wind",
      value: share(sum.wind),
      detail: mw(sum.wind),
      share: fraction(sum.wind),
      colour: FUEL.Wind,
      icon: <Turbine period={active(sum.wind) ? clamp(9000 / sum.wind, 0.6, 10) : null} />,
    },
    {
      key: "gas",
      label: "Gas",
      value: share(sum.gas),
      detail: mw(sum.gas),
      share: fraction(sum.gas),
      colour: FUEL.Gas,
      icon: <Flame period={active(sum.gas) ? clamp(12000 / sum.gas, 0.45, 3) : null} />,
    },
    {
      key: "nuclear",
      label: "Nuclear",
      value: share(sum.nuclear),
      detail: mw(sum.nuclear),
      share: fraction(sum.nuclear),
      colour: FUEL.Nuclear,
      // Nuclear runs flat out day and night, so it turns slowly and steadily.
      icon: <Atom period={active(sum.nuclear) ? 9 : null} />,
    },
    {
      key: "biomass",
      label: "Biomass",
      value: share(sum.biomass),
      detail: mw(sum.biomass),
      share: fraction(sum.biomass),
      colour: FUEL.Biomass,
      icon: <Leaf period={active(sum.biomass) ? clamp(8000 / sum.biomass, 1.5, 5) : null} />,
    },
    {
      key: "hydro",
      label: "Hydro",
      value: share(sum.hydro),
      detail: mw(sum.hydro),
      share: fraction(sum.hydro),
      colour: FUEL.Hydro,
      icon: <Droplet period={active(sum.hydro) ? clamp(2000 / sum.hydro, 0.8, 4) : null} />,
    },
    {
      key: "storage",
      label: "Pumped storage",
      value: mw(storage),
      detail: storage < 0 ? "pumping water uphill" : active(storage) ? "generating" : "idle",
      colour: FUEL.Hydro,
      icon: <Storage period={active(storage) ? clamp(2000 / Math.abs(storage), 0.8, 4) : null} pumping={storage < 0} />,
    },
    {
      key: "flow",
      label: flow >= 0 ? "Net imports" : "Net exports",
      value: mw(flow),
      detail: flow >= 0 ? "into GB" : "out of GB",
      colour: CHEAP,
      icon: <Flow period={active(flow) ? clamp(3000 / Math.abs(flow), 0.4, 4) : null} importing={flow >= 0} />,
    },
    {
      key: "other",
      label: "Other",
      value: share(sum.other),
      detail: mw(sum.other),
      share: fraction(sum.other),
      colour: FUEL.Other,
      icon: <Bolt period={active(sum.other) ? 3 : null} />,
    },
  ];
  // Biggest sources first; storage and interconnectors stay at the end.
  const sources = tiles.filter((tile) => tile.share !== undefined).sort((a, b) => (b.share ?? 0) - (a.share ?? 0));
  return [...sources, ...tiles.filter((tile) => tile.share === undefined)];
}

export function EnergyTiles({ period }: { period: GenerationPeriod }) {
  const ref = useRef<HTMLUListElement>(null);
  const [visible, setVisible] = useState(true);

  useEffect(() => {
    const node = ref.current;
    if (!node || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return (
    <ul ref={ref} className={visible ? "energy-tiles" : "energy-tiles paused"} aria-label="Electricity sources in the latest half-hour">
      {buildTiles(period).map((tile) => (
        <li key={tile.key} className="energy-row">
          <span className="energy-icon" style={{ color: tile.colour }}>
            {tile.icon}
          </span>
          <span className="energy-label">{tile.label}</span>
          <span className="energy-bar" aria-hidden="true">
            {tile.share !== undefined ? (
              <i style={{ width: `${Math.max(tile.share * 100, 0.5)}%`, background: tile.colour }} />
            ) : null}
          </span>
          <span className="energy-value">{tile.value}</span>
          <span className="energy-mw">{tile.detail}</span>
        </li>
      ))}
    </ul>
  );
}
