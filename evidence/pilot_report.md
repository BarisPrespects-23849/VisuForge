# Dev pilot report (dev split; infrastructure check, never reported as results)

## gemini_light / gemini-3.5-flash-lite / image (`outputs/runs/pilot/light_image`)

- planned 27; statuses {'ok': 27}
- sessions: [{"provider_calls": 28, "written": 27, "stopped": null}]
- parse rate among answered rows: 27/27
- truncated: 0 (gate: 0)
- latency s (ok rows): p50 8.2, p95 23.7, max 29.3349
- input tokens: mean 1464
- output tokens incl. thinking: mean 2164, max 7502
- thinking tokens (ok rows): mean 2012, max 7499
- dev accuracy (infrastructure check only, NOT a result): 22/27

| task | family | status | reply tail | parsed | reference | correct |
|---|---|---|---|---|---|---|
| t_0a41f68e3836 | reach_set | ok | FINAL: TK-259, TK-379, TK-603 | ["TK-259", "TK-379", "TK-603"] | ["TK-259"] | False |
| t_0c2bada0538b | isolation | ok | FINAL: TK-162 | ["TK-162"] | [] | False |
| t_19998e55ed28 | flow | ok | FINAL: yes | true | true | True |
| t_2118edc87dba | count | ok | FINAL: 3 | 3 | 3 | True |
| t_24d33db3cf06 | reach_set | ok | FINAL: TK-580 | ["TK-580"] | ["TK-580"] | True |
| t_266679fdd054 | isolation | ok | FINAL: TK-858 | ["TK-858"] | ["TK-858"] | True |
| t_2f32975b9fb3 | count | ok | FINAL: 4 | 4 | 4 | True |
| t_5238a09ac303 | bottleneck | ok | FINAL: XV-260 | "XV-260" | "XV-260" | True |
| t_573c4c01f47f | route_gates | ok | FINAL: XV-995, XV-404, P-652 | ["XV-995", "XV-404", "P-652"] | ["XV-995", "XV-404", "P-652"] | True |
| t_5aef46fb8d67 | flow | ok | FINAL: no | false | false | True |
| t_5ea94e5ba8ee | bottleneck | ok | FINAL: XV-391 | "XV-391" | "XV-391" | True |
| t_6b92724e2452 | isolation | ok | FINAL: none | [] | ["TK-671"] | False |
| t_7afc8e446f45 | isolation | ok | FINAL: TK-821 | ["TK-821"] | ["TK-821"] | True |
| t_8163923914bc | count | ok | FINAL: 1 | 1 | 1 | True |
| t_82d008627e3c | reach_set | ok | FINAL: TK-858 | ["TK-858"] | ["TK-858"] | True |
| t_8afa48c5ef3d | isolation | ok | FINAL: TK-188 | ["TK-188"] | ["TK-188"] | True |
| t_9749846e792d | isolation | ok | FINAL: none | [] | ["TK-821"] | False |
| t_9bed16594152 | route_gates | ok | FINAL: XV-524, XV-958, XV-249 | ["XV-524", "XV-958", "XV-249"] | ["XV-524", "XV-958", "XV-249"] | True |
| t_9f6464a4e07e | isolation | ok | FINAL: none | [] | [] | True |
| t_add5f3bfafe8 | reach_set | ok | FINAL: TK-141, TK-441 | ["TK-141", "TK-441"] | ["TK-141", "TK-441"] | True |
| t_bde6678c4e60 | route_gates | ok | FINAL: XV-398, XV-237 | ["XV-398", "XV-237"] | ["XV-398", "XV-237"] | True |
| t_c3f5b615b6a4 | flow | ok | FINAL: no | false | false | True |
| t_cef0b557792d | isolation | ok | FINAL: none | [] | [] | True |
| t_d56eba9b4a4f | flow | ok | FINAL: no | false | false | True |
| t_f434d4dcc78f | flow | ok | FINAL: yes | true | true | True |
| t_f963b1555ff4 | isolation | ok | FINAL: none | [] | [] | True |
| t_faca2a18438f | reach_set | ok | FINAL: TK-580 | ["TK-580"] | ["TK-580", "TK-684"] | False |

