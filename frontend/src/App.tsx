import { useEffect, useState } from "react";
import {
  REGIONS,
  getAgile,
  getCheapest,
  getDemand,
  getMix,
  getUpdated,
  type AgileSlot,
  type CheapestWindow,
  type DemandPeriod,
  type GenerationPeriod,
} from "./api";
import { MixPanel } from "./MixPanel";
import { PriceChart } from "./PriceChart";
import { londonDateKey, londonDateLabel, londonTime, londonToday, shiftDate } from "./time";

const STALE_AFTER_MS = 2 * 60 * 60 * 1000;

function attributionLine(): string {
  return `Contains BMRS data © Elexon Limited copyright and database right ${new Date().getFullYear()}`;
}

function pricesUpdated(fetchedAt: string | null): { text: string; stale: boolean } | null {
  if (!fetchedAt) return null;
  const stale = Date.now() - new Date(fetchedAt).getTime() > STALE_AFTER_MS;
  const time = londonTime(fetchedAt);
  return {
    text: stale ? `Prices last updated ${time}, more than 2 hours ago.` : `Prices updated ${time}`,
    stale,
  };
}

const PRESETS = [
  { name: "Dishwasher", hours: 1.5, kwh: 1.2 },
  { name: "Washing machine", hours: 1.5, kwh: 1 },
  { name: "EV, 3 hours", hours: 3, kwh: 21 },
];

function validHours(hours: number): boolean {
  if (!Number.isFinite(hours) || hours < 0.5 || hours > 24) return false;
  return Math.abs(hours * 2 - Math.round(hours * 2)) < 1e-6;
}

function money(pence: number): string {
  return `£${(pence / 100).toFixed(2)}`;
}

