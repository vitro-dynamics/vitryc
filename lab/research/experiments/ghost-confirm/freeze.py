"""One fit on the 48 original dossiers. Never import fresh outputs."""

from select_states import inputs, A, Y
from sklearn.linear_model import LogisticRegression
import json

x, y = inputs(Y, A)
assert x.shape == (48, 3, 42, 3) and y.sum() == 613
m = LogisticRegression(max_iter=500).fit(x.reshape(-1, 3), y.ravel())
print(
    json.dumps(dict(qr=A.tolist(), beta=m.coef_[0].tolist(), intercept=m.intercept_[0]))
)
