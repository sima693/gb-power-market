import type { GenerationPeriod } from "./api";
import { CHEAP, DEAR, IDLE } from "./colours";
import { londonTime } from "./time";

// A simplified outline of Great Britain, projected from real coastal
// coordinates, with each interconnector drawn from its landing point. In
// FUELHH a positive MW value is import into GB and negative is export. Dashes
// flow in the direction power is moving, faster for bigger flows.

type LonLat = [number, number];

const project = ([lon, lat]: LonLat): [number, number] => [
  120 + (lon + 6) * 26.4, // 26.4 = 46 * cos(55 deg), so east-west isn't stretched
  20 + (59 - lat) * 46,
];

// Clockwise from Dunnet Head. Simplified: about 70 points, no islands.
const COAST: LonLat[] = [
  [-3.37, 58.67], [-3.03, 58.64], [-3.05, 58.3], [-3.8, 57.85], [-4.2, 57.5], [-3.3, 57.7],
  [-2.0, 57.69], [-1.78, 57.5], [-2.08, 57.15], [-2.5, 56.7], [-2.75, 56.45], [-2.6, 56.27],
  [-3.2, 56.0], [-2.5, 56.0], [-2.0, 55.78], [-1.6, 55.0], [-1.2, 54.6], [-0.4, 54.28],
  [-0.08, 54.1], [0.12, 53.6], [0.35, 53.1], [0.4, 52.8], [0.95, 52.95], [1.7, 52.7],
  [1.75, 52.48], [1.6, 52.08], [1.27, 51.85], [0.9, 51.55], [1.42, 51.38], [1.38, 51.15],
  [0.98, 50.93], [0.25, 50.73], [-0.8, 50.75], [-1.3, 50.8], [-1.95, 50.6], [-2.45, 50.6],
  [-3.4, 50.6], [-3.65, 50.22], [-4.2, 50.35], [-5.05, 50.0], [-5.7, 50.06], [-5.0, 50.5],
  [-4.55, 51.0], [-4.2, 51.2], [-3.0, 51.2], [-2.7, 51.5], [-3.2, 51.45], [-4.3, 51.55],
  [-5.25, 51.7], [-5.3, 51.88], [-4.3, 52.25], [-4.1, 52.9], [-4.75, 52.8], [-4.6, 53.3],
  [-3.8, 53.3], [-3.0, 53.4], [-3.05, 53.8], [-3.2, 54.1], [-3.6, 54.6], [-3.2, 54.95],
  [-4.4, 54.7], [-4.86, 54.64], [-5.15, 55.0], [-4.65, 55.5], [-4.9, 55.9], [-5.6, 55.3],
  [-5.6, 56.4], [-6.2, 56.7], [-5.7, 57.3], [-5.4, 58.0], [-5.0, 58.62], [-4.0, 58.55],
];

