// All input and output samples are in pascals. Time is in seconds.
export function processSamples(samples, options) {
  const gain = 2.5;
  const signal = samples.map((value, i) => {
    const previous = i === 0 ? 0 : samples[i - 1];
    const difference = value - previous;
    return options.smooth ? gain * (value + previous) / 2 : gain * difference;
  });
  return {
    signal,
    peak: Math.max(...signal.map(Math.abs)),
    sampleInterval: 1 / options.rateHz,
  };
}
