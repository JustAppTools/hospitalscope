import protocol from "../../data_pipeline/phase6/protocol.json" with { type: "json" };
import pin from "./protocol-pin.json" with { type: "json" };

export { protocol };
export const protocolDigest = pin.sha256;
export const catalog = [...protocol.indicators, ...protocol.context];
export type Definition = (typeof catalog)[number];
export const domains = [...new Set(catalog.map((item) => item.domain))];
export const mapIndicators = catalog.filter(
  ({ kind }) => kind !== "decennial" && kind !== "land",
);

export function intersects(a: string, b: string) {
  return a.startsWith(b) || b.startsWith(a);
}

export function overlap(ids: string[]) {
  return ids.find((id, i) =>
    ids.slice(0, i).some((other) => intersects(id, other)),
  );
}
