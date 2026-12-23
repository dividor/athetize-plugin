import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { processSamples } from "./filter.mjs";

const run = JSON.parse(readFileSync(new URL("./run.json", import.meta.url), "utf8"));
const result = processSamples(run.samples, run);

test("the difference uses the preceding sample and zero at the first sample", () => {
  assert.deepEqual(result.signal, [2.5, 5, -2.5, -5]);
});

test("the peak is an absolute pressure and the interval is in seconds", () => {
  assert.equal(result.peak, 5);
  assert.equal(result.sampleInterval, 0.001);
});

console.log(JSON.stringify({ run, result }));
