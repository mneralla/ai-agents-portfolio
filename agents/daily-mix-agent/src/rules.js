// The matching rules, with no dependencies. The demo page, the sample output
// and the tests all import this one file.
//
// Song: { title, artist, key: "5A", bpm, tiktok, us, ... }
//   tiktok / us  position on the US TikTok and US Spotify charts, or null
//   keySources   keys reported by different sites, e.g. ["5A", "5B"]
//   beat         "4/4", "12/8", ... or null when it couldn't be confirmed
//   changesKey, holiday, sound   true rules the song out
//   viralOnly    its TikTok position is from the Viral chart, not Popular
//   worldwideOnly  found only on the worldwide backup list

export const RULES = {
  maxBpmGap: 12,
  songsPerReport: 3,
  matchesPerSong: 3,
  disputedPerSong: 1, // shown below the others, on top of the three
  warnGapBpm: 10,
  warnGapShare: 0.08,
};

export const songId = (s) => `${s.title} – ${s.artist}`.toLowerCase();
export const pairId = (a, b) => [songId(a), songId(b)].sort().join(" × ");

export function parseKey(key) {
  const m = /^(1[0-2]|[1-9])([AB])$/.exec(key ?? "");
  if (!m) throw new Error(`Not a Camelot key: ${key}`);
  return { number: Number(m[1]), letter: m[2] };
}

/** "same" number (5A–5B), "next" step with the same letter (5A–4A, 5A–6A), or null. */
export function keyFit(a, b) {
  const x = parseKey(a);
  const y = parseKey(b);
  if (x.number === y.number) return "same";
  const steps = Math.abs(x.number - y.number);
  const oneStep = steps === 1 || steps === 11; // 12 wraps round to 1
  return oneStep && x.letter === y.letter ? "next" : null;
}

/** The match's BPM at the song's speed: 68 and 136 are the same beat. */
export function alignBpm(songBpm, matchBpm) {
  return [matchBpm, matchBpm * 2, matchBpm / 2]
    .map(Math.round)
    .reduce((best, bpm) =>
      Math.abs(bpm - Math.round(songBpm)) < Math.abs(best - Math.round(songBpm)) ? bpm : best);
}

export const bpmBand = (gap) => (gap <= 5 ? 0 : gap <= 10 ? 1 : 2);

/** What rules a song out in either role. */
function songProblem(song) {
  if (song.holiday) return "holiday song";
  if (song.sound) return "just a sound";
  if (song.beat && song.beat !== "4/4") return `${song.beat} beat, not 4/4`;
  if (song.changesKey) return "changes key";
  return null;
}

/** Sites give different key numbers. 5A against 5B isn't a dispute. */
export function isDisputed(song) {
  if (song.keyConfirmed) return false;
  return new Set((song.keySources ?? []).map((k) => parseKey(k).number)).size > 1;
}

/** The reported key that fits best, so a disputed match can still be shown. */
function bestKey(song, other) {
  const keys = isDisputed(other) ? [...new Set(other.keySources)] : [other.key];
  for (const fit of ["same", "next"]) {
    const key = keys.find((k) => keyFit(song.key, k) === fit);
    if (key) return { key, fit };
  }
  return null;
}

function warningsFor(song, match, gap) {
  const out = [];
  if (isDisputed(match)) {
    out.push(`Sites disagree on the key (${[...new Set(match.keySources)].join(" or ")}), check it in Mix`);
  }
  if (gap > RULES.warnGapBpm || gap > RULES.warnGapShare * Math.round(song.bpm)) {
    out.push(`${gap} BPM apart, listen first`);
  }
  if ((match.keySources ?? []).length < 2 && !match.keyConfirmed) out.push("Check the key in Mix");
  if (!song.beat || !match.beat) out.push("Check the beat");
  return out;
}

