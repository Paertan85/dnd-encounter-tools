// Tests the CR estimate of the Encounter Builder's ✎ Edit window (the CREST block in encounter-builder.html).
//   node EncounterBuilder/test_cr_estimate.js           run the tests, print how close the estimate gets
//   node EncounterBuilder/test_cr_estimate.js --fit     fit the 2024 table on the SRD monsters again and print it
//   node EncounterBuilder/test_cr_estimate.js --misses  also list the monsters that are 2 or more rows off
// Uses monsters.json (SRD 5.2). A private library (..\..\Statblocks Files\monsters.json, private\*.json) is used
// too when it is there: its monsters that are not in the SRD are a test the table was not fitted on.
"use strict";
const fs = require("fs"), path = require("path");
const HERE = __dirname, ROOT = path.join(HERE, "..");

// ---- the estimate, as the page has it ----
const html = fs.readFileSync(path.join(ROOT, "encounter-builder.html"), "utf8");
const block = /\/\/ =+ CR estimate =+[\s\S]*?\/\/ =+ end CR estimate =+/.exec(html);
if (!block) { console.error("No CR estimate block in encounter-builder.html"); process.exit(1); }
const C = new Function(block[0] + "\nreturn CREST;")();

// ---- monsters ----
function load(p) {
  const d = JSON.parse(fs.readFileSync(p, "utf8"));
  return Object.entries(d).filter(([k, m]) => !k.startsWith("_") && m && m.sections).map(([id, m]) => ({ id, m }));
}
const srd = load(path.join(HERE, "monsters.json"));
const srdNames = new Set(srd.map(x => x.m.name.toLowerCase()));
let priv = [];
for (const p of [path.join(ROOT, "..", "Statblocks Files", "monsters.json"),
  ...(fs.existsSync(path.join(HERE, "private")) ? fs.readdirSync(path.join(HERE, "private")).filter(f => f.endsWith(".json")).map(f => path.join(HERE, "private", f)) : [])]) {
  try { priv.push(...load(p)); } catch { /* not there, or not a monster file */ }
}
const seen = new Set();
priv = priv.filter(x => x.m.cr != null && !srdNames.has(x.m.name.toLowerCase()) && !seen.has(x.m.name.toLowerCase()) && seen.add(x.m.name.toLowerCase())
  && (x.m.sections || []).some(s => (s.items || []).length > 1));   // an entry with only a Multiattack left is an import gap

// ---- fitting the table: a smooth, never falling line through each number by CR row ----
const N = C.ROWS.length, KNOTS = [0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 21, 24, 27, 33];
function spline(points, logy, lambda) {
  const K = KNOTS.length, A = Array.from({ length: K }, () => new Array(K).fill(0)), b = new Array(K).fill(0);
  const seg = x => { let j = KNOTS.findIndex((k, i) => i < K - 1 && x >= k && x <= KNOTS[i + 1]); return j < 0 ? K - 2 : j; };
  for (const [x, y0] of points) {
    const y = logy ? Math.log(Math.max(y0, 0.5)) : y0, j = seg(x), t = (x - KNOTS[j]) / (KNOTS[j + 1] - KNOTS[j]);
    const w = [[j, 1 - t], [j + 1, t]];
    for (const [p, wp] of w) { b[p] += wp * y; for (const [q, wq] of w) A[p][q] += wp * wq; }
  }
  for (let i = 1; i < K - 1; i++) { const d = [[i - 1, 1], [i, -2], [i + 1, 1]]; for (const [p, a] of d) for (const [q, c] of d) A[p][q] += lambda * a * c; }
  const M = A.map((r, i) => [...r, b[i]]);
  for (let i = 0; i < K; i++) {
    let mx = i; for (let r = i + 1; r < K; r++) if (Math.abs(M[r][i]) > Math.abs(M[mx][i])) mx = r;
    [M[i], M[mx]] = [M[mx], M[i]];
    for (let r = 0; r < K; r++) if (r !== i) { const f = M[r][i] / M[i][i]; for (let c = i; c <= K; c++) M[r][c] -= f * M[i][c]; }
  }
  const th = M.map((r, i) => r[K] / r[i]), col = [];
  for (let x = 0; x < N; x++) { const j = seg(x), t = (x - KNOTS[j]) / (KNOTS[j + 1] - KNOTS[j]), v = th[j] * (1 - t) + th[j + 1] * t; col.push(logy ? Math.exp(v) : v); }
  for (let i = 1; i < N; i++) col[i] = Math.max(col[i], col[i - 1] + (logy ? 0.5 : 0));
  return col.map(v => (logy ? Math.round(v) : Math.round(v * 10) / 10));
}
function fitTable(list) {
  const pts = { hp: [], ac: [], atk: [], dpr: [], dc: [] };
  for (const { m } of list) {
    const s = C.read(m), r = C.crToRow(m.cr), { ehp, eac } = C.adjust(s, C.crNum(m.cr));
    pts.hp.push([r, ehp]); pts.ac.push([r, eac]);
    if (s.dpr > 0) pts.dpr.push([r, s.dpr]);
    if (s.atk != null) pts.atk.push([r, s.atk]);
    if (s.dc != null) pts.dc.push([r, s.dc]);
  }
  return { hp: spline(pts.hp, true, 2), ac: spline(pts.ac, false, 8), atk: spline(pts.atk, false, 8), dpr: spline(pts.dpr, true, 2), dc: spline(pts.dc, false, 8) };
}
if (process.argv.includes("--fit")) {
  const t = fitTable(srd);
  console.log("  const TABLE_2024 = {\n" + Object.entries(t).map(([k, v]) => `    ${k}: [${v.join(", ")}]`).join(",\n") + "\n  };");
  process.exit(0);
}

