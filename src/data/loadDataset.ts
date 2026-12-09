import { validateDataset } from "./validation";

export function loadDemoDataset(input: unknown) {
  const dataset = validateDataset(input);
  if (dataset.metadata.classification !== "synthetic") {
    throw new Error(
      "The Texas demonstration requires a dataset classified as synthetic.",
    );
  }
  return dataset;
}

export async function fetchDemoDataset(url: string, signal: AbortSignal) {
  const response = await fetch(url, { signal });
  if (!response.ok)
    throw new Error(
      `The demonstration data could not be loaded (HTTP ${response.status}).`,
    );
  return loadDemoDataset(await response.json());
}
