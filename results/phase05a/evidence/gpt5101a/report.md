# 05A-01 / gpt5101a

Status **BLOCKED**

| Segment | Active | Predicted | Observed | Complete |
|---|---|---|---|---|
| 1 | 2 | 0.2 | 0.5 | 4 |
| 2 | 2 | 0.0 | 0.0 | 4 |
| 3 | 2 | 0.0 | 0.0 | 4 |

~~~json
{
  "status": "BLOCKED",
  "gates": {
    "S": true,
    "L": true,
    "K": true,
    "P": true,
    "I": "PENDING_EXTERNAL_RECONCILIATION"
  },
  "summary": {
    "complete_e": 24,
    "n_e": 24,
    "used": true,
    "choice": true,
    "reeval": true,
    "p": {
      "planned": 12,
      "complete": 12,
      "p": 0.0,
      "r": 1.0,
      "d": null,
      "unchanged": 0.0,
      "table": {
        "00": 0,
        "01": 12,
        "10": 0,
        "11": 0
      },
      "mean": 1.0,
      "bounds": [
        1.0,
        1.0
      ]
    },
    "h": {
      "planned": 12,
      "complete": 12,
      "p": 0.3333333333333333,
      "r": 0.25,
      "d": 0.0,
      "unchanged": 0.8333333333333334,
      "table": {
        "00": 6,
        "01": 2,
        "10": 0,
        "11": 4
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
        "size": 2,
        "predicted": 0.2,
        "observed": {
          "planned": 4,
          "complete": 4,
          "p": 0.0,
          "r": 0.5,
          "d": null,
          "unchanged": 0.5,
          "table": {
            "00": 2,
            "01": 2,
            "10": 0,
            "11": 0
          },
          "mean": 0.5,
          "bounds": [
            0.5,
            0.5
          ]
        }
      },
      {
        "size": 2,
        "predicted": 0.0,
        "observed": {
          "planned": 4,
          "complete": 4,
          "p": 0.5,
          "r": 0.0,
          "d": 0.0,
          "unchanged": 1.0,
          "table": {
            "00": 2,
            "01": 0,
            "10": 0,
            "11": 2
          },
          "mean": 0.0,
          "bounds": [
            0.0,
            0.0
          ]
        }
      },
      {
        "size": 2,
        "predicted": 0.0,
        "observed": {
          "planned": 4,
          "complete": 4,
          "p": 0.5,
          "r": 0.0,
          "d": 0.0,
          "unchanged": 1.0,
          "table": {
            "00": 2,
            "01": 0,
            "10": 0,
            "11": 2
          },
          "mean": 0.0,
          "bounds": [
            0.0,
            0.0
          ]
        }
      }
    ],
    "costs": {
      "input": 4173,
      "output": 510,
      "cached": 0,
      "cpuMs": 0,
      "gpuMs": 0,
      "rollouts": 74,
      "failed": 0,
      "workMs": 122867,
      "tokens": 4683,
      "wallMs": 123453,
      "usd_upper_bound": null,
      "requests": 81,
      "unknown_usage_requests": 5,
      "reserved_tokens": 10240,
      "cached_known": 0,
      "reasoning_known": 76,
      "reasoning": 0,
      "device_times": "unobserved, ledger zeros are placeholders only"
    }
  },
  "software": {
    "checked": 400,
    "per_family": 100,
    "max_relative_error": 0.0,
    "disagreements": 0,
    "node": {
      "ok": true,
      "summary": [
        "# tests 37",
        "# suites 0",
        "# pass 37",
        "# fail 0",
        "# cancelled 0",
        "# skipped 0",
        "# todo 0",
        "# duration_ms 329.02801"
      ]
    },
    "python": {
      "ok": true,
      "summary": [
        "..................",
        "----------------------------------------------------------------------",
        "Ran 18 tests in 0.072s",
        "",
        "OK"
      ]
    },
    "freeze": "PASS",
    "freeze_digest": "421092488fba4e1381e45d9d55ed380a96487b8c0f1a85dc5670c4db3f9db052"
  },
  "review_digest": "4c875a83613f5d571437721923b92ea27a2bf738d00db24a4f1573f0b5810e5c"
}
~~~
