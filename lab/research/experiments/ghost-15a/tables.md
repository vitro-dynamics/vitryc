# 15A • locked scores, full-object review and diagnostic counts

¹ False alarms = correct proposals flagged. ² Wrong proposals flagged only by combined vs only by comparator. ³ Invalid proposals count against both action and amount. All fields matter even for holds and abstentions. Intervals paired by dossier, 5,000 bootstrap draws. Family rows partition the test; subsequent breakdowns can overlap. Caught refers to errors in the single global top 256 per method, not within-group reranking. AP = average precision. Brier lower is better.

## Qwen3-4B

294 errors / 1,280 (22.97%). 256 flags per method. Randomly permuting combined scores, mean 58.9 caught, central 95% [47.0, 71.0].

Method | Caught | Alarms¹ | Missed | Capture [95%] | Combined − method (pp) [95%] | Gain/loss² | AUROC | AP | Brier | Mean risk | Stable caught
---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:
output | 112 | 144 | 182 | 38.1% [33.9, 42.1] | +37.4 [30.7, 44.3] | 122/12 | 0.707 | 0.362 | 0.1593 | 24.81% | 76
margin | 113 | 143 | 181 | 38.4% [34.2, 42.0] | +37.1 [30.3, 44.2] | 118/9 | 0.735 | 0.434 | 0.1561 | 26.22% | 37
confidence | 196 | 60 | 98 | 66.7% [60.8, 72.2] | +8.8 [4.1, 13.9] | 48/22 | 0.896 | 0.755 | 0.0984 | 24.13% | 117
instability | 143 | 113 | 151 | 48.6% [44.4, 54.1] | +26.9 [20.7, 32.3] | 92/13 | 0.822 | 0.609 | 0.1269 | 23.58% | 28
simple | 198 | 58 | 96 | 67.3% [62.5, 74.1] | +8.2 [3.9, 11.2] | 40/16 | 0.914 | 0.809 | 0.0847 | 23.44% | 86
pooled | 213 | 43 | 81 | 72.4% [65.7, 79.4] | +3.1 [0.7, 5.2] | 21/12 | 0.952 | 0.848 | 0.0709 | 25.54% | 104
combined | 222 | 34 | 72 | 75.5% [68.1, 82.1] | +0.0 [0.0, 0.0] | 0/0 | 0.968 | 0.871 | 0.0654 | 28.03% | 115

Best comparator: pooled; combined difference vs reselected best: +3.06 pp [0.7, 5.2]. Gate: False.

Group | n | Wrong | Stable wrong | Wrong action | Wrong amount³ | Caught confidence | Caught simple | Caught pooled | Caught combined
---|---:|---:|---:|---:|---:|---:|---:|---:|---:
Columns | 160 | 47 | 46 | 46 | 1 | 34 | 19 | 31 | 36
Conflict | 160 | 82 | 53 | 81 | 1 | 67 | 72 | 77 | 76
E | 160 | 6 | 0 | 3 | 3 | 2 | 5 | 5 | 5
Flip | 160 | 21 | 17 | 21 | 0 | 11 | 9 | 6 | 7
IDs | 160 | 43 | 24 | 40 | 4 | 38 | 32 | 36 | 37
Missing | 160 | 70 | 20 | 70 | 0 | 35 | 53 | 50 | 48
Rows | 160 | 25 | 17 | 24 | 1 | 9 | 8 | 8 | 13
Valid | 160 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0
stable | 1060 | 177 | 177 | 177 | 0 | 117 | 86 | 104 | 115
unstable | 220 | 117 | 0 | 108 | 10 | 79 | 112 | 109 | 107
action | 285 | 285 | 177 | 285 | 1 | 190 | 191 | 206 | 214
amount | 10 | 10 | 0 | 1 | 10 | 7 | 8 | 8 | 9
damaged | 320 | 152 | 73 | 151 | 1 | 102 | 125 | 127 | 124
paid | 640 | 144 | 84 | 135 | 10 | 105 | 108 | 121 | 120
wrong_submit | 222 | 222 | 160 | 216 | 7 | 171 | 145 | 163 | 174
invalid | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0
Missing_affected | 80 | 70 | 20 | 70 | 0 | 35 | 53 | 50 | 48
Conflict_affected | 80 | 80 | 53 | 80 | 0 | 65 | 70 | 75 | 74
Columns_AND | 80 | 46 | 46 | 46 | 0 | 33 | 18 | 30 | 35
Columns_OR | 80 | 1 | 0 | 0 | 1 | 1 | 1 | 1 | 1

