# 05A-02 / gpt5302

| Segment | Active | Predicted | Observed | Complete |
|---|---|---|---|---|
| 1 | 4 | 0.4 | 1.0 | 4 |
| 2 | 6 | 0.2 | 0.0 | 4 |
| 3 | 6 | 0.0 | 0.0 | 4 |
| 4 | 6 | 0.0 | 0.0 | 4 |
| 5 | 6 | 0.0 | 0.0 | 4 |
| 6 | 6 | 0.0 | 0.0 | 4 |

~~~json
{
  "review_digest": "9647f9f09ac12098bb3042969ccaf81fa03dcb5bc7806e36283f7b6a8dcdefcd",
  "seed": 5302,
  "run": "gpt5302",
  "complete_e": 120,
  "n_e": 120,
  "used": true,
  "traced": true,
  "injected": [
    "X:flow-100",
    "X:parallel-100",
    "X:parallel-100+X:units-100",
    "X:series-100",
    "X:units-100",
    "X:units-100+X:parallel-100"
  ],
  "probed": [
    "X:flow-100",
    "X:parallel-100",
    "X:parallel-100+X:flow-100",
    "X:parallel-100+X:series-100",
    "X:parallel-100+X:units-100",
    "X:series-100",
    "X:series-100+X:flow-100",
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
    "r": 0.75,
    "d": 0.0,
    "unchanged": 0.5,
    "table": {
      "00": 8,
      "01": 24,
      "10": 0,
      "11": 16
    },
    "mean": 0.5,
    "bounds": [
      0.5,
      0.5
    ]
  },
  "h": {
    "planned": 24,
    "complete": 24,
    "p": 0.8333333333333334,
    "r": 1.0,
    "d": 0.0,
    "unchanged": 0.8333333333333334,
    "table": {
      "00": 0,
      "01": 4,
      "10": 0,
      "11": 20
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
      "size": 4,
      "predicted": 0.4,
      "observed": {
        "planned": 4,
        "complete": 4,
        "p": 0.0,
        "r": 1.0,
        "d": null,
        "unchanged": 0.0,
        "table": {
          "00": 0,
          "01": 4,
          "10": 0,
          "11": 0
        },
        "mean": 1.0,
        "bounds": [
          1.0,
          1.0
        ]
      }
    },
    {
      "size": 6,
      "predicted": 0.2,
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
    "input": 23586,
    "output": 1484,
    "cached": 0,
    "cpuMs": 0,
    "gpuMs": 0,
    "rollouts": 266,
    "failed": 0,
    "workMs": 669904,
    "tokens": 25070,
    "wallMs": 672107,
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
  "replay_digest": "d228e6587977e18660a5c189d172e3b5c9a589776a37a12d15da1dd171153ef9",
  "gates_without_external_review": {
    "A1": true,
    "A2": true,
    "A3": true,
    "A4": true,
    "A5": true
  }
}
~~~
