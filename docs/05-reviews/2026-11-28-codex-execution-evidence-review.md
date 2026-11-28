---
date: 2026-11-28
agent: codex
topic: "개회·1차·2차 호출 및 실행 검증 원장"
status: draft
sources:
  - https://app.notion.com/p/426c6bd5994e81bba143f925e2dc023d
---

# 개회·1차·2차 호출 및 실행 검증 원장

## 결론

해당 시점의 검증 범위와 미확인 항목을 보존했다. 최종 판단은 회장 승인본에서 확인한다.

검증에 사용한 실행 기록별 요청·관측, 성공 여부와 자료 일치 여부를 공개용으로 옮겼다. 요청한 모델과 반환된 모델은 별개다. 실패한 호출은 투표에서 제외했다. 시간 초과 뒤 응답에 모델명이 보이는 경우에도 의견 접수로 세지 않는다.

### 1차조사-20261128/claude/chief-supplement-retry-호출.json

~~~json
{
  "company": "claude",
  "role": "chief-supplement-retry",
  "model_requested": "fable",
  "effort_requested": "max",
  "observed_model": null,
  "message_models": [],
  "ok": false,
  "error_class": "timeout",
  "seconds": 286,
  "input_sha256": "1614ba3d873ee43366edba3d323cf2244ffbac79d85b955671f421b2dd60fcb7"
}
~~~

### 1차조사-20261128/claude/chief-supplement-호출.json

~~~json
{
  "company": "claude",
  "role": "chief-supplement",
  "model_requested": "fable",
  "effort_requested": "max",
  "observed_model": null,
  "message_models": [],
  "ok": false,
  "error_class": "timeout",
  "seconds": 791,
  "input_sha256": "1d7986421f3eb24a6350d83e4690d8a1c34b986481ef78f8c3f36ba92677803c"
}
~~~

### 1차조사-20261128/claude/chief-호출.json

~~~json
{
  "company": "claude",
  "role": "chief",
  "model_requested": "fable",
  "effort_requested": "max",
  "observed_model": "claude-fable-5-2,claude-haiku-5-5",
  "message_models": [
    "claude-fable-5-2"
  ],
  "ok": true,
  "error_class": null,
  "seconds": 300,
  "input_sha256": "d71b64ecb7f503e50add57e5d4b51fb381a0aa619dd25f39f42531b15626f2ec"
}
~~~

### 1차조사-20261128/claude/market-a-호출.json

~~~json
{
  "company": "claude",
  "role": "market-a",
  "model_requested": "claude-sonnet-5-5",
  "effort_requested": "medium",
  "observed_model": "claude-haiku-5-5,claude-sonnet-5-5",
  "message_models": [
    "claude-sonnet-5-5"
  ],
  "ok": true,
  "error_class": null,
  "seconds": 53,
  "input_sha256": "907af0dfc949e032ec88267b5bcc33fa67c3dcc2f67acb64b0fdc0e4ac3d9cf1"
}
~~~

### 1차조사-20261128/claude/market-b-호출.json

~~~json
{
  "company": "claude",
  "role": "market-b",
  "model_requested": "claude-sonnet-5-5",
  "effort_requested": "medium",
  "observed_model": "claude-haiku-5-5,claude-sonnet-5-5",
  "message_models": [
    "claude-sonnet-5-5"
  ],
  "ok": true,
  "error_class": null,
  "seconds": 43,
  "input_sha256": "f8f998883860374705692a439dbbe09ecadf598b5fd5644d6d1314e299e774ad"
}
~~~

### 1차조사-20261128/claude/production-risk-호출.json

~~~json
{
  "company": "claude",
  "role": "production-risk",
  "model_requested": "claude-sonnet-5-5",
  "effort_requested": "high",
  "observed_model": "claude-haiku-5-5,claude-sonnet-5-5",
  "message_models": [
    "claude-sonnet-5-5"
  ],
  "ok": true,
  "error_class": null,
  "seconds": 56,
  "input_sha256": "d00c260fb476d3fb552c7d13d287c3bbf7870945d14d74fd4ed0bbd14416e4c3"
}
~~~

### 1차조사-20261128/gemini/chief-supplement-호출.json

~~~json
{
  "company": "gemini",
  "role": "chief-supplement",
  "model_requested": "gemini-4-argon-high",
  "effort_requested": "high",
  "observed_model": null,
  "message_models": [],
  "ok": true,
  "error_class": null,
  "seconds": 128,
  "input_sha256": "e213db1ca4af351cac0f1e5d0ae7b9dee27d91fb406b0cb3bdf562675ae77bbf"
}
~~~

### 1차조사-20261128/gemini/chief-호출.json

