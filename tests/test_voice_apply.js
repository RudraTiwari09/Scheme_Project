// Node unit test for Part B frontend voice apply logic (only checked rows written; diffs unchecked by default; never submits)
const assert = require("assert");
const { computeVoiceSelectionDiff, applyVoiceSelection } = require("../app/static/features.js");

const currentForm = { state: "Gujarat", age: "", gender: "" };
const rows = [
  { field: "state", value: "Madhya Pradesh", status: "ok" },
  { field: "age", value: 65, status: "ok" },
  { field: "gender", value: "female", status: "ok" },
  { field: "annual_family_income", value: null, status: "needs_choice" },
];

const diff = computeVoiceSelectionDiff(rows, (f) => currentForm[f] || "");
assert.strictEqual(diff[0].isDifferent, true, "state diff should be detected");
assert.strictEqual(diff[0].checked, false, "existing different value must NOT be checked by default");
assert.strictEqual(diff[1].checked, true, "empty ok field should be checked by default");
assert.strictEqual(diff[2].checked, true, "empty ok field should be checked by default");
assert.strictEqual(diff[3].checked, false, "needs_choice must NOT be checked by default");

const writes = {};
const applied = applyVoiceSelection(diff, (f, v) => { writes[f] = v; });
assert.deepStrictEqual(applied, ["age", "gender"]);
assert.deepStrictEqual(writes, { age: 65, gender: "female" });
assert.strictEqual(writes.state, undefined, "existing different state must not be overwritten");

console.log("NODE_VOICE_APPLY_OK");