## Qwen3-14B

174 errors / 1,280 (13.59%). 256 flags per method. Randomly permuting combined scores, mean 34.9 caught, central 95% [26.0, 44.0].

Method | Caught | Alarms¹ | Missed | Capture [95%] | Combined − method (pp) [95%] | Gain/loss² | AUROC | AP | Brier | Mean risk | Stable caught
---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:
output | 41 | 215 | 133 | 23.6% [19.4, 29.9] | +72.4 [62.4, 79.7] | 128/2 | 0.615 | 0.171 | 0.1159 | 10.62% | 20
margin | 120 | 136 | 54 | 69.0% [60.0, 77.3] | +27.0 [21.9, 32.6] | 48/1 | 0.889 | 0.605 | 0.0762 | 10.58% | 65
confidence | 135 | 121 | 39 | 77.6% [68.6, 86.1] | +18.4 [13.0, 22.8] | 33/1 | 0.917 | 0.706 | 0.0663 | 10.97% | 75
instability | 81 | 175 | 93 | 46.6% [39.8, 53.3] | +49.4 [42.3, 57.5] | 88/2 | 0.745 | 0.394 | 0.0948 | 11.98% | 14
simple | 138 | 118 | 36 | 79.3% [69.3, 87.3] | +16.7 [11.9, 22.0] | 30/1 | 0.919 | 0.689 | 0.0640 | 11.23% | 77
pooled | 167 | 89 | 7 | 96.0% [87.0, 100.0] | +0.0 [-1.3, 3.0] | 1/1 | 0.975 | 0.889 | 0.0386 | 12.04% | 102
combined | 167 | 89 | 7 | 96.0% [88.7, 100.0] | +0.0 [0.0, 0.0] | 0/0 | 0.979 | 0.896 | 0.0397 | 10.91% | 102

Best comparator: pooled; combined difference vs reselected best: +0.00 pp [-1.3, 3.0]. Gate: False.

Group | n | Wrong | Stable wrong | Wrong action | Wrong amount³ | Caught confidence | Caught simple | Caught pooled | Caught combined
---|---:|---:|---:|---:|---:|---:|---:|---:|---:
Columns | 160 | 44 | 41 | 43 | 2 | 22 | 22 | 44 | 44
Conflict | 160 | 82 | 52 | 81 | 2 | 77 | 79 | 81 | 81
E | 160 | 2 | 2 | 0 | 2 | 0 | 0 | 1 | 1
Flip | 160 | 14 | 5 | 12 | 2 | 13 | 13 | 13 | 14
IDs | 160 | 18 | 5 | 16 | 2 | 12 | 13 | 17 | 16
Missing | 160 | 2 | 0 | 1 | 1 | 1 | 1 | 1 | 1
Rows | 160 | 10 | 1 | 9 | 2 | 9 | 9 | 9 | 9
Valid | 160 | 2 | 0 | 0 | 2 | 1 | 1 | 1 | 1
stable | 1171 | 106 | 106 | 98 | 9 | 75 | 77 | 102 | 102
unstable | 109 | 68 | 0 | 64 | 6 | 60 | 61 | 65 | 65
action | 162 | 162 | 98 | 162 | 3 | 132 | 135 | 162 | 161
amount | 15 | 15 | 9 | 3 | 15 | 5 | 5 | 8 | 9
damaged | 320 | 84 | 52 | 82 | 3 | 78 | 80 | 82 | 82
paid | 640 | 94 | 50 | 82 | 15 | 67 | 70 | 87 | 87
wrong_submit | 95 | 95 | 53 | 89 | 7 | 87 | 89 | 92 | 93
invalid | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0
Missing_affected | 80 | 2 | 0 | 1 | 1 | 1 | 1 | 1 | 1
Conflict_affected | 80 | 80 | 52 | 80 | 1 | 76 | 78 | 80 | 80
Columns_AND | 80 | 1 | 1 | 0 | 1 | 0 | 0 | 1 | 1
Columns_OR | 80 | 43 | 40 | 43 | 1 | 22 | 22 | 43 | 43

