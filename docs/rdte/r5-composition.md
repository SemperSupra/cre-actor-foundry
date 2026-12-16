# Independent specialist composition

Run these standard-library experiments from the repository root.

```sh
python3 -m cre_foundry.compose
python3 -m cre_foundry.precision
python3 -m unittest discover -s tests -v
```

**Read the JSON `quality` field before drawing conclusions.** Exit zero means the experiment ran and its structural checks passed. A reproducible negative quality result is a valid experiment. No model is deployed or promoted.

## Frozen host and individual baselines

Both studies fit the two outside regions of the [sparse example](r4-sparse.md), then freeze the host and its gate. Two separate training streams cover the middle intervals (-1/3, 0) and (0, 1/3). A fits −0.85x − 0.25 and B fits 0.9x − 0.55. Each receives 128 examples, its own initialization, one slot and a logit estimated from its own cue centroid and the two host centroids. Each trains on its own selected examples for 12 passes. There is no joint weight fitting. These in-memory experimental modules carry a host fingerprint. They are never packaged or hydrated as model artifacts.

Each seed has 256 test examples per region. The ordering in arrays is old left, old right, A, B. Each old MSE must stay within 0.01 of its warm host value. Each new MSE must stay within 0.01 of its corresponding standalone value and improve on the warm host by at least 0.05. Every comparison must pass on all five seeds. These are exploratory absolute margins. They are not confidence intervals or product qualification limits.

## Study 1

Use seeds 137, 211, 307, 401 and 503. Both variants select the top logit. Joint normalization uses all four logits. Preserved normalization uses the two host logits and only the winning added logit, if any. This restores the denominator seen during fitting. Tests verify the result independently by replaying the corresponding host or singleton. Structural controls cover immutable host weights, installation order, removal, duplicate slots, a different host and exchanged weights. The confusion matrix has true regions in rows and selected slots in columns. The diagnostic forced-slot error uses privileged labels after evaluation and is excluded from all quality decisions.

## Study 2

Use seeds 601, 701, 809, 907 and 1009. Learn three ordered cutoffs from 1,024 separate labeled examples per region by minimizing adjacent-region classification error. Compare the original cue with uniform noise ±0.08 against an additional simulated measurement of the same latent variable with independent uniform noise ±0.004. Only selection sees the alternate measurement. Evaluation uses the same fitted blocks, original features, preserved denominators and held-out examples within each pair. The two arms have equal calibration costs. This study uses additional supervision and a different selector from study 1. Its fine measurement is a hypothetical input, with no demonstrated physical source.

## Why the first cue is limiting

For the two equally weighted central intervals alone, let w = 1/3 be the width of each and h = 0.08 the noise half-width. In the overlap from −h to h the observed cue has density 1/(2w), and the posterior probability of A varies linearly from 1 to 0. The mean of p(1−p) there is 1/6. The mean squared target difference for uniform x is 1.75²/3 + 0.30². Even the conditional mean predictor therefore has expected MSE h/(6w) × (1.75²/3 + 0.30²), about 0.04443 on the two central regions. This assumes only x and the noisy cue. It describes the population, not a guarantee about a finite draw or a model with extra information.
