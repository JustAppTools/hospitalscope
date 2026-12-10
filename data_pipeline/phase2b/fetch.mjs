import { createWriteStream } from "node:fs";
import { Readable, Transform } from "node:stream";
import { pipeline } from "node:stream/promises";

const [url, file, maximum] = process.argv.slice(2);
try {
  const response = await fetch(url, {
    redirect: "error",
    signal: AbortSignal.timeout(95_000),
    headers: { "User-Agent": "HospitalScope-research/0.2", Accept: "*/*" },
  });
  if (!response.ok || !response.body)
    throw new Error(`HTTP ${response.status}`);
  let total = 0;
  const bound = new Transform({
    transform(chunk, _encoding, done) {
      total += chunk.length;
      if (total <= Number(maximum)) done(null, chunk);
      else done(new Error("Source response exceeded the locked size."));
    },
  });
  await pipeline(
    Readable.fromWeb(response.body),
    bound,
    createWriteStream(file, { flags: "wx" }),
  );
} catch (error) {
  process.stderr.write(`${error.message}\n`);
  process.exitCode = 1;
}
