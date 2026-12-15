import providerKeys from "./provider-ccns.json";
import { scopedRoute, texas, type StateCode } from "../pilot/scopes";

const keys = new Set(providerKeys);
export const financialRoute = "#financial-operational-explorer";

export function financialProfileLink(ccn: string, state: StateCode = texas) {
  return (state === texas ? keys.has(ccn) : /^[0-9]{2}[0-9A-Z]{4}$/.test(ccn))
    ? scopedRoute(financialRoute.slice(1), state, new URLSearchParams({ ccn }))
    : null;
}
