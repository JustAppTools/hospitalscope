import { createWriteStream } from "node:fs";
import { Readable, Transform } from "node:stream";
import { pipeline } from "node:stream/promises";

const [downloadUrl, stagedPath, maximumBytes] = process.argv.slice(2);
const cmsOrigin = "https://data.cms.gov";

try {
  let url = new URL(downloadUrl);
  let response;
  const signal = AbortSignal.timeout(90_000);
  for (let hop = 0; hop < 5; hop++) {
    if (url.origin !== cmsOrigin || url.username || url.password) {
      throw new Error("CMS download redirected outside the HTTPS source host.");
    }
    response = await fetch(url, {
      redirect: "manual",
      signal,
      headers: {
        "User-Agent": "HospitalScope-research/0.2",
        Accept: "*/*",
      },
    });
    if (![301, 302, 303, 307, 308].includes(response.status)) break;
    const location = response.headers.get("location");
    await response.body?.cancel();
    if (!location)
      throw new Error("CMS download redirected without a location.");
    url = new URL(location, url);
  }
  if (!response?.ok || !response.body) {
    throw new Error(`CMS CSV download failed (HTTP ${response?.status}).`);
  }
  let transferred = 0;
  const limit = new Transform({
    transform(chunk, _encoding, callback) {
      transferred += chunk.length;
      if (transferred > Number(maximumBytes)) {
        callback(new Error("CMS CSV exceeded its pinned size."));
      } else {
        callback(null, chunk);
      }
    },
  });
  await pipeline(
    Readable.fromWeb(response.body),
    limit,
    createWriteStream(stagedPath, { flags: "wx" }),
  );
} catch (error) {
  process.stderr.write(`${error.message}\n`);
  process.exitCode = 1;
}
