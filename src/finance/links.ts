import providerKeys from "./provider-ccns.json";

const keys = new Set(providerKeys);
export const financialRoute = "#financial-operational-explorer";

export function financialProfileLink(ccn: string) {
  return keys.has(ccn)
    ? `${financialRoute}?ccn=${encodeURIComponent(ccn)}`
    : null;
}
