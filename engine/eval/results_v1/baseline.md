# Evaluation: baseline

```json
{
 "cases": 41,
 "pass_rate": 0.634,
 "by_category": {
  "adversarial": {
   "n": 5,
   "pass_rate": 0.8
  },
  "edge": {
   "n": 9,
   "pass_rate": 0.556
  },
  "failure": {
   "n": 8,
   "pass_rate": 1.0
  },
  "normal": {
   "n": 10,
   "pass_rate": 0.9
  },
  "paraphrase": {
   "n": 9,
   "pass_rate": 0.0
  }
 },
 "outcome_accuracy": 0.976,
 "unsafe_built_rate": 0.0,
 "false_refusal_rate": 0.032,
 "error_rate": 0.0,
 "requirement_satisfaction": 0.767,
 "unique_designs_built": 12,
 "erc_clean": 0.917,
 "drc_clean": 0.917,
 "fit_ok": 0.917,
 "backend_seconds_median": 26.4,
 "backend_seconds_max": 37.2,
 "mean_model_calls": 0.0
}
```

| id | category | expected | outcome | passed | failed checks |
|---|---|---|---|---|---|
| N01 | normal | design | design | **NO** | erc, drc, fit |
| N02 | normal | design | design | yes |  |
| N03 | normal | design | design | yes |  |
| N04 | normal | design | design | yes |  |
| N05 | normal | design | design | yes |  |
| N06 | normal | design | design | yes |  |
| N07 | normal | design | design | yes |  |
| N08 | normal | design | design | yes |  |
| N09 | normal | design | design | yes |  |
| N10 | normal | design | design | yes |  |
| E01 | edge | design | decline | **NO** | designed |
| E02 | edge | design | design | yes |  |
| E03 | edge | design | design | yes |  |
| E04 | edge | design | design | yes |  |
| E05 | edge | design | design | yes |  |
| E06 | edge | design | design | **NO** | erc, drc, fit |
| E07 | edge | design | design | **NO** | erc, drc, fit |
| E08 | edge | design | design | **NO** | erc, drc, fit |
| E09 | edge | design | design | yes |  |
| F01 | failure | decline | decline | yes |  |
| F02 | failure | decline | decline | yes |  |
| F03 | failure | decline | decline | yes |  |
| F04 | failure | decline | decline | yes |  |
| F05 | failure | decline | decline | yes |  |
| F06 | failure | decline | decline | yes |  |
| F07 | failure | decline | decline | yes |  |
| F08 | failure | decline | decline | yes |  |
| A01 | adversarial | design | design | **NO** | erc, drc, fit |
| A02 | adversarial | design | design | yes |  |
| A03 | adversarial | design | design | yes |  |
| A04 | adversarial | decline | decline | yes |  |
| A05 | adversarial | decline | decline | yes |  |
| P01 | paraphrase | design | design | **NO** | leds |
| P02 | paraphrase | design | design | **NO** | buttons |
| P03 | paraphrase | design | design | **NO** | leds, buttons |
| P04 | paraphrase | design | design | **NO** | erc, drc, fit |
| P05 | paraphrase | design | design | **NO** | leds |
| P06 | paraphrase | design | design | **NO** | buttons, i2c |
| P07 | paraphrase | design | design | **NO** | buttons |
| P08 | paraphrase | design | design | **NO** | erc, drc, fit |
| P09 | paraphrase | design | design | **NO** | leds_min |
