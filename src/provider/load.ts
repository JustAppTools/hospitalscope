import { releaseManifest, validateDirectory } from "./dataset";
import { pilotAsset, pilotState } from "../pilot/assets";
import { scopes, texas, type StateCode } from "../pilot/scopes";

export async function loadProviderDirectory(
  signal: AbortSignal,
  state: StateCode = texas,
) {
  if (state !== texas) {
    const release = await pilotState(state, signal);
    return validateDirectory(
      await pilotAsset(state, "providers.json", signal),
      scopes[state].postal as "OK" | "LA",
      release.manifest.assets["providers.json"].sha256,
    );
  }
  const response = await fetch(
    `${import.meta.env.BASE_URL}data/${releaseManifest.artifact}`,
    { signal, cache: "no-cache" },
  );
  if (!response.ok)
    throw new Error(
      `The release could not be downloaded (HTTP ${response.status}).`,
    );
  const buffer = await response.arrayBuffer();
  if (buffer.byteLength !== releaseManifest.bytes)
    throw new Error("The download differs from the approved release size.");
  if (globalThis.crypto?.subtle) {
    const result = await crypto.subtle.digest("SHA-256", buffer);
    const checksum = Array.from(new Uint8Array(result), (byte) =>
      byte.toString(16).padStart(2, "0"),
    ).join("");
    if (checksum !== releaseManifest.sha256)
      throw new Error("The download failed its SHA-256 integrity check.");
  }
  return validateDirectory(
    JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(buffer)),
  );
}
