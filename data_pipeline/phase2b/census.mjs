import { buffer } from "node:stream/consumers";

const [endpoint, benchmark, vintage, maximum] = process.argv.slice(2);
const form = new FormData();
form.set("benchmark", benchmark);
form.set("vintage", vintage);
form.set(
  "addressFile",
  new Blob([await buffer(process.stdin)], { type: "text/csv" }),
  "addresses.csv",
);

try {
  const response = await fetch(endpoint, {
    method: "POST",
    body: form,
    redirect: "manual",
    signal: AbortSignal.timeout(75_000),
  });
  if (!response.ok || !response.body) {
    process.exitCode = [408, 429, 500, 502, 503, 504].includes(response.status)
      ? 75
      : 1;
    throw new Error(`Census geocoder returned HTTP ${response.status}.`);
  }
  const chunks = [];
  let total = 0;
  for await (const chunk of response.body) {
    total += chunk.length;
    if (total > Number(maximum))
      throw new Error("Census response exceeded the safe byte limit.");
    chunks.push(chunk);
  }
  const data = Buffer.concat(chunks);
  if (data.toString("utf8", 0, 80).trimStart().startsWith("<")) {
    throw new Error("Census returned HTML instead of a batch CSV.");
  }
  process.stdout.write(data);
} catch (error) {
  if (error.name === "TimeoutError" || error.cause?.code) process.exitCode = 75;
  process.exitCode ??= 1;
  process.stderr.write(`${error.message}\n`);
}
