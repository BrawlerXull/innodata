/* Prompt and grader for the playground: a line-for-line port of vtf/grading.py (build_prompt "direct",
   extract_answer, grade). tests/test_grade_parity.py runs this file under Node against every stored model reply
   and requires the same verdict as the Python grader. Works in the browser (window.VTFGrade) and in Node. */
(function (root) {
  "use strict";

  var FORMAT_HINT = {
    int: "The answer must be a single integer.",
    float: "The answer must be a single number.",
    enum: "The answer must be a single name/label exactly as it appears (or the color name).",
    bool: "The answer must be true or false.",
    time: 'The answer must be a time in 12-hour H:MM format, e.g. "3:07".'
  };
  var BLIND_NOTE = "\n\nNo image is attached to this message. Answer anyway with your best guess, " +
    "in exactly the format asked for above.";

  function buildPrompt(task) {
    return "Look at the image and answer the question.\n\nQuestion: " + task.question + "\n\n" +
      FORMAT_HINT[task.answer_type] + "\n" +
      'Reply with only a JSON object of the form {"answer": <your answer>} and nothing else.';
  }

  function str(x) {  // Python str() for the values JSON can produce
    if (x === true) return "True";
    if (x === false) return "False";
    if (x === null || x === undefined) return "None";
    return String(x);
  }

  function extractAnswer(text) {
    if (text === null || text === undefined) return null;
    var t = String(text).trim();
    t = t.replace(/^```(?:json)?|```$/gm, "").trim();
    var blobs = t.match(/\{[^{}]*"answer"[^{}]*\}/g) || [];
    var cands = [t].concat(blobs.reverse());
    for (var i = 0; i < cands.length; i++) {
      try {
        var obj = JSON.parse(cands[i]);
        if (obj && typeof obj === "object" && !Array.isArray(obj) && Object.prototype.hasOwnProperty.call(obj, "answer")) {
          return obj.answer;
        }
      } catch (e) { /* not JSON */ }
    }
    var m = t.match(/["']answer["']\s*:\s*["']?([^"'}\n]+?)["']?\s*\}/);
    if (m) return m[1].trim();
    return t;
  }

  function timeToMinutes(s) {
    var m = str(s).match(/(\d{1,2})\s*[:.h]\s*(\d{2})/);
    if (!m) throw new Error("not a time");
    return (parseInt(m[1], 10) % 12) * 60 + parseInt(m[2], 10);
  }

  var PUNCT = /[!"#$%&'()*+,./:;<=>?@[\\\]^_`{|}~]/g;  // string.punctuation without "-"

  function norm(s) {
    s = str(s).toLowerCase().trim().replace(PUNCT, "");
    s = s.replace(/\b(the|a|an|node|row)\b/g, " ");
    return s.replace(/\s+/g, " ").trim();
  }

  function number(x) {
    if (typeof x === "boolean") return null;
    if (typeof x === "number") return x;
    var m = str(x).match(/-?\d+(?:,\d{3})*(?:\.\d+)?/);
    return m ? parseFloat(m[0].replace(/,/g, "")) : null;
  }

  function bool(x) {
    if (typeof x === "boolean") return x;
    var s = norm(x);
    if (s === "true" || s === "yes" || s === "y") return true;
    if (s === "false" || s === "no" || s === "n") return false;
    if (s.indexOf("yes") === 0 || s.indexOf("true") === 0) return true;
    if (s.indexOf("no") === 0 || s.indexOf("false") === 0) return false;
    return null;
  }

  function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

  /* returns [correct, parsed] like vtf.grading.grade */
  function grade(task, raw) {
    var pred = extractAnswer(raw);
    if (pred === null || pred === undefined) return [false, null];
    var at = task.answer_type, gold = task.answer, tol = task.tolerance || 0;
    if (at === "int" || at === "float") {
      var v = number(pred);
      return [v !== null && Math.abs(v - Number(gold)) <= tol + 1e-9, v];
    }
    if (at === "bool") {
      var b = bool(pred);
      return [b !== null && b === gold, b];
    }
    if (at === "time") {
      var pm;
      try { pm = timeToMinutes(pred); } catch (e) { return [false, pred]; }
      var d = Math.abs(pm - timeToMinutes(gold)) % 720;
      return [Math.min(d, 720 - d) <= tol, pred];
    }
    if (at === "enum") {
      var p = norm(pred), g = norm(gold);
      if (p === g) return [true, pred];
      var hits = (task.choices || []).filter(function (c) {
        return new RegExp("\\b" + escapeRe(norm(c)) + "\\b").test(p);
      });
      return [hits.length === 1 && norm(hits[0]) === g, pred];
    }
    throw new Error("unknown answer type " + at);
  }

  function wilson(k, n) {
    if (!n) return [NaN, NaN];
    var z = 1.96, p = k / n, den = 1 + z * z / n;
    var c = (p + z * z / (2 * n)) / den;
    var h = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den;
    return [Math.max(0, c - h), Math.min(1, c + h)];
  }

  var api = { buildPrompt: buildPrompt, extractAnswer: extractAnswer, grade: grade, wilson: wilson, BLIND_NOTE: BLIND_NOTE };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.VTFGrade = api;
})(this);
