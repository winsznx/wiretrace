# Verification and evidence

## What each outcome means

| Outcome | Condition |
|---|---|
| Both clients passed | Both trials observed the tool call and a response that met the probe's expectation, in every repetition. |
| Failure reproduced | The reference passed and Kiro failed with the same failure signature in every repetition. |
| Both clients failed | Both failed. This points at the server or a shared condition. |
| Client divergence | The reference failed and Kiro passed. |
| Inconclusive | At least one trial lacked the evidence for a verdict, for example Kiro did not call the tool. |
| Repair verified | The original failure reproduced in fresh trials, and both clients passed the repaired configuration in fresh trials, every time. |

A trial passes only when the tool call and its response were observed. A process exiting 0, or a model saying it is done, is not enough. A trial fails only on positive evidence: a startup failure exit code, a JSON-RPC error, a tool error result, a semantic mismatch or a bounded timeout at a known stage. Anything else is unresolved.

## Stability

A baseline runs two paired comparisons. If they disagree, it runs a third. It is stable only when every pair agrees, and an unstable baseline cannot be reduced.

## Reduction

Wiretrace removes groups of declared-optional elements while the oracle keeps returning the exact target signature with a passing reference. It then tests each remaining single removal and reruns the result fresh. The label `1_minimal_for_declared_atoms` means every remaining single removal was tested and none preserved the failure. Anything less is labeled `reduced_not_proven_minimal`, with the reason.

## Reproducing an export

```bash
unzip wiretrace-reproduction-*.zip
cd wiretrace-reproduction
./reproduce.sh            # wiretrace reproduce --manifest manifest.json --expect <mode>
```

The manifest lists every file with its SHA-256. `reproduce` checks the files, the configuration hash and the probe hash before it runs anything, and asks for confirmation unless you pass `--yes`.

## Measured results

The Evidence page in the workbench computes counts from stored trials: results by client, unresolved reasons, outcomes by scenario, verified versus proposed repairs, reduction sizes, the median Kiro trial time and the version matrix. The README lists the results recorded for the submission build, with their run IDs.