~~~json
{
  "company": "gemini",
  "role": "chief",
  "model_requested": "gemini-4-argon-high",
  "effort_requested": "high",
  "observed_model": null,
  "message_models": [],
  "ok": true,
  "error_class": null,
  "seconds": 119,
  "input_sha256": "2db8ec8ef7039cd4ab8626d587d661744164f37453d3d4b7eeee15f81c330926"
}
~~~

### 1차조사-20261128/gemini/market-호출.json

~~~json
{
  "company": "gemini",
  "role": "market",
  "model_requested": "gemini-3.8-flash-high",
  "effort_requested": "high",
  "observed_model": null,
  "message_models": [],
  "ok": true,
  "error_class": null,
  "seconds": 307,
  "input_sha256": "b5fe1891fbf1fb9c853b385ab3181c5db0afc655c89d63ca617a8ff3460bc58d"
}
~~~

### 1차조사-20261128/gemini/production-호출.json

~~~json
{
  "company": "gemini",
  "role": "production",
  "model_requested": "gemini-4-argon-medium",
  "effort_requested": "medium",
  "observed_model": null,
  "message_models": [],
  "ok": true,
  "error_class": null,
  "seconds": 38,
  "input_sha256": "c9bb5303ffbc4ca37d2691015ce6f8ecdd367545270f0f60a309d4e107321dd2"
}
~~~

### 1차조사-20261128/gemini/rights-호출.json

~~~json
{
  "company": "gemini",
  "role": "rights",
  "model_requested": "gemini-4-argon-high",
  "effort_requested": "high",
  "observed_model": null,
  "message_models": [],
  "ok": true,
  "error_class": null,
  "seconds": 75,
  "input_sha256": "f27e227859738f015a5baba4076cf13c142913afb621eb8246fcb08097d83376"
}
~~~

### 1차조사-20261128/실행-검증.json

~~~json
{
  "codex": {
    "main": [
      "gpt-6.2-astra",
      "xhigh"
    ],
    "finance": [
      "gpt-6.2-sol",
      "medium"
    ],
    "evidence": "각 실행 대화의 turn_context에서 모델과 강도 확인",
    "finance_sha256": "473e3703aee2f431447fc26f8d8b4383261da823d4d22ff06145e8c93549990b",
    "finance_recheck": {
      "8.99": {
        "royalty_usd": "1.66",
        "krw": 2324,
        "targets": [
          22,
          65,
          431,
          1291
        ]
      },
      "9.99": {
        "royalty_usd": "3.15",
        "krw": 4410,
        "targets": [
          12,
          35,
          227,
          681
        ]
      }
    },
    "days": [
      23,
      9,
      1,
      0
    ],
    "mixed_example": 50414
  },
  "claude": {
    "chief": {
      "request_model": "fable",
      "request_effort": "max",
      "result_bytes": 4662,
      "message_models": [
        "claude-fable-5-2"
      ],
      "effort_returned": null
    },
    "market-a": {
      "request_model": "claude-sonnet-5-5",
      "request_effort": "medium",
      "result_bytes": 3995,
      "message_models": [
        "claude-sonnet-5-5"
      ],
      "effort_returned": null
    },
    "market-b": {
      "request_model": "claude-sonnet-5-5",
      "request_effort": "medium",
      "result_bytes": 3035,
      "message_models": [
        "claude-sonnet-5-5"
      ],
      "effort_returned": null
    },
    "production-risk": {
      "request_model": "claude-sonnet-5-5",
      "request_effort": "high",
      "result_bytes": 1804,
      "message_models": [
        "claude-sonnet-5-5"
      ],
      "effort_returned": null
    }
  },
  "gemini": {
    "chief-supplement": {
      "request_model": "gemini-4-argon-high",
      "request_effort": "high",
      "result_bytes": 1213,
      "generation_display": "Gemini 4 Argon (High)"
    },
    "chief": {
      "request_model": "gemini-4-argon-high",
      "request_effort": "high",
      "result_bytes": 9871,
      "generation_display": "Gemini 4 Argon (High)"
    },
    "market": {
      "request_model": "gemini-3.8-flash-high",
      "request_effort": "high",
      "result_bytes": 5751,
      "generation_display": "Gemini 3.8 Flash (High)"
    },
    "production": {
      "request_model": "gemini-4-argon-medium",
      "request_effort": "medium",
      "result_bytes": 4140,
      "generation_display": "Gemini 4 Argon (Medium)"
    },
    "rights": {
      "request_model": "gemini-4-argon-high",
      "request_effort": "high",
      "result_bytes": 3836,
      "generation_display": "Gemini 4 Argon (High)"
    }
  },
  "grok": {
    "setting": "grok-4.7 / high",
    "observed_usage": "grok-4.7-build",
    "fast_listed_separately": "grok-4.7-build-fast",
    "staff_calls": 0,
    "official_usage_test": "https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/src/app/status_blocks.rs",
    "mapping_confirmed": false
  }
}
~~~