// ---- scoring ----
function score(list, opt, table) {
  let exact = 0, one = 0, abs = 0, bias = 0;
  const off = [];
  for (const x of list) {
    const e = C.estimate(x.m, opt, table), d = e.row - C.crToRow(x.m.cr);
    if (d === 0) exact++; if (Math.abs(d) <= 1) one++; abs += Math.abs(d); bias += d;
    if (Math.abs(d) >= 2) off.push(`${x.id} (CR ${x.m.cr}, estimate ${e.cr})`);
  }
  const n = list.length || 1;
  return { n: list.length, exact: exact / n, one: one / n, mae: abs / n, bias: bias / n, off };
}
const pct = v => `${Math.round(100 * v)}%`.padStart(4);
const line = (name, r) => console.log(`  ${name.padEnd(30)} ${String(r.n).padStart(4)} monsters   exact ${pct(r.exact)}   within one row ${pct(r.one)}   mean error ${r.mae.toFixed(2)} rows   bias ${(r.bias >= 0 ? "+" : "") + r.bias.toFixed(2)}`);

let failed = 0;
const check = (ok, what) => { if (!ok) { failed++; console.log("  FAIL " + what); } else console.log("  ok   " + what); };

// the 2014 DMG table, with the DMG's own rules, to compare with
const T14 = {
  hp: [3.5, 21, 42.5, 60, 78, 93, 108, 123, 138, 153, 168, 183, 198, 213, 228, 243, 258, 273, 288, 303, 318, 333, 348, 378, 423, 468, 513, 558, 603, 648, 693, 738, 783, 828],
  ac: [13, 13, 13, 13, 13, 13, 13, 14, 15, 15, 15, 16, 16, 17, 17, 17, 18, 18, 18, 18, 19, 19, 19, 19, 19, 19, 19, 19, 19, 19, 19, 19, 19, 19],
  atk: [3, 3, 3, 3, 3, 3, 4, 5, 6, 6, 6, 7, 7, 7, 8, 8, 8, 8, 8, 9, 10, 10, 10, 10, 11, 11, 11, 11, 12, 12, 13, 13, 13, 14],
  dpr: [0.5, 2.5, 4.5, 7, 11.5, 17.5, 23.5, 29.5, 35.5, 41.5, 47.5, 53.5, 59.5, 65.5, 71.5, 77.5, 83.5, 89.5, 95.5, 101.5, 107.5, 113.5, 119.5, 131.5, 149.5, 167.5, 185.5, 203.5, 221.5, 239.5, 257.5, 275.5, 293.5, 311.5],
  dc: [13, 13, 13, 13, 13, 13, 13, 14, 15, 15, 15, 16, 16, 16, 17, 18, 18, 18, 18, 18, 19, 19, 19, 19, 20, 20, 20, 21, 21, 21, 21, 22, 22, 23]
};
const DMG_RULES = { acPerStep: 2, atkPerStep: 2, dcPerStep: 2, resistHp: true, avgRows: false };