export function App() {
  const today = londonToday();
  const tomorrow = londonToday(1);
  const [region, setRegion] = useState("C");
  const [hours, setHours] = useState(2);
  const [kwh, setKwh] = useState(3);
  const [todaySlots, setTodaySlots] = useState<AgileSlot[]>([]);
  const [tomorrowSlots, setTomorrowSlots] = useState<AgileSlot[]>([]);
  const [tariff, setTariff] = useState("");
  const [periods, setPeriods] = useState<GenerationPeriod[]>([]);
  const [demand, setDemand] = useState<DemandPeriod[]>([]);
  const [attribution, setAttribution] = useState(attributionLine);
  const [mixDate, setMixDate] = useState(today);
  const [agileFetchedAt, setAgileFetchedAt] = useState<string | null>(null);
  const [windowResult, setWindowResult] = useState<CheapestWindow | null>(null);
  const [marketError, setMarketError] = useState<string | null>(null);
  const [windowError, setWindowError] = useState<string | null>(null);
  const [loadingMarket, setLoadingMarket] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoadingMarket(true);
    setMarketError(null);
    setTodaySlots([]);
    setTomorrowSlots([]);
    Promise.all([
      getAgile(region, today),
      getAgile(region, tomorrow),
      latestMix(today),
      getUpdated(region),
    ])
      .then(([agileToday, agileTomorrow, market, updated]) => {
        if (cancelled) return;
        setTodaySlots(agileToday.slots);
        setTomorrowSlots(agileTomorrow.slots);
        setTariff(agileToday.tariff_code);
        setPeriods(market.mix.periods);
        setDemand(market.demand.periods);
        setMixDate(market.date);
        setAttribution(market.mix.attribution || attributionLine());
        setAgileFetchedAt(updated.agile_fetched_at);
      })
      .catch((error: unknown) => {
        if (!cancelled) setMarketError(error instanceof Error ? error.message : "Could not load market data");
      })
      .finally(() => {
        if (!cancelled) setLoadingMarket(false);
      });
    return () => {
      cancelled = true;
    };
  }, [region, today, tomorrow]);

  useEffect(() => {
    if (!validHours(hours) || !Number.isFinite(kwh) || kwh < 0) return;
    let cancelled = false;
    setWindowError(null);
    getCheapest(region, hours, kwh)
      .then((result) => {
        if (!cancelled) setWindowResult(result);
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setWindowResult(null);
          setWindowError(error instanceof Error ? error.message : "Could not find a window");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [region, hours, kwh]);

  const regionName = REGIONS.find((item) => item.code === region)?.name ?? region;
  const freshness = pricesUpdated(agileFetchedAt);
  const answer =
    windowResult &&
    windowResult.region === region &&
    windowResult.hours === hours &&
    windowResult.kwh === kwh
      ? windowResult
      : null;

  return (
    <div className="page">
      <header className="top">
        <div>
          <p className="eyebrow">Great Britain</p>
          <h1>When is electricity cheapest?</h1>
          {freshness ? <p className={freshness.stale ? "updated stale" : "updated"}>{freshness.text}</p> : null}
        </div>
        <label className="region">
          Region
          <select value={region} onChange={(event) => setRegion(event.target.value)}>
            {REGIONS.map((item) => (
              <option key={item.code} value={item.code}>
                {item.code} · {item.name}
              </option>
            ))}
          </select>
        </label>
      </header>

      <section className="card answer">
        <div>
          <p className="eyebrow">Cheapest {hours} hour window · {regionName}</p>
          {answer ? (
            <>
              <p className="when">
                {londonTime(answer.start)}–{londonTime(answer.end)}
                <span> {londonDateLabel(londonDateKey(answer.start))}</span>
              </p>
              <p className="price">
                {answer.average_pence_per_kwh.toFixed(1)}
                <span>p/kWh</span>
              </p>
              {answer.estimated_cost_pence !== null ? (
                <p className="cost">
                  About {answer.estimated_cost_pence.toFixed(0)}p ({money(answer.estimated_cost_pence)}) for {kwh} kWh,
                  spread evenly across the window.
                </p>
              ) : null}
            </>
          ) : (
            <p className="when">{windowError ?? "Looking for the cheapest window…"}</p>
          )}
        </div>
        <form
          className="controls"
          onSubmit={(event) => {
            event.preventDefault();
          }}
        >
          <div className="presets">
            {PRESETS.map((preset) => (
              <button
                key={preset.name}
                type="button"
                className={hours === preset.hours && kwh === preset.kwh ? "preset on" : "preset"}
                onClick={() => {
                  setHours(preset.hours);
                  setKwh(preset.kwh);
                }}
              >
                {preset.name}
              </button>
            ))}
          </div>
          <label>
            Hours
            <input
              type="number"
              min={0.5}
              max={24}
              step={0.5}
              value={hours}
              onChange={(event) => setHours(Number(event.target.value))}
            />
          </label>
          <label>
            Energy, kWh
            <input
              type="number"
              min={0}
              max={500}
              step={0.1}
              value={kwh}
              onChange={(event) => setKwh(Number(event.target.value))}
            />
          </label>
          {!validHours(hours) ? <p className="note">Hours must be a multiple of 0.5, up to 24.</p> : null}
        </form>
      </section>

      {marketError ? <p className="banner">{marketError}</p> : null}

      <div className="grid">
        <section className="card">
          <h2>Agile prices</h2>
          <p className="note">{tariff || "Octopus Agile"} · pence per kWh, as published.</p>
          {loadingMarket ? (
            <p className="empty">Loading prices…</p>
          ) : (
            <PriceChart
              days={[
                { date: today, slots: todaySlots },
                { date: tomorrow, slots: tomorrowSlots },
              ]}
              windowStart={answer?.start}
              windowEnd={answer?.end}
            />
          )}
        </section>
        <section className="card">
          <h2>Generation mix</h2>
          <p className="note">
            {londonDateLabel(mixDate)}
            {mixDate !== today ? ", the latest day with generation data." : ""}
          </p>
          {loadingMarket ? (
            <p className="empty">Loading generation…</p>
          ) : (
            <MixPanel periods={periods} demand={demand} />
          )}
        </section>
      </div>
      <footer className="legal">{attribution}</footer>
    </div>
  );
}

async function latestMix(start: string) {
  let date = start;
  let mix = await getMix(date);
  let demand = await getDemand(date);
  for (let older = 1; mix.periods.length === 0 && older <= 3; older += 1) {
    date = shiftDate(start, -older);
    mix = await getMix(date);
    demand = await getDemand(date);
  }
  return { date, mix, demand };
}