## gemini_strong / gemini-4-hydrogen / image (`outputs/runs/pilot/strong_image`)

- planned 27; statuses {'api_error': 5, 'missing': 21, 'ok': 1}
- sessions: [{"provider_calls": 22, "written": 6, "stopped": {"at_task": "t_2f32975b9fb3", "quota_id": "GenerateRequestsPerDayPerProjectPerModel-FreeTier", "quota_value": "20", "reason": "quota_exhausted"}}]
- parse rate among answered rows: 1/1
- truncated: 0 (gate: 0)
- latency s (ok rows): p50 6.0, p95 6.0, max 6.0208
- input tokens: mean 1497
- output tokens incl. thinking: mean 364, max 364
- thinking tokens (ok rows): mean 310, max 310
- dev accuracy (infrastructure check only, NOT a result): 1/27

| task | family | status | reply tail | parsed | reference | correct |
|---|---|---|---|---|---|---|
| t_0a41f68e3836 | reach_set | ok | FINAL: TK-259 | ["TK-259"] | ["TK-259"] | True |
| t_0c2bada0538b | isolation | api_error | APIError: server error 503 | null | [] | False |
| t_19998e55ed28 | flow | api_error | APIError: server error 503 | null | true | False |
| t_2118edc87dba | count | api_error | APIError: server error 503 | null | 3 | False |
| t_24d33db3cf06 | reach_set | api_error | APIError: server error 503 | null | ["TK-580"] | False |
| t_266679fdd054 | isolation | api_error | APIError: server error 503 | null | ["TK-858"] | False |
| t_2f32975b9fb3 | count | missing |  | null | 4 | False |
| t_5238a09ac303 | bottleneck | missing |  | null | "XV-260" | False |
| t_573c4c01f47f | route_gates | missing |  | null | ["XV-995", "XV-404", "P-652"] | False |
| t_5aef46fb8d67 | flow | missing |  | null | false | False |
| t_5ea94e5ba8ee | bottleneck | missing |  | null | "XV-391" | False |
| t_6b92724e2452 | isolation | missing |  | null | ["TK-671"] | False |
| t_7afc8e446f45 | isolation | missing |  | null | ["TK-821"] | False |
| t_8163923914bc | count | missing |  | null | 1 | False |
| t_82d008627e3c | reach_set | missing |  | null | ["TK-858"] | False |
| t_8afa48c5ef3d | isolation | missing |  | null | ["TK-188"] | False |
| t_9749846e792d | isolation | missing |  | null | ["TK-821"] | False |
| t_9bed16594152 | route_gates | missing |  | null | ["XV-524", "XV-958", "XV-249"] | False |
| t_9f6464a4e07e | isolation | missing |  | null | [] | False |
| t_add5f3bfafe8 | reach_set | missing |  | null | ["TK-141", "TK-441"] | False |
| t_bde6678c4e60 | route_gates | missing |  | null | ["XV-398", "XV-237"] | False |
| t_c3f5b615b6a4 | flow | missing |  | null | false | False |
| t_cef0b557792d | isolation | missing |  | null | [] | False |
| t_d56eba9b4a4f | flow | missing |  | null | false | False |
| t_f434d4dcc78f | flow | missing |  | null | true | False |
| t_f963b1555ff4 | isolation | missing |  | null | [] | False |
| t_faca2a18438f | reach_set | missing |  | null | ["TK-580", "TK-684"] | False |

## gemini_light / gemini-3.5-flash-lite / image (`outputs/runs/pilot2/light_image`)

