# Review cases

Small hand-built G-code files, one for each fault an independent review found in Shift-LoK before its first release (6 October 2026). They are synthetic: no slicer wrote them. `tests/test_engine.py` (class `ReviewFindings`) runs each one and checks the result with `tools/verify.py`.

| File | What it contains |
|---|---|
| `fw_mixed` | one bare `G10`/`G11` in the start G-code of a file that otherwise retracts with E moves |
| `z_on_unretract` | un-retract lines that also carry a Z word (`G1 Z0.6 E0.8`) |
| `scarf_first_move` | one layer whose first moves ramp up in Z, like an OrcaSlicer scarf seam |
| `scarf_inner_wall` | inner walls that ramp up in Z on every layer |
| `partial_retract_layer_end` | a layer that ends with a shorter retraction than the un-retract before a moved wall |
| `higher_feature_same_layer` | something printed 0.2 mm higher later in the same layer, right beside an inner wall |
| `both_markers` | `;LAYER_CHANGE` and `;LAYER:n` on every layer |
| `paren_comment` | comments in brackets on wall lines |