console.log("\n1. How close the estimate gets to the printed CR (a row is one step: 1/8 → 1/4 → 1/2 → 1 → 2 ...)");
const rs = score(srd);
line("SRD 5.2 (the table is fitted on these)", rs);
// 5-fold cross-validation: fit on 4/5 of the SRD, test on the other 1/5
const folds = 5, cvList = [];
let cvEx = 0, cvOne = 0, cvMae = 0;
for (let f = 0; f < folds; f++) {
  const train = srd.filter((_, i) => i % folds !== f), test = srd.filter((_, i) => i % folds === f);
  const r = score(test, undefined, fitTable(train));
  cvEx += r.exact * r.n; cvOne += r.one * r.n; cvMae += r.mae * r.n;
}
const cv = { n: srd.length, exact: cvEx / srd.length, one: cvOne / srd.length, mae: cvMae / srd.length, bias: 0 };
line("SRD 5.2, cross-validated", cv);
const bySource = {};
for (const x of priv) (bySource[x.m.source || "?"] = bySource[x.m.source || "?"] || []).push(x);
const privScores = {};
for (const [src, l] of Object.entries(bySource).sort((a, b) => b[1].length - a[1].length)) if (l.length >= 5) line(`${src} (not fitted on)`, privScores[src] = score(l));
console.log("  The 2014 DMG table with the DMG's rules, for comparison:");
line("SRD 5.2", score(srd, DMG_RULES, T14));
for (const [src, l] of Object.entries(bySource).sort((a, b) => b[1].length - a[1].length)) if (l.length >= 5) line(src, score(l, DMG_RULES, T14));
if (process.argv.includes("--misses")) {
  console.log("  2 or more rows off, SRD: " + rs.off.join(", "));
  for (const [src, r] of Object.entries(privScores)) console.log(`  2 or more rows off, ${src}: ` + r.off.join(", "));
}
check(rs.one >= 0.9, "SRD: 90% or more within one row");
check(cv.one >= 0.88, "SRD cross-validated: 88% or more within one row");
check(Math.abs(rs.bias) < 0.25, "SRD: no lean up or down (bias under 0.25 rows)");
for (const [src, r] of Object.entries(privScores)) if (src === "MM 2024") check(r.one >= 0.85, "MM 2024: 85% or more within one row");

console.log("\n2. Damage per round read from the text (worked out by hand: 3 rounds, an area hits 2, Recharge 5–6 once)");
const byId = Object.fromEntries(srd.map(x => [x.id, x.m]));
const DPR = {
  "goblin-warrior": 6,        // Scimitar 5 + half of 2 (only with Advantage)
  ogre: 13,                   // Greatclub
  mummy: 36,                  // 2 × Rotting Fist (8 + 10); the curse's 10 (3d6) Hit Point loss is not damage
  hydra: 50,                  // "as many Bite attacks as it has heads": 5 × 10
  werewolf: 23,               // 2 × Longbow 11, one replaced by Bite 12
  chimera: 46.3,              // (Ram 10 + Bite 11 + Fire Breath 31 × 2 instead of Claw 7) + 2 × 28, over 3
  "young-brass-dragon": 55.3, // (Fire Breath 38 × 2) + 2 × three Rends 45, over 3
  priest: 23.7,               // (Spirit Guardians 13.5 × 2) + 2 × two Radiant Flames 22, over 3
  "adult-red-dragon": 134.3,  // actions (118 + 57 + 57) / 3 = 77.3: 3 Rends 54, one swapped for Scorching Ray 21;
                              // legendary: Fiery Rays 21 once + 2 × Pounce (one Rend 18) = 57
};
for (const [id, want] of Object.entries(DPR)) { const got = C.read(byId[id]).dpr; check(Math.abs(got - want) < 0.1, `${id}: ${got.toFixed(1)} (by hand ${want})`); }

console.log("\n3. More of something never gives a lower estimate (every SRD monster)");
const bump = (m, f) => { const c = JSON.parse(JSON.stringify(m)); f(c); return c; };
const scaleDmg = t => t.replace(/\b(\d+)(\s*\([^)]*\d+d\d+[^)]*\))/g, (a, n, d) => String(Math.round(+n * 1.5)) + d);
const props = {
  "hit points +50%": m => { m.hp = String(Math.round((parseInt(m.hp) || 1) * 1.5)); },
  "AC +2": m => { m.ac = String((parseInt(m.ac) || 10) + 2); },
  "damage +50%": m => { for (const s of m.sections) s.items = s.items.map(([n, t]) => [n, scaleDmg(t)]); },
  "attack bonus +2": m => { for (const s of m.sections) s.items = s.items.map(([n, t]) => [n, t.replace(/Attack Roll:\s*\+(\d+)/g, (a, b) => "Attack Roll: +" + (+b + 2))]); },
};
for (const [name, f] of Object.entries(props)) {
  const worse = srd.filter(x => C.estimate(bump(x.m, f)).rowExact < C.estimate(x.m).rowExact - 1e-9).map(x => x.id);
  check(!worse.length, `${name}${worse.length ? ": lower for " + worse.slice(0, 5).join(", ") : ""}`);
}

