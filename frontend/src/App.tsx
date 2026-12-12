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
  { name: "EV charge", hours: 3, kwh: 21 },
];

// A select is as wide as its longest option; size it to the chosen one so the
// sentence reads naturally. Archivo bold averages about 0.55em per character.
// Browsers with field-sizing (Chrome, Edge) size the select from its text in CSS.
function fitWidth(text: string): string | undefined {
  if (typeof CSS !== "undefined" && CSS.supports("field-sizing", "content")) return undefined;
  return `calc(${(text.length * 0.6).toFixed(2)}em + 1.4em)`;
}

function validHours(hours: number): boolean {
  if (!Number.isFinite(hours) || hours < 0.5 || hours > 24) return false;
  return Math.abs(hours * 2 - Math.round(hours * 2)) < 1e-6;
}

function pence(value: number): string {
  return value >= 100 ? `£${(value / 100).toFixed(2)}` : `${Math.round(value)}p`;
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

  const readout =
    mode === "cheapest"
      ? answer
        ? {
            start: answer.start,
            end: answer.end,
            facts: [
              { term: "Average price", value: `${answer.average_pence_per_kwh.toFixed(1)}p per kWh` },
              ...(answer.estimated_cost_pence !== null
                ? [{ term: `Your ${kwh} kWh`, value: `about ${pence(answer.estimated_cost_pence)}` }]
                : []),
            ],
          }
        : null
      : green
        ? {
            start: green.start,
            end: green.end,
            facts: [
              { term: "Carbon intensity", value: `${Math.round(green.average_g_per_kwh)}g CO₂ per kWh` },
              green.estimated_cost_pence !== null && green.average_pence_per_kwh !== null
                ? {
                    term: "Agile price then",
                    value: `${green.average_pence_per_kwh.toFixed(1)}p, about ${pence(green.estimated_cost_pence)}`,
                  }
                : { term: "Agile price then", value: "not published yet" },
            ],
          }
        : null;
  const readoutError = mode === "cheapest" ? windowError : greenError;

  return (
    <>
      <AlertLanding />
      <div className="wrap">
        <header className="masthead">
          <h1>GB power market</h1>
          {freshness ? <p className={freshness.stale ? "updated stale" : "updated"}>{freshness.text}</p> : null}
        </header>

        <section className="plan" aria-label="Plan when to use electricity">
          <form className="ask" onSubmit={(event) => event.preventDefault()}>
            <p className="ask-line">
              Find the{" "}
              <select
                aria-label="Cheapest or greenest"
                style={{ width: fitWidth(mode) }}
                value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
                <option value="cheapest">cheapest</option>
                <option value="greenest">greenest</option>
              </select>{" "}
              <input
                aria-label="Hours"
                className="num"
                type="number"
                min={0.5}
                max={24}
                step={0.5}
                value={hours}
                onChange={(event) => setHours(Number(event.target.value))}
              />{" "}
              hours to use{" "}
              <input
                aria-label="Energy in kWh"
                className="num"
                type="number"
                min={0}
                max={500}
                step={0.1}
                value={kwh}
                onChange={(event) => setKwh(Number(event.target.value))}
              />{" "}
              kWh in{" "}
              <select
                aria-label="Region"
                style={{ width: fitWidth(regionName) }}
                value={region}
                onChange={(event) => setRegion(event.target.value)}
              >
                {REGIONS.map((item) => (
                  <option key={item.code} value={item.code}>
                    {item.name}
                  </option>
                ))}
              </select>
              .
            </p>
            <div className="picks" role="group" aria-label="Quick picks">
              <span>Or pick a job:</span>
              {PRESETS.map((preset) => (
                <button
                  key={preset.name}
                  type="button"
                  className="pick"
                  aria-pressed={hours === preset.hours && kwh === preset.kwh}
                  onClick={() => {
                    setHours(preset.hours);
                    setKwh(preset.kwh);
                  }}
                >
                  {preset.name}
                </button>
              ))}
            </div>
            {!validHours(hours) ? <p className="note warn">Hours must be a multiple of 0.5, up to 24.</p> : null}
          </form>

          {marketError ? (
            <p className="banner" role="alert">
              {marketError}
            </p>
          ) : (
            <div className="readout" aria-live="polite">
              {readout ? (
                <>
                  <div>
                    <p className="readout-time">
                      {londonTime(readout.start)}–{londonTime(readout.end)}
                    </p>
                    <p className="readout-day">{londonDateLabel(londonDateKey(readout.start))}</p>
                  </div>
                  <dl className="readout-facts">
                    {readout.facts.map((fact) => (
                      <div key={fact.term}>
                        <dt>{fact.term}</dt>
                        <dd>{fact.value}</dd>
                      </div>
                    ))}
                  </dl>
                </>
              ) : (
                <p className="readout-wait">
                  {readoutError ?? (mode === "cheapest" ? "Finding the cheapest window…" : "Finding the greenest window…")}
                </p>
              )}
            </div>
          )}

          {marketError ? null : loadingMarket ? (
            <p className="empty">Loading prices…</p>
          ) : mode === "cheapest" ? (
            <Timeline
              points={pricePoints}
              format={(value) => `${value.toFixed(value % 1 === 0 ? 0 : 1)}p`}
              unitLabel={`Agile prices in pence per kWh, including VAT (${tariff || "Octopus Agile"})`}
              windowStart={answer?.start}
              windowEnd={answer?.end}
              windowLabel="Your window"
              ariaLabel={`Agile prices from now for ${regionName}`}
            />
          ) : (
            <Timeline
              points={carbonPoints}
              format={(value) => `${Math.round(value)}g`}
              unitLabel={`Forecast grams of CO₂ per kWh in ${regionName}`}
              windowStart={green?.start}
              windowEnd={green?.end}
              windowLabel="Your window"
              ariaLabel={`Carbon intensity forecast from now for ${regionName}`}
            />
          )}
        </section>
      </div>

      <section className="band" aria-labelledby="now-title">
        <div className="wrap">
          <div className="band-head">
            <h2 id="now-title">The grid right now</h2>
            <p className="note">
              {latestPeriod
                ? `Latest half-hour from Elexon, ${londonTime(latestPeriod.start_time)} on ${londonDateLabel(mixDate)}.`
                : "Waiting for the latest half-hour from Elexon."}
            </p>
          </div>
          <div className="now-cols">
            <div>
              <h3>Where the power comes from</h3>
              {marketError ? (
                <p className="empty">Not available right now.</p>
              ) : loadingMarket ? (
                <p className="empty">Loading generation…</p>
              ) : (
                <MixPanel periods={periods} demand={demand} />
              )}
            </div>
            <div>
              <h3>Imports and exports</h3>
              {marketError ? (
                <p className="empty">Not available right now.</p>
              ) : loadingMarket || !latestPeriod ? (
                <p className="empty">Loading interconnectors…</p>
              ) : (
                <InterconnectorMap period={latestPeriod} />
              )}
            </div>
          </div>
        </div>
      </section>

      <div className="wrap">
        <section className="alerts" aria-labelledby="alerts-title">
          <h2 id="alerts-title">Price alerts</h2>
          <AlertSignup region={region} regionName={regionName} />
        </section>
        <footer className="legal">
          <p>{attribution}</p>
          <p>{CARBON_ATTRIBUTION}</p>
          <p>
            Prices from the Octopus Energy API. Built by Ahmed Abdulrahman.{" "}
            <a href="https://github.com/sima693/gb-power-market">Source code on GitHub</a>
          </p>
        </footer>
      </div>
    </>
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
