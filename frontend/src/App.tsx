import { useEffect, useState } from "react";
import { AlertLanding, AlertSignup } from "./Alerts";
import {
  REGIONS,
  getAgile,
  getCarbonForecast,
  getCheapest,
  getDemand,
  getGreenest,
  getMix,
  getUpdated,
  type AgileSlot,
  type CarbonSlot,
  type CheapestWindow,
  type DemandPeriod,
  type GenerationPeriod,
  type GreenestWindow,
} from "./api";
import { InterconnectorMap } from "./InterconnectorMap";
import { MixPanel } from "./MixPanel";
import { Timeline } from "./Timeline";
import { londonDateKey, londonDateLabel, londonTime, londonToday, shiftDate } from "./time";

type Mode = "cheapest" | "greenest";
const CARBON_ATTRIBUTION = "Carbon intensity forecasts from carbonintensity.org.uk, CC BY 4.0";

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
  const [mode, setMode] = useState<Mode>("cheapest");
  const [carbon, setCarbon] = useState<CarbonSlot[]>([]);
  const [greenResult, setGreenResult] = useState<GreenestWindow | null>(null);
  const [greenError, setGreenError] = useState<string | null>(null);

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

  useEffect(() => {
    let cancelled = false;
    setCarbon([]);
    getCarbonForecast(region)
      .then((forecast) => {
        if (!cancelled) setCarbon(forecast.slots);
      })
      .catch(() => {
        if (!cancelled) setCarbon([]);
      });
    return () => {
      cancelled = true;
    };
  }, [region]);

  useEffect(() => {
    if (mode !== "greenest" || !validHours(hours) || !Number.isFinite(kwh) || kwh < 0) return;
    let cancelled = false;
    setGreenError(null);
    getGreenest(region, hours, kwh)
      .then((result) => {
        if (!cancelled) setGreenResult(result);
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setGreenResult(null);
          setGreenError(error instanceof Error ? error.message : "Could not find a window");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [mode, region, hours, kwh]);

  const regionName = REGIONS.find((item) => item.code === region)?.name ?? region;
  const freshness = pricesUpdated(agileFetchedAt);
  const answer =
    windowResult &&
    windowResult.region === region &&
    windowResult.hours === hours &&
    windowResult.kwh === kwh
      ? windowResult
      : null;
  const green =
    greenResult && greenResult.region === region && greenResult.hours === hours && greenResult.kwh === kwh
      ? greenResult
      : null;
  const latestPeriod = periods.length > 0 ? periods[periods.length - 1] : null;
  const pricePoints = [...todaySlots, ...tomorrowSlots].map((slot) => ({
    start: slot.valid_from,
    end: slot.valid_to,
    value: slot.value_inc_vat,
  }));
  const carbonPoints = carbon.map((slot) => ({ start: slot.start, end: slot.end, value: slot.g_per_kwh }));

  return (
    <div className="page">
      <AlertLanding />
      <header className="top">
        <div>
          <p className="eyebrow">Great Britain</p>
          <h1>{mode === "cheapest" ? "When is electricity cheapest?" : "When is electricity greenest?"}</h1>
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
          <div className="mode" role="group" aria-label="What to optimise for">
            <button
              type="button"
              className={mode === "cheapest" ? "preset on" : "preset"}
              aria-pressed={mode === "cheapest"}
              onClick={() => setMode("cheapest")}
            >
              Cheapest
            </button>
            <button
              type="button"
              className={mode === "greenest" ? "preset on" : "preset"}
              aria-pressed={mode === "greenest"}
              onClick={() => setMode("greenest")}
            >
              Greenest
            </button>
          </div>
          <p className="eyebrow">
            {mode === "cheapest" ? "Cheapest" : "Lowest-carbon"} {hours} hour window · {regionName}
          </p>
          {mode === "cheapest" ? (
            answer ? (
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
            )
          ) : green ? (
            <>
              <p className="when">
                {londonTime(green.start)}–{londonTime(green.end)}
                <span> {londonDateLabel(londonDateKey(green.start))}</span>
              </p>
              <p className="price">
                {Math.round(green.average_g_per_kwh)}
                <span>gCO₂/kWh forecast</span>
              </p>
              <p className="cost">
                {green.estimated_cost_pence !== null && green.average_pence_per_kwh !== null
                  ? `Agile price then: ${green.average_pence_per_kwh.toFixed(1)}p/kWh, about ${money(
                      green.estimated_cost_pence,
                    )} for ${kwh} kWh.`
                  : "Agile prices for this window aren't published yet."}
              </p>
            </>
          ) : (
            <p className="when">{greenError ?? "Looking for the greenest window…"}</p>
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
          <h2>{mode === "cheapest" ? "Agile prices" : "Carbon intensity forecast"}</h2>
          <p className="note">
            {mode === "cheapest"
              ? `${tariff || "Octopus Agile"} · pence per kWh, as published.`
              : `${regionName} · grams of CO₂ per kWh, forecast.`}
          </p>
          {loadingMarket ? (
            <p className="empty">Loading…</p>
          ) : mode === "cheapest" ? (
            <Timeline
              points={pricePoints}
              format={(value) => `${value.toFixed(value % 1 === 0 ? 0 : 1)}p`}
              unitLabel="Pence per kWh"
              windowStart={answer?.start}
              windowEnd={answer?.end}
              windowLabel="Cheapest window"
              ariaLabel={`Agile prices from now for ${regionName}`}
            />
          ) : (
            <Timeline
              points={carbonPoints}
              format={(value) => `${Math.round(value)}g`}
              unitLabel="Grams of CO₂ per kWh"
              windowStart={green?.start}
              windowEnd={green?.end}
              windowLabel="Greenest window"
              ariaLabel={`Carbon intensity forecast from now for ${regionName}`}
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
      <div className="grid lower">
        <section className="card">
          <h2>Imports and exports</h2>
          <p className="note">Power flowing through Britain's interconnectors, latest half-hour.</p>
          {loadingMarket || !latestPeriod ? (
            <p className="empty">Loading interconnectors…</p>
          ) : (
            <InterconnectorMap period={latestPeriod} />
          )}
        </section>
        <section className="card">
          <h2>Price alerts</h2>
          <AlertSignup region={region} regionName={regionName} />
        </section>
      </div>
      <footer className="legal">
        {attribution}
        <br />
        {CARBON_ATTRIBUTION}
      </footer>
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