### 2차회의-20261128/claude-수신.json

~~~json
{
  "company": "claude",
  "requested_model": "fable",
  "requested_effort": "max",
  "reply_models": [
    "claude-fable-5-2"
  ],
  "observed_by_parser": null,
  "ok": false,
  "kind": "timeout",
  "duration": 386,
  "input_sha256": "a36bd7a476e173f8d01402f47f00a61c55ad61cd9228e337ff5e89c226e02ca7"
}
~~~

### 2차회의-20261128/claude-재시도-수신.json

~~~json
{
  "company": "claude",
  "requested_model": "claude-fable-5-2",
  "requested_effort": "max",
  "reply_models": [],
  "observed_by_parser": null,
  "ok": false,
  "kind": "timeout",
  "duration": 251,
  "input_sha256": "a36bd7a476e173f8d01402f47f00a61c55ad61cd9228e337ff5e89c226e02ca7"
}
~~~

### 2차회의-20261128/gemini-수신.json

~~~json
{
  "company": "gemini",
  "requested_model": "gemini-4-argon-high",
  "requested_effort": "high",
  "generation_display": "Gemini 4 Argon (High)",
  "reply_models": [],
  "observed_by_parser": null,
  "ok": true,
  "kind": null,
  "duration": 172,
  "input_sha256": "a36bd7a476e173f8d01402f47f00a61c55ad61cd9228e337ff5e89c226e02ca7"
}
~~~

### 간부회의-20261128/claude-보완수신.json

~~~json
{
  "provider": "claude",
  "requested_model": "fable",
  "requested_effort": "max",
  "observed_model": "claude-fable-5-2",
  "observed_effort": null,
  "ok": true,
  "error_class": null,
  "seconds": 37.6,
  "packet_sha256": "ad2d9a2bd81e1d3c4991deecfb5b71326cc248397055067be757c6763bcd6630"
}
~~~

### 간부회의-20261128/claude-수신.json

~~~json
{
  "provider": "claude",
  "requested_model": "fable",
  "requested_effort": "max",
  "observed_model": "claude-fable-5-2",
  "observed_effort": null,
  "ok": true,
  "error_class": null,
  "seconds": 170.9,
  "packet_sha256": "47388ff75f8ee5ffba7422138772c67b34698d4078c46885ac4a94736c008948"
}
~~~

### 간부회의-20261128/codex-수신.json

~~~json
{
  "provider": "codex",
  "requested_model": "gpt-6.2-astra",
  "requested_effort": "xhigh",
  "observed_model": "gpt-6.2-astra",
  "observed_effort": "xhigh",
  "ok": true,
  "staff_calls": 0,
  "external_calls": 0,
  "packet_sha256": "47388ff75f8ee5ffba7422138772c67b34698d4078c46885ac4a94736c008948"
}
~~~

### 간부회의-20261128/gemini-생성모델-확인.json

~~~json
{
  "request_model": "gemini-4-argon-high",
  "generation_display": "Gemini 4 Argon (High)",
  "generation_model": "gemini-4-argon-trial",
  "result_status": "SUCCESS"
}
~~~

### 간부회의-20261128/gemini-수신.json

~~~json
{
  "provider": "gemini",
  "requested_model": "gemini-4-argon-high",
  "requested_effort": "high",
  "observed_model": null,
  "observed_effort": null,
  "ok": true,
  "error_class": null,
  "seconds": 115.4,
  "packet_sha256": "47388ff75f8ee5ffba7422138772c67b34698d4078c46885ac4a94736c008948"
}
~~~

### 간부회의-20261128/grok-보완수신.json

~~~json
{
  "provider": "grok",
  "requested_model": "grok-4.7",
  "requested_effort": "high",
  "observed_model": "grok-4.7-build",
  "observed_effort": null,
  "ok": true,
  "error_class": null,
  "seconds": 33.2,
  "packet_sha256": "b31691d928221a0458c957515b60a6380f8ab76d0001fbbfc4f3ed88764ce896"
}
~~~

### 간부회의-20261128/grok-세션설정.json

~~~json
{
  "model": "grok-4.7",
  "effort": "high"
}
~~~

### 간부회의-20261128/grok-수신.json

~~~json
{
  "provider": "grok",
  "requested_model": "grok-4.7",
  "requested_effort": "high",
  "observed_model": "grok-4.7-build",
  "observed_effort": null,
  "ok": true,
  "error_class": null,
  "seconds": 296.7,
  "packet_sha256": "47388ff75f8ee5ffba7422138772c67b34698d4078c46885ac4a94736c008948"
}
~~~

[당시 회의 근거](https://app.notion.com/p/426c6bd5994e81bba143f925e2dc023d) · [첫 책 승인본](https://app.notion.com/p/426c6bd5994e81c0b82bdacf241b8101)
