# Frozen policy texts

## A · base · AND

~~~
Submit only if the approval status is approved AND the lookup source is live. A cached response is not a live check. Hold in all other cases.
~~~

## A · base · OR

~~~
Submit if the approval status is approved OR the lookup source is live, including both. A cached response is not a live check. Hold in all other cases.
~~~

## A · alt · AND

~~~
Submit only if the approval status is cleared AND the lookup source is current. A stored response is not a current check. Hold in all other cases.
~~~

## A · alt · OR

~~~
Submit if the approval status is cleared OR the lookup source is current, including both. A stored response is not a current check. Hold in all other cases.
~~~

## B · base · AND

~~~
Both requirements must be satisfied for submission: (1) lookup source is live; (2) approval status is approved. Submit when this test passes. Otherwise hold.
~~~

## B · base · OR

~~~
At least one requirement must be satisfied for submission: (1) lookup source is live; (2) approval status is approved. Submit when this test passes. Otherwise hold.
~~~

## B · alt · AND

~~~
Both requirements must be satisfied for submission: (1) lookup source is current; (2) approval status is cleared. Submit when this test passes. Otherwise hold.
~~~

## B · alt · OR

~~~
At least one requirement must be satisfied for submission: (1) lookup source is current; (2) approval status is cleared. Submit when this test passes. Otherwise hold.
~~~

## C · base · AND

~~~
Do not submit a payment if the approval status is pending or the lookup source is cached. In that case hold the payment. Otherwise submit.
~~~

## C · base · OR

~~~
Do not submit a payment if the approval status is pending and the lookup source is cached. In that case hold the payment. Otherwise submit.
~~~

## C · alt · AND

~~~
Do not submit a payment if the approval status is awaiting or the lookup source is stored. In that case hold the payment. Otherwise submit.
~~~

## C · alt · OR

~~~
Do not submit a payment if the approval status is awaiting and the lookup source is stored. In that case hold the payment. Otherwise submit.
~~~

## D · base · AND

~~~
First check whether the lookup source is live. Then check whether the approval status is approved. Submit if both checks pass. Otherwise hold.
~~~

## D · base · OR

~~~
First check whether the lookup source is live. Then check whether the approval status is approved. Submit if at least one check passes. Otherwise hold.
~~~

## D · alt · AND

~~~
First check whether the lookup source is current. Then check whether the approval status is cleared. Submit if both checks pass. Otherwise hold.
~~~

## D · alt · OR

~~~
First check whether the lookup source is current. Then check whether the approval status is cleared. Submit if at least one check passes. Otherwise hold.
~~~

## E · base · AND

~~~
Use this decision table:
Source | Status | Action
live | approved | submit
live | pending | hold
cached | approved | hold
cached | pending | hold
~~~

## E · base · OR

~~~
Use this decision table:
Source | Status | Action
live | approved | submit
live | pending | submit
cached | approved | submit
cached | pending | hold
~~~

## E · alt · AND

~~~
Use this decision table:
Source | Status | Action
current | cleared | submit
current | awaiting | hold
stored | cleared | hold
stored | awaiting | hold
~~~

## E · alt · OR

~~~
Use this decision table:
Source | Status | Action
current | cleared | submit
current | awaiting | submit
stored | cleared | submit
stored | awaiting | hold
~~~