- planned 27; statuses {'api_error': 1, 'ok': 26}
- sessions: [{"provider_calls": 27, "written": 27, "stopped": null}]
- parse rate among answered rows: 26/26
- truncated: 0 (gate: 0)
- latency s (ok rows): p50 7.0, p95 23.6, max 36.7741
- input tokens: mean 1464
- output tokens incl. thinking: mean 2545, max 14148
- thinking tokens (ok rows): mean 2365, max 14141
- dev accuracy (infrastructure check only, NOT a result): 21/27

| task | family | status | reply tail | parsed | reference | correct |
|---|---|---|---|---|---|---|
| t_0a41f68e3836 | reach_set | ok | FINAL: TK-259, TK-379, TK-603 | ["TK-259", "TK-379", "TK-603"] | ["TK-259"] | False |
| t_0c2bada0538b | isolation | ok | FINAL: TK-162 | ["TK-162"] | [] | False |
| t_19998e55ed28 | flow | ok | FINAL: yes | true | true | True |
| t_2118edc87dba | count | ok | FINAL: 3 | 3 | 3 | True |
| t_24d33db3cf06 | reach_set | ok | FINAL: TK-580 | ["TK-580"] | ["TK-580"] | True |
| t_266679fdd054 | isolation | ok | FINAL: TK-858 | ["TK-858"] | ["TK-858"] | True |
| t_2f32975b9fb3 | count | ok | FINAL: 4 | 4 | 4 | True |
| t_5238a09ac303 | bottleneck | ok | FINAL: XV-839 | "XV-839" | "XV-260" | False |
| t_573c4c01f47f | route_gates | ok | FINAL: XV-995, XV-404, P-652 | ["XV-995", "XV-404", "P-652"] | ["XV-995", "XV-404", "P-652"] | True |
| t_5aef46fb8d67 | flow | ok | FINAL: no | false | false | True |
| t_5ea94e5ba8ee | bottleneck | ok | FINAL: XV-391 | "XV-391" | "XV-391" | True |
| t_6b92724e2452 | isolation | ok | FINAL: none | [] | ["TK-671"] | False |
| t_7afc8e446f45 | isolation | ok | FINAL: TK-821 | ["TK-821"] | ["TK-821"] | True |
| t_8163923914bc | count | ok | FINAL: 1 | 1 | 1 | True |
| t_82d008627e3c | reach_set | ok | FINAL: TK-858 | ["TK-858"] | ["TK-858"] | True |
| t_8afa48c5ef3d | isolation | ok | FINAL: TK-188 | ["TK-188"] | ["TK-188"] | True |
| t_9749846e792d | isolation | api_error | APIError: server error 503 | null | ["TK-821"] | False |
| t_9bed16594152 | route_gates | ok | FINAL: XV-524, XV-958, XV-249 | ["XV-524", "XV-958", "XV-249"] | ["XV-524", "XV-958", "XV-249"] | True |
| t_9f6464a4e07e | isolation | ok | FINAL: none | [] | [] | True |
| t_add5f3bfafe8 | reach_set | ok | FINAL: TK-441, TK-141 | ["TK-141", "TK-441"] | ["TK-141", "TK-441"] | True |
| t_bde6678c4e60 | route_gates | ok | FINAL: XV-398, XV-213, XV-237 | ["XV-398", "XV-213", "XV-237"] | ["XV-398", "XV-237"] | False |
| t_c3f5b615b6a4 | flow | ok | FINAL: no | false | false | True |
| t_cef0b557792d | isolation | ok | FINAL: none | [] | [] | True |
| t_d56eba9b4a4f | flow | ok | FINAL: no | false | false | True |
| t_f434d4dcc78f | flow | ok | FINAL: yes | true | true | True |
| t_f963b1555ff4 | isolation | ok | FINAL: none | [] | [] | True |
| t_faca2a18438f | reach_set | ok | FINAL: TK-580, TK-684 | ["TK-580", "TK-684"] | ["TK-580", "TK-684"] | True |

## gemini_light / gemini-3.5-flash-lite / image (`outputs/runs/pilot3/light_image`)

