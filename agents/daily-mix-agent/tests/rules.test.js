import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  alignBpm, buildReport, checkPair, findMatches, keyFit, pairId, trendingProblem,
} from "../src/rules.js";
import { MADE, SONGS } from "../demo/songs.js";

const song = (title, key, bpm, extra = {}) => ({
  title, artist: "Test Artist", key, bpm, tiktok: null, us: 50, keySources: [key, key], beat: "4/4", ...extra,
});
const titles = (list) => list.map((s) => s.title);
const find = (title) => SONGS.find((s) => s.title === title);
const madeIds = MADE.map(([a, b]) => pairId(find(a), find(b)));

test("A and B of the same number are equally good", () => {
  assert.equal(keyFit("5A", "5A"), "same");
  assert.equal(keyFit("5A", "5B"), "same");
});

test("one step away fits only with the same letter", () => {
  assert.equal(keyFit("5A", "4A"), "next");
  assert.equal(keyFit("5A", "6A"), "next");
  assert.equal(keyFit("5A", "6B"), null);
  assert.equal(keyFit("5A", "7A"), null);
});

test("the wheel wraps from 12 to 1", () => {
  assert.equal(keyFit("12A", "1A"), "next");
  assert.equal(keyFit("1B", "12B"), "next");
});

test("regression: 1B does not fit 12A", () => {
  assert.equal(keyFit("1B", "12A"), null);
});

test("an invalid key is an error, not a silent non-match", () => {
  for (const bad of ["13A", "0B", "5C", "", null]) assert.throws(() => keyFit("5A", bad));
});

test("half and double tempo count as the same speed", () => {
  assert.equal(alignBpm(136, 68), 136);
  assert.equal(alignBpm(86, 172), 86);
  assert.equal(alignBpm(100, 104), 104);
});

test("regression: an 11 BPM gap is allowed, with a warning", () => {
  const { match } = checkPair(song("a", "8A", 120), song("b", "8A", 131));
  assert.equal(match.gap, 11);
  assert.deepEqual(match.warnings, ["11 BPM apart, listen first"]);
});

test("12 BPM apart is in, 13 is out", () => {
  assert.ok(checkPair(song("a", "8A", 120), song("b", "8A", 132)).match);
  assert.equal(checkPair(song("a", "8A", 120), song("b", "8A", 133)).reason, "13 BPM apart");
});

test("a gap over 8% of a slow song's BPM is flagged even under 10 BPM", () => {
  assert.deepEqual(checkPair(song("a", "5A", 86), song("b", "5A", 94)).match.warnings, ["8 BPM apart, listen first"]);
  assert.deepEqual(checkPair(song("a", "5A", 128), song("b", "5A", 137)).match.warnings, []);
});

test("unconfirmed keys and beats are flagged", () => {
  const { match } = checkPair(song("a", "5A", 90), song("b", "5A", 90, { keySources: ["5A"], beat: null }));
  assert.deepEqual(match.warnings, ["Check the key in Mix", "Check the beat"]);
});

test("regression: matches must be in 4/4 too, not only the trending song", () => {
  assert.equal(checkPair(song("a", "5A", 90), song("b", "5A", 90, { beat: "12/8" })).match, null);
});

test("a match doesn't need to be on TikTok, but must be popular somewhere in the US", () => {
  assert.ok(checkPair(song("a", "5A", 90), song("b", "5A", 90, { tiktok: null, us: 180 })).match);
  assert.equal(checkPair(song("a", "5A", 90), song("b", "5A", 90, { tiktok: null, us: null })).match, null);
});

test("holiday songs are never suggested", () => {
  assert.equal(checkPair(song("a", "5A", 90), song("b", "5A", 90, { holiday: true })).match, null);
});

test("order: key, then BPM band, then TikTok, then US Spotify", () => {
  const list = [
    song("next key, top of TikTok", "4A", 100, { tiktok: 1, us: 1 }),
    song("same key, far BPM", "5A", 108, { tiktok: 2 }),
    song("same key, close, Spotify 40", "5A", 100, { us: 40 }),
    song("same key, close, Spotify 3", "5B", 105, { us: 3 }),
    song("same key, close, TikTok 30", "5B", 104, { tiktok: 30, us: 199 }),
  ];
  assert.deepEqual(titles(findMatches(song("main", "5A", 100), list)), [
    "same key, close, TikTok 30",
    "same key, close, Spotify 3",
    "same key, close, Spotify 40",
    "same key, far BPM",
    "next key, top of TikTok",
  ]);
});

test("a mixed pair never comes back, in either order", () => {
  const a = song("a", "5A", 90);
  const b = song("b", "5A", 90);
  assert.equal(checkPair(a, b, { made: [pairId(b, a)] }).reason, "already mixed");
  assert.equal(checkPair(b, a, { made: [pairId(b, a)] }).reason, "already mixed");
});

