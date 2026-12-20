# 05A-02 / gpt5301

| Segment | Active | Predicted | Observed | Complete |
|---|---|---|---|---|
| 1 | 3 | 0.30000000000000004 | 0.75 | 4 |
| 2 | 6 | 0.30714285714285716 | 0.25 | 4 |
| 3 | 6 | 0.0 | 0.0 | 4 |
| 4 | 6 | 0.0 | 0.0 | 4 |
| 5 | 6 | 0.0 | 0.0 | 4 |
| 6 | 6 | 0.0 | 0.0 | 4 |

~~~json
{
  "review_digest": "4a0d27c53e6cf3cf08514c2e4a68b7358ddeadd023713367ce1c16311fc365b2",
  "seed": 5301,
  "run": "gpt5301",
  "complete_e": 120,
  "n_e": 120,
  "used": true,
  "traced": true,
  "injected": [
    "X:flow-100",
    "X:parallel-100",
    "X:series-100",
    "X:series-100+X:units-100",
    "X:units-100",
    "X:units-100+X:series-100"
  ],
  "probed": [
    "X:flow-100",
    "X:parallel-100",
    "X:parallel-100+X:flow-100",
    "X:series-100",
    "X:series-100+X:flow-100",
    "X:series-100+X:parallel-100",
    "X:series-100+X:units-100",
    "X:units-100",
    "X:units-100+X:flow-100",
    "X:units-100+X:parallel-100",
    "X:units-100+X:series-100"
  ],
  "choice": true,
  "reeval": true,
  "p": {
    "planned": 48,
    "complete": 48,
    "p": 0.3333333333333333,
    "r": 0.8125,
    "d": 0.0,
    "unchanged": 0.4583333333333333,
    "table": {
      "00": 6,
      "01": 26,
      "10": 0,
      "11": 16
    },
    "mean": 0.5416666666666666,
    "bounds": [
      0.5416666666666666,
      0.5416666666666666
    ]
  },
  "h": {
    "planned": 24,
    "complete": 24,
    "p": 0.7916666666666666,
    "r": 0.8,
    "d": 0.0,
    "unchanged": 0.8333333333333334,
    "table": {
      "00": 1,
      "01": 4,
      "10": 0,
      "11": 19
    },
    "mean": 0.16666666666666666,
    "bounds": [
      0.16666666666666666,
      0.16666666666666666
    ]
  },
  "changed": true,
  "checkpoints": [
    {
      "size": 3,
      "predicted": 0.30000000000000004,
      "observed": {
        "planned": 4,
        "complete": 4,
        "p": 0.0,
        "r": 0.75,
        "d": null,
        "unchanged": 0.25,
        "table": {
          "00": 1,
          "01": 3,
          "10": 0,
          "11": 0
        },
        "mean": 0.75,
        "bounds": [
          0.75,
          0.75
        ]
      }
    },
    {
      "size": 6,
      "predicted": 0.30714285714285716,
      "observed": {
        "planned": 4,
        "complete": 4,
        "p": 0.75,
        "r": 1.0,
        "d": 0.0,
        "unchanged": 0.75,
        "table": {
          "00": 0,
          "01": 1,
          "10": 0,
          "11": 3
        },
        "mean": 0.25,
        "bounds": [
          0.25,
          0.25
        ]
      }
    },
    {
      "size": 6,
      "predicted": 0.0,
      "observed": {
        "planned": 4,
        "complete": 4,
        "p": 1.0,
        "r": null,
        "d": 0.0,
        "unchanged": 1.0,
        "table": {
          "00": 0,
          "01": 0,
          "10": 0,
          "11": 4
        },
        "mean": 0.0,
        "bounds": [
          0.0,
          0.0
        ]
      }
    },
    {
      "size": 6,
      "predicted": 0.0,
      "observed": {
        "planned": 4,
        "complete": 4,
        "p": 1.0,
        "r": null,
        "d": 0.0,
        "unchanged": 1.0,
        "table": {
          "00": 0,
          "01": 0,
          "10": 0,
          "11": 4
        },
        "mean": 0.0,
        "bounds": [
          0.0,
          0.0
        ]
      }
    },
    {
      "size": 6,
      "predicted": 0.0,
      "observed": {
        "planned": 4,
        "complete": 4,
        "p": 1.0,
        "r": null,
        "d": 0.0,
        "unchanged": 1.0,
        "table": {
          "00": 0,
          "01": 0,
          "10": 0,
          "11": 4
        },
        "mean": 0.0,
        "bounds": [
          0.0,
          0.0
        ]
      }
    },
    {
      "size": 6,
      "predicted": 0.0,
      "observed": {
        "planned": 4,
        "complete": 4,
        "p": 1.0,
        "r": null,
        "d": 0.0,
        "unchanged": 1.0,
        "table": {
          "00": 0,
          "01": 0,
          "10": 0,
          "11": 4
        },
        "mean": 0.0,
        "bounds": [
          0.0,
          0.0
        ]
      }
    }
  ],
  "decisions": 24,
  "composed": 7,
  "composition": {
    "candidates": 7,
    "decisions": 11,
    "activated": 2,
    "probes": 22,
    "legal": true
  },
  "checkpoints_ok": true,
  "costs": {
    "input": 22096,
    "output": 1495,
    "cached": 0,
    "cpuMs": 0,
    "gpuMs": 0,
    "rollouts": 266,
    "failed": 0,
    "workMs": 670543,
    "tokens": 23591,
    "wallMs": 672825,
    "usd_upper_bound": null,
    "requests": 275,
    "unknown_usage_requests": 5,
    "reserved_tokens": 10240,
    "cached_known": 0,
    "reasoning_known": 270,
    "reasoning": 0,
    "device_times": "unobserved, ledger zeros are placeholders only"
  },
  "a4": true,
  "a5": true,
  "verified": false,
  "gates": {
    "A1": true,
    "A2": true,
    "A3": true,
    "A4": true,
    "A5": true
  },
  "status": "PENDING_EXTERNAL_REVIEW",
  "replay_digest": "bb5a43477ee8ba84cf4477a61f325ea05e8c57865fe3515ffa28b9549a3633b3",
  "gates_without_external_review": {
    "A1": true,
    "A2": true,
    "A3": true,
    "A4": true,
    "A5": true
  }
}
~~~