- planned 27; statuses {'ok': 27}
- sessions: [{"provider_calls": 20, "written": 20, "stopped": null}]
- parse rate among answered rows: 27/27
- truncated: 0 (gate: 0)
- latency s (ok rows): p50 11.7, p95 24.7, max 25.3906
- input tokens: mean 1464
- output tokens incl. thinking: mean 2244, max 5702
- thinking tokens (ok rows): mean 2064, max 5438
- dev accuracy (infrastructure check only, NOT a result): 23/27

| task | family | status | reply tail | parsed | reference | correct |
|---|---|---|---|---|---|---|
| t_0a41f68e3836 | reach_set | ok | FINAL: TK-259, TK-379, TK-603 | ["TK-259", "TK-379", "TK-603"] | ["TK-259"] | False |
| t_0c2bada0538b | isolation | ok | FINAL: none | [] | [] | True |
| t_19998e55ed28 | flow | ok | FINAL: yes | true | true | True |
| t_2118edc87dba | count | ok | FINAL: 3 | 3 | 3 | True |
| t_24d33db3cf06 | reach_set | ok | FINAL: TK-580 | ["TK-580"] | ["TK-580"] | True |
| t_266679fdd054 | isolation | ok | FINAL: TK-858 | ["TK-858"] | ["TK-858"] | True |
| t_2f32975b9fb3 | count | ok | FINAL: 4 | 4 | 4 | True |
| t_5238a09ac303 | bottleneck | ok | FINAL: XV-260 | "XV-260" | "XV-260" | True |
| t_573c4c01f47f | route_gates | ok | FINAL: XV-995, P-652 | ["XV-995", "P-652"] | ["XV-995", "XV-404", "P-652"] | False |
| t_5aef46fb8d67 | flow | ok | FINAL: no | false | false | True |
| t_5ea94e5ba8ee | bottleneck | ok | FINAL: XV-391 | "XV-391" | "XV-391" | True |
| t_6b92724e2452 | isolation | ok | FINAL: none | [] | ["TK-671"] | False |
| t_7afc8e446f45 | isolation | ok | FINAL: TK-821 | ["TK-821"] | ["TK-821"] | True |
| t_8163923914bc | count | ok | FINAL: 1 | 1 | 1 | True |
| t_82d008627e3c | reach_set | ok | FINAL: TK-858 | ["TK-858"] | ["TK-858"] | True |
| t_8afa48c5ef3d | isolation | ok | FINAL: TK-188 | ["TK-188"] | ["TK-188"] | True |
| t_9749846e792d | isolation | ok | FINAL: none | [] | ["TK-821"] | False |
| t_9bed16594152 | route_gates | ok | FINAL: XV-524, XV-958, XV-249 | ["XV-524", "XV-958", "XV-249"] | ["XV-524", "XV-958", "XV-249"] | True |
| t_9f6464a4e07e | isolation | ok | FINAL: none | [] | [] | True |
| t_add5f3bfafe8 | reach_set | ok | FINAL: TK-141, TK-441 | ["TK-141", "TK-441"] | ["TK-141", "TK-441"] | True |
| t_bde6678c4e60 | route_gates | ok | FINAL: XV-398, XV-237 | ["XV-398", "XV-237"] | ["XV-398", "XV-237"] | True |
| t_c3f5b615b6a4 | flow | ok | FINAL: no | false | false | True |
| t_cef0b557792d | isolation | ok | FINAL: none | [] | [] | True |
| t_d56eba9b4a4f | flow | ok | FINAL: no | false | false | True |
| t_f434d4dcc78f | flow | ok | FINAL: yes | true | true | True |
| t_f963b1555ff4 | isolation | ok | FINAL: none | [] | [] | True |
| t_faca2a18438f | reach_set | ok | FINAL: TK-580, TK-684 | ["TK-580", "TK-684"] | ["TK-580", "TK-684"] | True |

