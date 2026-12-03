# Chrolo benchmark results

Measured December 3, 2026 on Windows with Python 3.13.7, using Chrolo revision `fb58bee` plus the benchmark changes accompanying this report.

## Reduction and reproduction

Each case was replayed 50 times with the original events, Chrolo's reduced events, and classic ddmin's reduced events. The replay column is the result **for each** of those three variants. Reduction is the arithmetic mean of per-case percentages. Byte reduction uses compact UTF-8 JSON for the event array, excluding cassette data and wrapper metadata.

| Evidence | Cases | Mean events removed | Mean event bytes removed | Replays per variant | Generated tests with expected broken and fixed outcomes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Generic executable fixtures | 2 | 50.00% | 46.01% | 100/100 | 2/2 |
| In-memory task execution | 3 | 50.00% | 32.00% | 150/150 | 3/3 |
| AgentTelemetry mock-backed detector signals | 78 | 74.23% | 72.51% | 3,900/3,900 | 78/78 |
| AgentFailureBench recorded divergence | 562 | 16.00% | 14.44% | 28,100/28,100 | 562/562 |
| Combined, weighted by case | 645 | 23.30% | 21.64% | 32,250/32,250 | 645/645 |

Each emitted test was loaded and its test function executed. Success required the exact `Original failure recurred` assertion on the broken runner and a clean return with the supplied control. The three SDK/LangGraph workflows separately ran generated tests through pytest before and after their application control. All three passed that workflow check, including 3→1 events and 3→2 recorded interactions per case. Those three workflows exercise the same closed-ticket selection bug via different interfaces.

All 645 dataset cases were selected for a reproducible signature. AgentTelemetry included the 78 detections out of 140 injected faults. The 62 undetected faults and 30 clean controls are outside its replay denominator. AgentFailureBench included 562 of 717 labeled failures with an exact recorded tool-call or output difference. The remaining 155 lacked that witness, and another 283 records were clean. AgentFailureBench replays observations without executing tools. Repeated deterministic replays measure stability on these fixtures. The case selection and repeated runs limit what the rates tell us about unseen traces.

## Classic delta debugging

The baseline tries ordered subsets and complements with increasing granularity. Both algorithms use the same runner, exact oracle, and 1,000-check budget including baseline validation. Classic ddmin treats candidates with missing prerequisites as unresolved without replaying them. Chrolo cascades deletions to dependents. Candidate counts exclude baseline validation and the 50 final replays. Both algorithms reached the same remaining event count on all 645 cases and completed their searches.

| Evidence | Chrolo proposals and replays per case | ddmin proposals per case | ddmin replays per case |
| --- | ---: | ---: | ---: |
| Generic fixtures | 6.50 | 11.00 | 11.00 |
| In-memory tasks | 15.00 | 27.00 | 12.00 |
| AgentTelemetry | 21.33 | 43.91 | 43.91 |
| AgentFailureBench | 10.60 | 16.63 | 6.25 |
| Combined | 11.90 | 19.96 | 10.85 |

Chrolo made 40.4% fewer proposals overall. It executed 9.7% more candidate replays overall because ddmin could reject dependency-invalid proposals without invoking the runner. AgentTelemetry is the clearest replay-count win for Chrolo, at 51.4% fewer replays. The separate legacy single-pass baseline is still reported by the CLI. Its AgentFailureBench reduction of 34.09% bypasses explicit dependency validation.

The scaling experiment uses eight synthetic layouts across 32, 128, 512, and 2,048 events. Each size has independent log events and a shared-dependency variant. Both algorithms retained the required two events in every layout. At 2,048 events with shared noise dependencies, Chrolo made 62 proposals and replays in a median 8.40 ms. ddmin made 155 proposals and 64 replays in 2.61 ms. The runner simply scans events for a signature. Wall time therefore reflects reducer overhead in this experiment, and ddmin was faster across these layouts. Raw timings are medians of nine minimizations per layout. The ordinary cohorts report one timed minimization per case.

## Integration and failure coverage

| Coverage | Count | Verified scope |
| --- | ---: | --- |
| Direct framework/platform integrations | 3 | LangGraph end to end with installed SDKs, LangChain synchronous chat boundary, and OpenHands recorded-action Docker replay with retained historical evidence |
| Direct provider SDK interfaces | 3 | OpenAI Responses, OpenAI Chat Completions, and Anthropic Messages through local synchronous fixtures |
| AgentTelemetry adapter coverage | 14 fault types across 7 labels | AutoGen, CrewAI, LangChain, LlamaIndex, OpenAI SDK, Anthropic SDK, and a custom agent, exercised through the upstream mock-backed harness |
| AgentFailureBench adapter coverage | 11 included failure categories | Recorded divergence only. See dataset metadata for category counts and exclusions. |
| Generic executable fixture scenarios | 5 | Stale issue selection, captured exception, wrong ticket assignment, duplicate payment, and protected-file deletion |
| OpenHands historical task scenarios | 3 | Packaging entry point deletion, legacy tool protocol breakage, and installed opener error handling |

The source categories use different taxonomies and may overlap. The generic Python entry point supports user-supplied runners and is excluded from the framework count.

### Historical OpenHands results

| Task | Actions before → after | Reduction | Full and minimized replays, each |
| --- | ---: | ---: | ---: |
| PyHOCON | 94 → 1 | 98.94% | 3/3 |
| Vermouth | 68 → 2 | 97.06% | 3/3 |
| PyFilesystem | 59 → 4 | 93.22% | 3/3 |

Mean reduction was 96.41% across the three selected positive cases. The retained repeatability gate passed 28 checks including controls. The documented source-repair pilots for Vermouth and PyFilesystem also exercised generated pytest against broken code and a source repair. On December 3 the Docker Linux engine was unavailable and Windows denied WSL access. The attempted rerun stopped at the empty-action check for each task. There is no fresh OpenHands replay, generation, or ddmin comparison in this report. See the [retained evidence](README.md) and [PyFilesystem source-repair evidence](../docs/pyfilesystem-evidence.md).

## Reproduce

Use the dataset preparation described in the [benchmark guide](README.md) for the external cohorts. For AgentTelemetry set `AGENTTELEMETRY_ROOT` and use the checkout's environment. The retained data used AgentTelemetry commit `33feec2d434ed4a77862fd1698f09bc23926df1b` and AgentFailureBench test split revision `93257fb`.

```powershell
$env:PYTHONPATH = "src;."
python -m chrolo benchmark --dataset examples/task_oracle_dataset.json --repeat 50
python benchmarks/check_generated_regressions.py examples/task_oracle_dataset.json --output results/benchmark-comprehensive/task-generation.json
python benchmarks/run_ddmin_scaling.py
python -m pytest -q tests/test_provider_graph_workflow.py tests/test_langchain_adapter.py
```

Repeat the first two commands with `examples/benchmark_dataset.json`, `results/agenttelemetry_chrolo_dataset.json`, and `results/agentfailurebench_chrolo_dataset.json`. Choose distinct output filenames. The per-case JSON and Docker attempt from this run are under `results/benchmark-comprehensive/`.
