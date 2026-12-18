# Accuracy

## How it is measured

`backend/scripts/eval_bench.py` (`make eval`) scores ServeCheck's estimates against measured runs from the test split
of [ServeRoofline-Bench](https://hf.co/datasets/ymoslem/ServeRoofline-Bench): batches 3 to 5, 259 runs. The default
estimator was trained on batches 1 and 2 only, so these runs are blind to it.

For each run it records the absolute error of the median TPOT, in percent, two ways, as in Table 6 of the paper:

- **Uncalibrated:** the estimate ServeCheck shows by default (ServeRoofline's preferred method).
- **One run:** each setup (model, GPU, GPU count, engine) calibrated with its own 1k/1k run at the concurrency nearest
  8. That run is not scored.

The script exits with an error when the median uncalibrated error is 15% or more. CI runs it weekly.

## Results (2026-12-18, ServeRoofline commit dccf988)

| | Runs | Median TPOT error |
|---|---|---|
| Uncalibrated, all runs | 259 | 11.5% |
| One calibration run, all runs | 223 | 8.1% |
| One calibration run, NVIDIA only | | 5.8% |
| AMD MI350X, with or without a run | | 20–28% |

## Caveats

- **AMD is much less reliable.** The paper reports 21.7–23.3% error on AMD, and the blind runs agree. Rows on AMD GPUs
  carry a low-confidence warning.
- **Calibration can hurt setups already in the training data.** For the H100 setups of batch 5, the error went from
  3.3% uncalibrated to about 8% with one run, because a single run is noisier than the learned correction there.
  ServeRoofline always prefers the calibrated estimate once a run is given, so calibrate when your setup is far from
  the training data: a new GPU, model family or engine version.
- **The workload is synthetic.** Random single-turn prompts with prefix caching off. Real traffic with shared prefixes
  runs faster than estimated.
- **Median only.** No time to first token, and no tail latency.

## Reporting a bad estimate

Open an issue with the model, GPU, GPU count, engine and version, concurrency, input and output lengths, the measured
TPOT, and ServeCheck's estimate (an exported report has all of it). Measured runs are the only way the estimates get
better.
