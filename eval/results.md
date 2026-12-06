# Evaluation results: rule checks

Synthetic cases: **58** (46 with planted defects, 12 clean).

| Measure | Result |
|---|---|
| Individual checks correct | 522/522 (100.0%) |
| Overall verdict correct | 58/58 (100.0%) |
| **False all-clear** (a case with a defect was marked ready) | 0/46 (0.0%) |
| False alarm (a clean case was not marked ready) | 0/12 (0.0%) |

## Detection by defect type

| Planted defect | Cases | Detected correctly |
|---|---|---|
| amount_exceeds | 6 | 6/6 |
| excluded_treatment | 6 | 6/6 |
| initial_waiting | 4 | 4/4 |
| missing_document | 6 | 6/6 |
| name_spelling | 6 | 6/6 |
| not_insured_member | 4 | 4/4 |
| notice_late | 6 | 6/6 |
| notice_missing | 4 | 4/4 |
| policy_not_active | 4 | 4/4 |
| room_rent_exceeds | 2 | 2/2 |
| specified_illness | 4 | 4/4 |