console.log("\n4. Monsters made in the editor (not in any book)");
const make = (o) => Object.assign({ name: "Test", type: "Medium Monstrosity", cr: "1", ac: "13", hp: "30 (4d8 + 12)", speed: "30 ft.", details: [], sections: [] }, o);
const cases = [
  ["an empty monster", make({ hp: "", ac: "", sections: [] }), ["0", "1/8"]],
  ["text it can't read at all", make({ hp: "lots", ac: "?", sections: [{ h: "Actions", items: [["Bite", "It bites, a lot."]] }] }), null],
  ["a wolf with double hit points", make({ ac: "12", hp: "22 (5d8)", sections: [{ h: "Actions", items: [["Bite", "Melee Attack Roll: +4, reach 5 ft. 6 (1d8 + 2) Piercing damage. If the target is a Large or smaller creature, it has the Prone condition."]] }] }), ["1/4", "1/2", "1"]],
  ["a bog hag, 2024 style", make({ ac: "15", hp: "82 (11d8 + 33)", details: [["Saves", "CON +6, WIS +4"], ["Resistances", "Necrotic, Poison"]], sections: [
    { h: "Actions", items: [["Multiattack", "The hag makes two Claw attacks."], ["Claw", "Melee Attack Roll: +6, reach 5 ft. 10 (2d6 + 3) Slashing damage plus 5 (2d4) Poison damage."],
      ["Mire Burst (Recharge 5–6)", "Constitution Saving Throw: DC 14, each creature in a 15-foot Emanation originating from the hag. Failure: 21 (6d6) Poison damage. Success: Half damage."]] }] }), ["3", "4", "5"]],
  ["the same, written 2014 style in Swedish", make({ ac: "15", hp: "82 (11d8 + 33)", details: [["Saves", "CON +6, WIS +4"]], sections: [
    { h: "Actions", items: [["Multiattack", "Häxan gör två attacker med Claw."], ["Claw", "Melee Weapon Attack: +6 to hit, reach 5 ft. Träff: 10 (2d6 + 3) slashing plus 5 (2d4) poison damage."],
      ["Mire Burst (Recharge 5–6)", "Varje varelse inom 15 fot gör ett DC 14 Constitution saving throw. Misslyckat: 21 (6d6) poison damage. Lyckat: halv skada."]] }] }), ["3", "4", "5"]],
  ["a legendary giant", make({ type: "Huge Giant", ac: "18", hp: "250 (20d12 + 120)", details: [["Saves", "STR +12, CON +12, WIS +7"]], sections: [
    { h: "Traits", items: [["Legendary Resistance (3/Day)", "If the giant fails a saving throw, it can choose to succeed instead."]] },
    { h: "Actions", items: [["Multiattack", "The giant makes three Maul attacks."], ["Maul", "Melee Attack Roll: +12, reach 10 ft. 26 (6d6 + 5) Bludgeoning damage."]] },
    { h: "Legendary Actions", items: [["Legendary Action Uses", "3. Immediately after another creature's turn, the giant can expend a use."], ["Stomp", "The giant makes one Maul attack."]] }] }), ["15", "16", "17", "18"]],
];
for (const [name, m, ok] of cases) {
  let e, err;
  try { e = C.estimate(m); } catch (x) { err = x; }
  if (err) { check(false, `${name}: error ${err.message}`); continue; }
  check(C.ROWS.includes(e.cr) && (!ok || ok.includes(e.cr)), `${name}: CR ${e.cr} (defense ${C.ROWS[Math.round(Math.max(0, e.defRow))]}, offense ${C.ROWS[Math.round(Math.max(0, e.offRow))]}, damage per round ${e.dpr.toFixed(1)})${ok ? ", expected " + ok.join(" or ") : ""}`);
}
const hag = C.estimate(cases[3][1]), sv = C.estimate(cases[4][1]);
check(Math.abs(hag.dpr - sv.dpr) < 0.01, `2014/Swedish wording reads the same damage as 2024 wording (${sv.dpr.toFixed(1)} and ${hag.dpr.toFixed(1)})`);

console.log(failed ? `\n${failed} check(s) failed.` : "\nAll checks passed.");
process.exit(failed ? 1 : 0);
