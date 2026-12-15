import pin from "./coverage-pin.json" with { type: "json" };

export const scopes = pin.scopes;
export type StateCode = keyof typeof scopes;
export type NewState = Exclude<StateCode, "48">;
export const texas = "48";
export const stateCodes = Object.keys(scopes) as StateCode[];

export function isState(value: string | null): value is StateCode {
  return value !== null && Object.hasOwn(scopes, value);
}

export function stateForPostal(postal: string): StateCode {
  const state = stateCodes.find((key) => scopes[key].postal === postal);
  if (!state) throw new Error("The source state has no approved release.");
  return state;
}

export function scopedRoute(
  route: string,
  state: StateCode,
  parameters?: URLSearchParams,
) {
  const query = new URLSearchParams(parameters);
  if (state !== texas) query.set("state", state);
  else query.delete("state");
  return `#${route}${query.size ? `?${query}` : ""}`;
}