test("a trending song needs two key sources that agree on the number", () => {
  assert.equal(trendingProblem(song("a", "5A", 90, { keySources: ["5A", "5B"] })), null);
  assert.equal(trendingProblem(song("a", "5A", 90, { keySources: ["5A", "9B"] })), "key sources disagree");
  assert.equal(trendingProblem(song("a", "5A", 90, { keySources: ["5A"] })), "fewer than two sources for its key");
  assert.equal(trendingProblem(song("a", "5A", 90, { keySources: [], keyConfirmed: true })), null);
});

test("report: three songs in TikTok order, three matches each", () => {
  const { songs } = buildReport(SONGS, { made: madeIds });
  assert.equal(songs.length, 3);
  assert.deepEqual(songs.map((s) => s.tiktok), songs.map((s) => s.tiktok).toSorted((a, b) => a - b));
  for (const s of songs) assert.equal(s.matches.filter((m) => !m.disputed).length, 3);
});

test("regression: no pair appears twice in one report", () => {
  const { songs } = buildReport(SONGS, { made: madeIds });
  const pairs = songs.flatMap((s) => s.matches.map((m) => pairId(s, m)));
  assert.equal(new Set(pairs).size, pairs.length);
  // Without the rule these two would list each other.
  assert.ok(checkPair(find("Porch Light"), find("Kites at Dusk")).match);
  assert.ok(songs.some((s) => s.title === "Porch Light") && songs.some((s) => s.title === "Kites at Dusk"));
});

test("regression: every higher-ranked song that was passed over has a reason", () => {
  const { songs, skipped } = buildReport(SONGS, { made: madeIds });
  const last = songs.at(-1).tiktok;
  const listed = [...songs, ...skipped].map((s) => s.tiktok).filter((n) => n <= last);
  assert.deepEqual(listed.toSorted((a, b) => a - b), SONGS.map((s) => s.tiktok).filter((n) => n != null && n <= last).toSorted((a, b) => a - b));
  for (const s of skipped) assert.ok(s.reason);
});

test("a song on one TikTok list only fills a place nothing stronger can", () => {
  const partners = ["p", "q", "r"].map((t) => song(t, "5A", 100));
  const early = song("early", "5A", 100, { tiktok: 1, us: null });
  const strong = [2, 3, 4].map((n) => song(`strong ${n}`, "5A", 100, { tiktok: n }));
  const full = buildReport([early, ...strong, ...partners]);
  assert.deepEqual(titles(full.songs), ["strong 2", "strong 3", "strong 4"]);
  assert.equal(full.skipped[0].reason, "on only one TikTok list");
  assert.ok(titles(buildReport([early, strong[0], strong[1], ...partners]).songs).includes("early"));
});

test("holiday songs, sounds, odd beats and key changes are out in both roles", () => {
  const main = song("main", "5A", 90);
  for (const [extra, reason] of [
    [{ holiday: true }, "holiday song"],
    [{ sound: true }, "just a sound"],
    [{ beat: "6/8" }, "6/8 beat, not 4/4"],
    [{ changesKey: true }, "changes key"],
  ]) {
    const bad = song("bad", "5A", 90, { tiktok: 1, ...extra });
    assert.equal(checkPair(main, bad).reason, reason);
    assert.equal(trendingProblem(bad), reason);
  }
});

test("an unconfirmed beat on the trending song is flagged on its matches", () => {
  const { match } = checkPair(song("a", "5A", 90, { beat: null }), song("b", "5A", 90));
  assert.deepEqual(match.warnings, ["Check the beat"]);
});

test("a song found only on the worldwide list must also chart on US Spotify", () => {
  assert.equal(trendingProblem(song("a", "5A", 90, { worldwideOnly: true, us: null })), "not confirmed in the US");
  assert.equal(trendingProblem(song("a", "5A", 90, { worldwideOnly: true, us: 12 })), null);
});

test("a song with fewer than three matches is skipped, not shown short", () => {
  const lonely = song("lonely", "10A", 100, { tiktok: 1 });
  const main = song("main", "5A", 100, { tiktok: 2 });
  const report = buildReport([lonely, main, ...["p", "q", "r"].map((t) => song(t, "5A", 100))]);
  assert.deepEqual(titles(report.songs), ["main"]);
  assert.deepEqual(report.skipped, [{ title: "lonely", artist: "Test Artist", tiktok: 1, reason: "fewer than 3 matches" }]);
});

test("a song left short only by the no-repeat rule gets that reason", () => {
  const [a, b] = [1, 2].map((n) => song(`trend ${n}`, "5A", 100, { tiktok: n }));
  const report = buildReport([a, b, ...["p", "q"].map((t) => song(t, "5A", 100))]);
  assert.deepEqual(titles(report.songs), ["trend 1"]);
  assert.equal(report.skipped[0].reason, "not enough matches left without repeating a pair");
});

