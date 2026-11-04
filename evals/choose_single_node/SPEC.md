# Frozen task.choose node sample

`case.json` freezes the M12 task.choose decision after `bounce_in_tall_grass` was rejected at ROUTE_1 (12,11,4). The observation and old decision are from trace seq 947. The rejection payload follows the updated script contract, including the nearest visible grass coordinates. This tests whether the current prompt leads the chooser to walk to reported grass before retrying.

The original call used `decide_action:v17` and repeated the rejected script. The runner goes through production `BrainTool.choose`, so the active registry prompt is rendered and its exact model-call prompt is retained in the DeepEval result.

Run from the repository root with `python -m evals.choose_single_node`. The default model is `deepseek-flash`; pass `--model` to override it or `--output` to choose the results directory. One model call is made. The deterministic metric passes when the selected action is `walk_to` to any coordinate listed in `visible_grass`.
