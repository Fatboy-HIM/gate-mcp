import type { PlatformStatus, SecStatus } from "./types";
import { Chip, formatDate } from "./ui";

/** SEC Nigeria status in a few words, for a chip. The full wording from the reference list goes in the note beside it. */
const SHORT: Record<SecStatus, string> = {
  registered: "SEC registered",
  approval_in_principle: "SEC approval in principle",
  not_registered: "Not SEC registered",
  not_found: "No SEC record found",
};
const TONE: Record<SecStatus, "ok" | "warn" | "bad" | "mute"> = {
  registered: "ok",
  approval_in_principle: "warn",
  not_registered: "bad",
  not_found: "mute",
};

export const secTone = (s: SecStatus) => TONE[s] ?? "mute";

/** "SEC statement of 10 Dec 2026. Checked on 28 Dec 2026." */
export const platformNote = (p: PlatformStatus) => `${p.source}. Checked on ${formatDate(p.checked_on)}.`;

/** The SEC status of one exchange or wallet provider, as a chip with its source and the date the list was checked. */
export function PlatformChip({ p, note = true }: { p: PlatformStatus; note?: boolean }) {
  return (
    <span className="platform-status">
      <span title={`${p.name}: ${p.status_label}. ${platformNote(p)}`}>
        <Chip t={secTone(p.status)}>{SHORT[p.status] ?? p.status_label}</Chip>
      </span>
      {note && <span className="label">{p.status_label}. {platformNote(p)}</span>}
    </span>
  );
}
