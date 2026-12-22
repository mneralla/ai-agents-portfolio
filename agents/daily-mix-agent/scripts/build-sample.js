// Builds page/report.json and sample-output.md from the invented songs.
// `--check` fails if either file is out of date.
import { readFileSync, writeFileSync } from "node:fs";
import { buildReport, pairId } from "../src/rules.js";
import { MADE, SONGS } from "../demo/songs.js";

const root = new URL("../", import.meta.url);
const find = (title) => SONGS.find((s) => s.title === title);
const made = MADE.map(([a, b]) => pairId(find(a), find(b)));
const { songs, skipped } = buildReport(SONGS, { made });

const row = ({ title, artist, key, bpm, tiktok, us }) => ({ title, artist, key, bpm, tiktok, us });
const top = songs[0];
const best = top.matches[0];
const report = {
  date: "2027-01-15",
  greeting: `Good morning! ${top.title} is #${top.tiktok} on TikTok. Go get it.`,
  tiktokDate: "Jan 14",
  spotifyDate: "Jan 13",
  notice: "Sample data: every song here is invented.",
  songs: songs.map((s) => ({
    ...row(s), label: "", track: "", clip: "",
    matches: s.matches.map((m) => ({ ...row(m), note: "", warn: m.warnings.join(". "), track: "", clip: "" })),
  })),
};

const chart = (s) => [s.tiktok && `TikTok #${s.tiktok}`, s.us && `US Spotify #${s.us}`].filter(Boolean).join(", ");
const markdown = `# Sample output

Built by \`npm run sample\` from the invented songs in [\`demo/songs.js\`](demo/songs.js), using the rules in [\`src/rules.js\`](src/rules.js). No song, artist or chart position here is real.

## The morning message

> ${report.greeting}
>
> **Mix this today:** ${top.title} (${top.artist}) × ${best.title} (${best.artist})<br>
> ${top.key} at ${top.bpm} BPM × ${best.key} at ${best.bpm} BPM. TikTok #${top.tiktok}.
>
> Also trending: ${songs.slice(1).map((s) => `${s.title} (#${s.tiktok})`).join(" and ")}.
>
> Skipped: ${skipped.map((s) => `#${s.tiktok} ${s.title} (${s.reason})`).join(", ")}.
>
> [Open the report](page/index.html)

## The report page

${songs.map((s) => `### #${s.tiktok} on TikTok: ${s.title}, ${s.artist} (${s.key}, ${s.bpm} BPM)

| Match, best first | Key | BPM | Popular on | Check first |
|---|---|---|---|---|
${s.matches.map((m) => `| ${m.title}, ${m.artist} | ${m.key} | ${m.bpm} | ${chart(m)} | ${m.warnings.join(". ")} |`).join("\n")}`).join("\n\n")}
`;

const outputs = { "page/report.json": JSON.stringify(report, null, 1) + "\n", "sample-output.md": markdown };
for (const [path, text] of Object.entries(outputs)) {
  const file = new URL(path, root);
  if (!process.argv.includes("--check")) writeFileSync(file, text);
  else if (readFileSync(file, "utf8") !== text) {
    console.error(`${path} is out of date: run "npm run sample"`);
    process.exitCode = 1;
  }
}
