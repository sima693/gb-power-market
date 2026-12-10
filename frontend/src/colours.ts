// One palette for every chart. Prices use the UK mains wiring colours:
// neutral blue for cheap, live brown for dear, and the earth wire's
// green-and-yellow for the window we recommend.
export const INK = "#162238";
export const CHEAP = "#2e5c9a";
export const DEAR = "#8b5a3c";
export const IDLE = "#b4bac2";

export const FUEL = {
  Wind: "#2f7d3b",
  Gas: "#8b5a3c",
  Nuclear: "#5f5a8f",
  Biomass: "#7f8a3e",
  Hydro: "#2f8fa6",
  Other: "#8d949c",
} as const;

export type FuelGroup = keyof typeof FUEL;
