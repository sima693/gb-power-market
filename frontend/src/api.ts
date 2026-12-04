export type AgileSlot = {
  valid_from: string;
  valid_to: string;
  value_exc_vat: number;
  value_inc_vat: number;
};

export type AgilePrices = {
  region: string;
  tariff_code: string;
  unit: string;
  slots: AgileSlot[];
};

export type Fuel = {
  fuel_type: string;
  label: string;
  generation_mw: number;
  kind: string;
};

export type GenerationPeriod = {
  settlement_date: string;
  settlement_period: number;
  start_time: string;
  fuels: Fuel[];
  generation_mw: number;
  storage_mw: number;
  net_interconnector_mw: number;
};

export type GenerationMix = {
  settlement_date: string;
  attribution: string;
  periods: GenerationPeriod[];
};

export type DemandPeriod = {
  settlement_date: string;
  settlement_period: number;
  start_time: string;
  indo_mw: number;
  itsdo_mw: number;
};

export type Demand = {
  settlement_date: string;
  attribution: string;
  periods: DemandPeriod[];
};

export type Updated = {
  region: string;
  agile_fetched_at: string | null;
  generation_fetched_at: string | null;
  demand_fetched_at: string | null;
  system_price_fetched_at: string | null;
};

export type CheapestWindow = {
  region: string;
  tariff_code: string;
  hours: number;
  start: string;
  end: string;
  periods: number;
  average_pence_per_kwh: number;
  kwh: number | null;
  estimated_cost_pence: number | null;
  slots: { valid_from: string; valid_to: string; value_inc_vat: number }[];
};

export const REGIONS: { code: string; name: string }[] = [
  { code: "A", name: "Eastern England" },
  { code: "B", name: "East Midlands" },
  { code: "C", name: "London" },
  { code: "D", name: "Merseyside and North Wales" },
  { code: "E", name: "West Midlands" },
  { code: "F", name: "North East England" },
  { code: "G", name: "North West England" },
  { code: "H", name: "Southern England" },
  { code: "J", name: "South East England" },
  { code: "K", name: "South Wales" },
  { code: "L", name: "South West England" },
  { code: "M", name: "Yorkshire" },
  { code: "N", name: "South Scotland" },
  { code: "P", name: "North Scotland" },
];

const apiBase = import.meta.env.VITE_API_BASE ?? "/api";

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${apiBase}${path}`);
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // The body was not JSON.
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export function getAgile(region: string, on: string): Promise<AgilePrices> {
  return getJson(`/prices/agile?region=${region}&on=${on}`);
}

export function getMix(date: string): Promise<GenerationMix> {
  return getJson(`/market/generation-mix?date=${date}`);
}

export function getDemand(date: string): Promise<Demand> {
  return getJson(`/market/demand?date=${date}`);
}

export function getUpdated(region: string): Promise<Updated> {
  return getJson(`/market/updated?region=${region}`);
}

export function getCheapest(region: string, hours: number, kwh: number): Promise<CheapestWindow> {
  const params = new URLSearchParams({
    region,
    hours: String(hours),
    kwh: String(kwh),
  });
  return getJson(`/agile/cheapest-window?${params.toString()}`);
}