test("the skipped list covers the Popular chart, including a tie with the third pick", () => {
  const partners = ["p", "q", "r"].map((t) => song(t, "5A", 100));
  const picks = [2, 3].map((n) => song(`pick ${n}`, "5A", 100, { tiktok: n }));
  const third = song("third, from Viral", "5A", 100, { tiktok: 4, viralOnly: true });
  const tied = song("tied", "5A", 100, { tiktok: 4, sound: true });
  const viral = song("viral sound", "5A", 100, { tiktok: 1, viralOnly: true, sound: true });
  const { skipped } = buildReport([viral, ...picks, tied, third, ...partners]);
  assert.deepEqual(titles(skipped), ["tied"]);
});

test("a match with a disputed key goes to the bottom, with a note and its details", () => {
  const main = song("main", "5A", 100);
  const disputed = song("disputed", "9B", 101, { keySources: ["9B", "5A"], tiktok: 1, us: 1 });
  const weaker = song("weaker", "4A", 112, { us: 199 });
  const list = findMatches(main, [disputed, weaker]);
  assert.deepEqual(titles(list), ["weaker", "disputed"]);
  const last = list[1];
  assert.deepEqual([last.key, last.bpm, last.gap, last.tiktok, last.us], ["5A", 101, 1, 1, 1]);
  assert.deepEqual(last.warnings, ["Sites disagree on the key (9B or 5A), check it in Mix"]);
});

test("a disputed key is dropped when none of the reported keys fits", () => {
  assert.equal(checkPair(song("a", "5A", 100), song("b", "9B", 100, { keySources: ["9B", "11A"] })).match, null);
});

test("5A against 5B, or a key confirmed by ear, is not disputed", () => {
  for (const extra of [{ keySources: ["5A", "5B"] }, { keySources: ["5A", "9B"], keyConfirmed: true }]) {
    const { match } = checkPair(song("a", "5A", 100), song("b", "5A", 100, extra));
    assert.equal(match.disputed, false);
    assert.deepEqual(match.warnings, []);
  }
});

test("a disputed match is a fourth, and never one of the three a song needs", () => {
  const main = song("main", "5A", 100, { tiktok: 1 });
  const maybe = ["x", "y"].map((t) => song(t, "5A", 100, { keySources: ["5A", "9B"] }));
  const good = ["p", "q", "r"].map((t) => song(t, "5A", 100));
  assert.deepEqual(titles(buildReport([main, ...maybe, ...good]).songs[0].matches), ["p", "q", "r", "x"]);
  assert.deepEqual(buildReport([main, ...maybe, good[0], good[1]]).songs, []);
});

test("when two reported keys both fit, the closer one is used", () => {
  const { match } = checkPair(song("a", "5A", 100), song("b", "4A", 100, { keySources: ["4A", "5A", "4A"] }));
  assert.deepEqual([match.key, match.fit], ["5A", "same"]);
  assert.deepEqual(match.warnings, ["Sites disagree on the key (4A or 5A), check it in Mix"]);
});

test("the reason for a disputed song that can't fit names every reported key", () => {
  const { reason } = checkPair(song("a", "5A", 100), song("b", "9B", 100, { keySources: ["9B", "11A"] }));
  assert.equal(reason, "9B or 11A doesn't fit 5A");
});

test("a song that reaches three only with a disputed match is skipped for having too few", () => {
  const main = song("main", "5A", 100, { tiktok: 1 });
  const report = buildReport([main, song("p", "5A", 100), song("q", "5A", 100), song("x", "5A", 100, { keySources: ["5A", "9B"] })]);
  assert.equal(report.skipped[0].reason, "fewer than 3 matches");
});

test("regression: the page headline prefers a settled key on any song over a disputed one", () => {
  // The page is published as a single file, so the function is read out of it.
  const page = readFileSync(new URL("../page/index.html", import.meta.url), "utf8");
  const headline = new Function(`return ${/const headline=(.+);\n/.exec(page)[1]}`)();
  const songs = [
    { title: "one", matches: [{ title: "solid", warn: "" }, { title: "disputed", warn: "Sites disagree on the key (5A or 9B), check it in Mix" }] },
    { title: "two", matches: [{ title: "other solid", warn: "Check the beat" }] },
  ];
  const mixed = new Set();
  const top = () => headline(songs, (s, m) => mixed.has(m.title))?.[1].title;
  assert.equal(top(), "solid");
  mixed.add("solid");
  assert.equal(top(), "other solid");
  mixed.add("other solid");
  assert.equal(top(), "disputed");
  mixed.add("disputed");
  assert.equal(top(), undefined);
});