/** Why these two songs can or can't be paired. `match` is set only when they can. */
export function checkPair(song, other, { made = [], maxBpmGap = RULES.maxBpmGap } = {}) {
  const no = (reason) => ({ match: null, reason });
  if (songId(song) === songId(other)) return no("same song");
  if (made.includes(pairId(song, other))) return no("already mixed");
  const problem = songProblem(other);
  if (problem) return no(problem);
  if (other.tiktok == null && other.us == null) return no("not popular in the US right now");
  const best = bestKey(song, other);
  if (!best) {
    const keys = isDisputed(other) ? [...new Set(other.keySources)] : [other.key];
    return no(`${keys.join(" or ")} doesn't fit ${song.key}`);
  }
  const bpm = alignBpm(song.bpm, other.bpm);
  const gap = Math.abs(bpm - Math.round(song.bpm));
  if (gap > maxBpmGap) return no(`${gap} BPM apart`);
  return { match: { ...other, ...best, bpm, gap, disputed: isDisputed(other), warnings: warningsFor(song, other, gap) }, reason: null };
}

const position = (n) => n ?? Infinity;
const byPosition = (a, b) => (position(a) === position(b) ? 0 : position(a) - position(b));

/** Disputed keys last. Then key, BPM band, TikTok position, US Spotify position. */
export function compareMatches(a, b) {
  return (
    Number(a.disputed) - Number(b.disputed) ||
    (a.fit === "same" ? 0 : 1) - (b.fit === "same" ? 0 : 1) ||
    bpmBand(a.gap) - bpmBand(b.gap) ||
    byPosition(a.tiktok, b.tiktok) ||
    byPosition(a.us, b.us)
  );
}

export function findMatches(song, catalogue, options) {
  return catalogue
    .map((other) => checkPair(song, other, options).match)
    .filter(Boolean)
    .sort(compareMatches);
}

/** Why a trending song can't lead the report, or null if it can. */
export function trendingProblem(song) {
  const problem = songProblem(song);
  if (problem) return problem;
  if (isDisputed(song)) return "key sources disagree";
  if (song.worldwideOnly && song.us == null) return "not confirmed in the US";
  if (!song.keyConfirmed && (song.keySources ?? []).length < 2) return "fewer than two sources for its key";
  return null;
}

/** On two TikTok lists, or on one plus the US Spotify chart. */
export const isStrong = (song) => (song.tiktokLists ?? 1) >= 2 || song.us != null;

const solid = (matches) => matches.filter((m) => !m.disputed).length;

function matchAll(songs, catalogue, options) {
  const used = new Set();
  return songs.map((song) => {
    const free = findMatches(song, catalogue, options).filter((m) => !used.has(pairId(song, m)));
    const matches = [
      ...free.filter((m) => !m.disputed).slice(0, RULES.matchesPerSong),
      ...free.filter((m) => m.disputed).slice(0, RULES.disputedPerSong),
    ];
    matches.forEach((m) => used.add(pairId(song, m)));
    return { ...song, matches };
  });
}

/**
 * The daily report: up to three trending songs in TikTok order, each with three
 * matches (and at most one with a disputed key, last), no pair twice, plus every song on the Popular chart that was passed
 * over on the way down to the third pick.
 */
export function buildReport(catalogue, options) {
  const trending = catalogue
    .filter((s) => s.tiktok != null)
    .sort((a, b) => a.tiktok - b.tiktok);
  const why = new Map();
  const usable = trending.filter((s) => {
    const problem = trendingProblem(s);
    if (problem) why.set(s, problem);
    return !problem;
  });
  // Strong songs first; songs on a single TikTok list only fill empty places.
  const queue = [...usable.filter(isStrong), ...usable.filter((s) => !isStrong(s))];

  let picked = [];
  let songs = [];
  for (const song of queue) {
    if (picked.length === RULES.songsPerReport) break;
    // Re-match the whole set: a new song can take a pair from one below it.
    const next = [...picked, song].sort((a, b) => a.tiktok - b.tiktok);
    const matched = matchAll(next, catalogue, options);
    if (matched.every((s) => solid(s.matches) === RULES.matchesPerSong)) {
      picked = next;
      songs = matched;
    } else {
      const own = solid(findMatches(song, catalogue, options));
      why.set(song, own < RULES.matchesPerSong ? "fewer than 3 matches" : "not enough matches left without repeating a pair");
    }
  }

  const last = picked.length === RULES.songsPerReport ? picked.at(-1).tiktok : Infinity;
  const skipped = trending
    .filter((s) => !s.viralOnly && s.tiktok <= last && !picked.includes(s))
    .map((s) => ({ title: s.title, artist: s.artist, tiktok: s.tiktok, reason: why.get(s) ?? "on only one TikTok list" }));
  return { songs, skipped };
}