const COAST_PATH =
  COAST.map((point, index) => {
    const [x, y] = project(point);
    return `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
  }).join(" ") + " Z";

type Link = {
  code: string;
  name: string;
  country: string;
  landing: LonLat;
  far: [number, number]; // where the cable leaves the picture
  label: [number, number];
  anchor: "start" | "middle" | "end";
};

const LINKS: Link[] = [
  { code: "INTNSL", name: "North Sea Link", country: "Norway", landing: [-1.51, 55.13], far: [360, 126], label: [456, 114], anchor: "end" },
  { code: "INTVKL", name: "Viking Link", country: "Denmark", landing: [-0.2, 52.93], far: [370, 246], label: [456, 234], anchor: "end" },
  { code: "INTNED", name: "BritNed", country: "Netherlands", landing: [0.7, 51.45], far: [380, 336], label: [456, 324], anchor: "end" },
  { code: "INTNEM", name: "Nemo", country: "Belgium", landing: [1.33, 51.3], far: [385, 406], label: [456, 394], anchor: "end" },
  { code: "INTELEC", name: "ElecLink", country: "France", landing: [1.15, 51.09], far: [392, 456], label: [395, 470], anchor: "middle" },
  { code: "INTFR", name: "IFA", country: "France", landing: [1.0, 51.1], far: [300, 456], label: [300, 470], anchor: "middle" },
  { code: "INTIFA2", name: "IFA2", country: "France", landing: [-1.27, 50.82], far: [215, 456], label: [215, 470], anchor: "middle" },
  { code: "INTIRL", name: "Moyle", country: "N. Ireland", landing: [-4.97, 55.07], far: [100, 202], label: [4, 190], anchor: "start" },
  { code: "INTEW", name: "East-West", country: "Ireland", landing: [-3.05, 53.2], far: [100, 306], label: [4, 294], anchor: "start" },
  { code: "INTGRNL", name: "Greenlink", country: "Ireland", landing: [-4.95, 51.68], far: [100, 386], label: [4, 374], anchor: "start" },
];

const IMPORT = CHEAP;
const EXPORT = DEAR;

function seconds(mw: number): number {
  return Math.min(Math.max(3000 / Math.abs(mw), 0.4), 4);
}

export function InterconnectorMap({ period }: { period: GenerationPeriod }) {
  const flows = new Map(
    period.fuels.filter((fuel) => fuel.kind === "interconnector").map((fuel) => [fuel.fuel_type, fuel.generation_mw]),
  );
  const net = period.net_interconnector_mw;
  const summary = `Britain is ${net >= 0 ? "importing" : "exporting"} a net ${Math.abs(net).toLocaleString(
    "en-GB",
  )} MW at ${londonTime(period.start_time)}.`;

  return (
    <div className="ic-map">
      <p className="mix-summary">{summary}</p>
      <svg viewBox="0 0 460 500" role="img" aria-label={`Interconnector flows. ${summary}`}>
        <path d={COAST_PATH} className="ic-coast" />
        {LINKS.map((link) => {
          const mw = flows.get(link.code) ?? 0;
          const [lx, ly] = project(link.landing);
          const [fx, fy] = link.far;
          const idle = Math.abs(mw) < 20;
          const importing = mw > 0;
          // Draw the path in the direction power flows, so the dashes move that way.
          const d = importing ? `M${fx} ${fy} L${lx.toFixed(1)} ${ly.toFixed(1)}` : `M${lx.toFixed(1)} ${ly.toFixed(1)} L${fx} ${fy}`;
          const colour = idle ? IDLE : importing ? IMPORT : EXPORT;
          return (
            <g key={link.code}>
              <path d={d} className="ic-cable" stroke={colour} />
              {idle ? null : (
                <path
                  d={d}
                  className="ic-flow"
                  stroke={colour}
                  style={{ animationDuration: `${seconds(mw).toFixed(2)}s` }}
                />
              )}
              <circle cx={lx} cy={ly} r={3} fill={colour} />
              <text x={link.label[0]} y={link.label[1]} textAnchor={link.anchor} className="ic-name">
                {link.name}, {link.country}
              </text>
              <text x={link.label[0]} y={link.label[1] + 14} textAnchor={link.anchor} className="ic-mw" fill={colour}>
                {idle ? "idle" : `${Math.abs(mw).toLocaleString("en-GB")} MW ${importing ? "in" : "out"}`}
              </text>
            </g>
          );
        })}
      </svg>
      <ul className="tl-key">
        <li>
          <i style={{ background: IMPORT }} /> Importing into GB
        </li>
        <li>
          <i style={{ background: EXPORT }} /> Exporting from GB
        </li>
        <li>Faster dashes mean bigger flows.</li>
      </ul>
      <details className="fuel-details">
        <summary>Every interconnector, in MW</summary>
        <ul className="fuel-list">
          {LINKS.map((link) => {
            const mw = flows.get(link.code) ?? 0;
            return (
              <li key={link.code}>
                <span>
                  {link.name} ({link.country})
                </span>
                <span className="mw">
                  {mw === 0 ? "0 MW" : `${Math.abs(mw).toLocaleString("en-GB")} MW ${mw > 0 ? "import" : "export"}`}
                </span>
              </li>
            );
          })}
        </ul>
      </details>
    </div>
  );
}
