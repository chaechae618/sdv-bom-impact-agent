Engineering journey
===================

| Stage | Question | Outcome | Next decision |
| --- | --- | --- | --- |
| 1 | Where does change impact get lost? | Manual tracing from PR to ARXML to BOM | Automate the trace, not the review |
| 2 | When should the agent run? | Nobody asks about what they forgot | PR webhook as the trigger |
| 3 | What should the model read? | Raw diffs are mostly id churn | Signal-level structured diff |
| 4 | What should the model answer? | Summaries repeat the diff | Ask for impact on five areas |
| 5 | Can the model be trusted alone? | It can name parts that do not exist | Rule floor and grounding guard |
| 6 | Does it fit the developer's flow? | About 30 s from PR to Slack | Background processing |
| 7 | Rebuild and evaluate | Rules miss reworded specs | LLM evaluation and real change data |


1. The problem
--------------

An ECU port type change looks local in the PR. It is not: the interface contract changes for every consumer, the signal needs a different length in the PDU, RTE buffers change, range checks change, and the sensor that produces the value may no longer match. A developer tracing this by hand reads the PR, opens the ARXML, finds the ECU in the BOM and asks the hardware owner. The cost is not one review; it is doing it for every change and occasionally missing a link that surfaces on a test bench much later.

The goal was not to replace the review but to make the trace automatic and put its result in front of the reviewer.


2. The trigger
--------------

A chat assistant would only help when someone thinks to ask, and the dangerous dependencies are the ones nobody thinks about. So the agent runs on the pull request itself. The first PoC used n8n: a GitHub webhook node, an HTTP node to fetch the changed files, a code node to extract the change, an LLM node for Solar and a Slack node. n8n made it quick to prove the flow end to end within the programme.


3. From diff to structure
-------------------------

The first version gave Solar the diff of the ARXML file. The reference change, a temperature signal moving from `uint8` to `float32`, produces 31 changed lines, and most of them are reference paths that changed because the interface and port were renamed. The model spent its effort reading paths. Reformatting a file is worse: re-indenting it changes 219 lines and means nothing.

The context was rebuilt around signals. Each port is resolved through its interface and data element down to the implementation type, the base type (bit width and encoding) and the data constraint (value range). Signals are matched on component, direction and element name, so a renamed interface is reported as a rename of the same signal instead of a deletion plus an addition. The 31 lines become six typed changes: port renamed, interface renamed, type, bit width 8 to 32, encoding NONE to IEEE754, range 0~100 to open.


4. From summary to impact
-------------------------

Asked to summarise, the model restated the change in English. That is not what a reviewer needs. The prompt now defines the task as impact: given these changes and this BOM, which parts must change, which should be reviewed, and what happens to the interface contract, the communication stack, buffers and validation rules. Each impact must come with a reason and an action, and anything the data cannot decide goes into an explicit `unknowns` list.


5. Not trusting the model alone
-------------------------------

Some links are not a matter of judgement. A signal that grows from 8 to 32 bits always needs a longer PDU mapping and a larger buffer. These became fixed rules, so they are reported even if the model omits them. A second rule flags a BOM part when its specification mentions something the change removed (the old type name, the old range).

The model can also name a part that is not in the BOM. Any part id outside the BOM is removed from the result and listed as unknown, so the Slack message never points a hardware engineer at a part that does not exist.


6. Fitting the flow
-------------------

The PoC delivered the message about 30 seconds after the PR was opened, fast enough to arrive before a reviewer starts reading. GitHub, however, stops waiting for a webhook response after 10 seconds. The rebuilt service therefore checks the signature, answers immediately and runs the analysis as a background task.


7. Rebuilding and evaluating
----------------------------

For this repository the n8n flow was rebuilt as a Python package with tests, so that it can be evaluated and extended. Seven scenarios derived from the original ARXML cover the real change, a pure rename, a range change, a width change, a re-indented file, a new data element, and the real change against a BOM written in different words.

Change extraction was exact in all seven. The rules never flagged a wrong part, but in the reworded case, where the sensor is described as "8-bit digital output" instead of "uint8", they missed it completely. That one case explains the architecture better than any diagram: rules are exact and literal, the model is needed to see that an 8-bit output is affected when the signal becomes a 32-bit float, and the report keeps both.

The evaluation also exposed a data detail: the generator meant the new range to be -40 to 200 C, but the ARXML it wrote has open limits. The agent reports what the file says, which is exactly what a reviewer would want to catch.

Next: run the same scenarios through Solar with repeats, then replace the synthetic scenarios with real past changes whose downstream fixes are known.
