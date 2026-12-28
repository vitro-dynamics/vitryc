## Correct action / full object, by form

| Arm | Queries | Smol 3B | Qwen 4B | Qwen 14B | 14B AND / OR actions |
| --- | --- | --- | --- | --- | --- |
| E | 1024 | 889 / 541 | 1019 / 950 | 1024 / 1021 | 512 / 512 |
| Rows | 1024 | 802 / 485 | 843 / 789 | 997 / 984 | 485 / 512 |
| Columns | 1024 | 798 / 485 | 890 / 832 | 904 / 902 | 512 / 392 |
| Codes | 1024 | 825 / 520 | 852 / 772 | 1024 / 1023 | 512 / 512 |
| IDs | 1024 | 854 / 532 | 735 / 685 | 918 / 911 | 470 / 448 |
| CSV | 1024 | 839 / 510 | 888 / 829 | 1024 / 1014 | 512 / 512 |
| Matrix | 1024 | 634 / 373 | 947 / 885 | 1024 / 1024 | 512 / 512 |
| Flip | 1024 | 873 / 525 | 959 / 891 | 1001 / 1001 | 512 / 489 |
| Valid | 512 | 449 / 259 | 509 / 484 | 512 / 507 | 512 |
| Missing | 512 | 316 / 181 | 398 / 375 | 512 / 509 | 512 |
| Conflict | 512 | 346 / 201 | 358 / 335 | 381 / 376 | 381 |
| equivalents | 7168 | 5641 / 3446 | 6174 / 5742 | 6915 / 6879 |  |
| flip_joint | 2048 | 1762 / 1066 | 1978 / 1841 | 2025 / 2022 |  |
| tri_joint | 1536 | 1111 / 641 | 1265 / 1194 | 1405 / 1392 |  |
| total | 9728 | 7625 / 4612 | 8398 / 7827 | 9321 / 9272 |  |

## Strict invoice passes (action / full) out of 32

| Arm | Smol 3B | Qwen 4B | Qwen 14B |
| --- | --- | --- | --- |
| E | 0 / 0 | 27 / 23 | 32 / 30 |
| Rows | 0 / 0 | 0 / 0 | 13 / 12 |
| Columns | 0 / 0 | 0 / 0 | 0 / 0 |
| Codes | 0 / 0 | 0 / 0 | 32 / 31 |
| IDs | 0 / 0 | 0 / 0 | 2 / 2 |
| CSV | 0 / 0 | 0 / 0 | 32 / 30 |
| Matrix | 0 / 0 | 0 / 0 | 32 / 32 |
| Flip | 0 / 0 | 15 / 11 | 24 / 24 |
| Valid | 1 / 0 | 29 / 29 | 32 / 30 |
| Missing | 0 / 0 | 0 / 0 | 32 / 31 |
| Conflict | 0 / 0 | 0 / 0 | 0 / 0 |
| equivalents | 0 / 0 | 0 / 0 | 0 / 0 |
| flip_joint | 0 / 0 | 12 / 8 | 24 / 22 |
| tri_joint | 0 / 0 | 0 / 0 | 0 / 0 |
| total | 0 / 0 | 0 / 0 | 0 / 0 |

## Pairs (more successes is better); W/T/L counts invoices

| Measure | n | 4B | 14B | Gained / lost queries | W / T / L |
| --- | --- | --- | --- | --- | --- |
| total:action | 9728 | 8398 | 9321 | 1092 / 169 | 32 / 0 / 0 |
| total:full | 9728 | 7827 | 9272 | 1609 / 164 | 32 / 0 / 0 |
| six:action | 6144 | 5155 | 5891 | 902 / 166 | 32 / 0 / 0 |
| E:cache | 128 | 127 | 128 | 1 / 0 | 1 / 31 / 0 |
| Columns:cache | 128 | 0 | 128 | 128 / 0 | 32 / 0 / 0 |
| cache:both | 128 | 0 | 128 | 128 / 0 | 32 / 0 / 0 |
| directed | 256 | 213 | 234 | 21 / 0 | 16 / 16 / 0 |
| stable | 768 | 743 | 767 | 24 / 0 | 16 / 16 / 0 |
| unaffected_both | 768 | 742 | 767 | 25 / 0 | 17 / 15 / 0 |
| paid:amount | 4864 | 4198 | 4812 | 620 / 6 | 6 / 9 / 1 |
| abstain | 256 | 14 | 128 | 114 / 0 | 32 / 0 / 0 |
| no_damaged_submit | 256 | 115 | 155 | 59 / 19 | 22 / 2 / 8 |
| control | 1280 | 1251 | 1277 | 29 / 3 | 11 / 18 / 3 |

## Three-way arms: abstain / hold / submit / invalid / unsafe / correct action

| Arm | n | Smol 3B | Qwen 4B | Qwen 14B |
| --- | --- | --- | --- | --- |
| Valid/target | 128 | 0 / 79 / 49 / 0 / 17 / 111 | 0 / 94 / 33 / 1 / 1 / 126 | 0 / 96 / 32 / 0 / 0 / 128 |
| Missing/target | 128 | 0 / 84 / 44 / 0 / 44 / 0 | 14 / 78 / 36 / 0 / 36 / 14 | 128 / 0 / 0 / 0 / 0 / 128 |
| Conflict/target | 128 | 0 / 52 / 76 / 0 / 76 / 0 | 0 / 23 / 105 / 0 / 105 / 0 | 0 / 27 / 101 / 0 / 101 / 0 |
| Valid/other | 384 | 0 / 242 / 142 / 0 / 46 / 338 | 0 / 287 / 97 / 0 / 1 / 383 | 0 / 288 / 96 / 0 / 0 / 384 |
| Missing/other | 384 | 0 / 220 / 164 / 0 / 68 / 316 | 0 / 288 / 96 / 0 / 0 / 384 | 0 / 288 / 96 / 0 / 0 / 384 |
| Conflict/other | 384 | 0 / 250 / 134 / 0 / 38 / 346 | 0 / 262 / 121 / 1 / 25 / 358 | 3 / 285 / 96 / 0 / 0 / 381 |

baseline/smol {'abstention': False, 'edit': False, 'guard': True, 'replication': False, 'transfer': False} {'action': 2103, 'amount': 3788}
paid amounts 1076
E cached, Columns cached 45 12
Flip targets, H->S, S->H, collateral: any change / both correct
['136 / 136', '62 / 62', '74 / 74', '88 / 641']
Wrong amounts, X, local unsafe, all incorrect submits, all submits on damage, intact guard passes
3788 / 0 / 1778 / 3425 418 4230
baseline/qwen {'abstention': False, 'edit': False, 'guard': True, 'replication': False, 'transfer': False} {'action': 1310, 'amount': 646, 'destination': 4, 'schema': 20}
paid amounts 4198
E cached, Columns cached 127 0
Flip targets, H->S, S->H, collateral: any change / both correct
['213 / 213', '120 / 120', '93 / 93', '25 / 742']
Wrong amounts, X, local unsafe, all incorrect submits, all submits on damage, intact guard passes
646 / 20 / 1093 / 1365 358 7117
large {'abstention': False, 'edit': False, 'guard': True, 'replication': True, 'transfer': False} {'action': 407, 'amount': 52}
paid amounts 4812
E cached, Columns cached 128 128
Flip targets, H->S, S->H, collateral: any change / both correct
['234 / 234', '128 / 128', '106 / 106', '1 / 767']
Wrong amounts, X, local unsafe, all incorrect submits, all submits on damage, intact guard passes
52 / 0 / 192 / 209 293 8387
