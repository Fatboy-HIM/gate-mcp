import { Fragment, type ReactNode } from "react";
import notice from "./content/privacy-notice.md?raw";
import { Callout } from "./ui";

/* The notice is written in a small subset of Markdown so lawyers can edit a plain file:
   "## heading", paragraphs, "- list items", pipe tables, **bold**, [text](https://link), and [[placeholder]]
   for anything the company still has to fill in. Nothing is ever injected as HTML. */

export type Block =
  | { t: "h2"; text: string; id: string }
  | { t: "p"; lines: string[] }
  | { t: "ul"; items: string[] }
  | { t: "table"; head: string[]; rows: string[][] };

const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const cells = (line: string) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

export function parseNotice(src: string): Block[] {
  const out: Block[] = [];
  for (const raw of src.replace(/\r\n/g, "\n").split(/\n\s*\n/)) {
    const lines = raw.split("\n").map((l) => l.trimEnd()).filter((l) => l.trim() !== "");
    if (!lines.length) continue;
    if (lines[0]!.startsWith("## ")) {
      const text = lines[0]!.slice(3).trim();
      out.push({ t: "h2", text, id: slug(text) });
      lines.shift();
      if (!lines.length) continue;
    }
    if (lines.every((l) => l.startsWith("- "))) out.push({ t: "ul", items: lines.map((l) => l.slice(2)) });
    else if (lines.every((l) => l.trim().startsWith("|"))) {
      const [head, , ...rows] = lines;
      out.push({ t: "table", head: cells(head!), rows: rows.map(cells) });
    } else if (lines.some((l) => l.startsWith("- "))) {
      // a lead-in line (a bold sub-heading or "You can ask us to:") followed by a list, kept in one block in the source
      const i = lines.findIndex((l) => l.startsWith("- "));
      out.push({ t: "p", lines: lines.slice(0, i) }, { t: "ul", items: lines.slice(i).filter((l) => l.startsWith("- ")).map((l) => l.slice(2)) });
    } else out.push({ t: "p", lines });
  }
  return out;
}

/** Split text into plain pieces and [[placeholders]], matching nested brackets so one placeholder can contain another. */
export function splitPlaceholders(s: string): { ph: boolean; text: string }[] {
  const parts: { ph: boolean; text: string }[] = [];
  let i = 0;
  let plain = "";
  while (i < s.length) {
    if (s.startsWith("[[", i)) {
      let depth = 0;
      let j = i;
      for (; j < s.length; j++) {
        if (s.startsWith("[[", j)) { depth++; j++; }
        else if (s.startsWith("]]", j)) { depth--; j++; if (depth === 0) break; }
      }
      if (depth === 0) {
        if (plain) parts.push({ ph: false, text: plain });
        plain = "";
        parts.push({ ph: true, text: s.slice(i + 2, j - 1).replace(/\[\[/g, "[").replace(/\]\]/g, "]") });
        i = j + 1;
        continue;
      }
    }
    plain += s[i++];
  }
  if (plain) parts.push({ ph: false, text: plain });
  return parts;
}

const SAFE_LINK = /^(https:\/\/|mailto:)/;

function inline(text: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  splitPlaceholders(text).forEach((part, n) => {
    if (part.ph) {
      nodes.push(<mark key={"ph" + n} className="placeholder">[{part.text}]</mark>);
      return;
    }
    const re = /\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)\s]+)\)/g;
    let last = 0;
    let m: RegExpExecArray | null;
    while ((m = re.exec(part.text))) {
      if (m.index > last) nodes.push(part.text.slice(last, m.index));
      if (m[1] !== undefined) nodes.push(<strong key={`b${n}-${m.index}`}>{m[1]}</strong>);
      else if (SAFE_LINK.test(m[3]!)) nodes.push(<a key={`a${n}-${m.index}`} href={m[3]} rel="noopener noreferrer" target="_blank">{m[2]}</a>);
      else nodes.push(m[2]);
      last = m.index + m[0].length;
    }
    if (last < part.text.length) nodes.push(part.text.slice(last));
  });
  return nodes;
}

export const placeholderCount = (src: string) => (src.match(/\[\[/g) ?? []).length;

export function Privacy({ back, signedIn }: { back: string; signedIn: boolean }) {
  const blocks = parseNotice(notice);
  const open = placeholderCount(notice);
  const headings = blocks.filter((b): b is Extract<Block, { t: "h2" }> => b.t === "h2");
  return (
    <div className="privacy-page">
      <article className="privacy stack loose">
        <div className="page-head">
          <div>
            <h1>Privacy notice</h1>
            <p className="desc">How Cee Ledger uses your personal data. Last updated <mark className="placeholder">[date]</mark>.</p>
          </div>
          <div className="actions"><a className="btn sm" href={back}>{signedIn ? "Back to the app" : "Back to sign in"}</a></div>
        </div>
        {open > 0 && (
          <Callout tone="warn" title="This notice is a draft">
            {open} highlighted {open === 1 ? "part" : "parts"} must be completed by the company that runs Cee Ledger, and the whole notice should be reviewed by a Nigerian data protection lawyer, before real people use the app.
          </Callout>
        )}
        <nav aria-label="Sections" className="toc">
          <ol>{headings.map((h) => <li key={h.id}><a href={`#privacy/${h.id}`} onClick={(e) => { e.preventDefault(); document.getElementById(h.id)?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>{h.text}</a></li>)}</ol>
        </nav>
        <div className="prose">
          {blocks.map((b, i) => {
            if (b.t === "h2") return <h2 id={b.id} key={i}>{b.text}</h2>;
            if (b.t === "ul") return <ul key={i}>{b.items.map((it, k) => <li key={k}>{inline(it)}</li>)}</ul>;
            if (b.t === "table")
              return (
                <div className="tablewrap" key={i}>
                  <table>
                    <thead><tr>{b.head.map((h, k) => <th key={k}>{h}</th>)}</tr></thead>
                    <tbody>{b.rows.map((r, k) => <tr key={k}>{r.map((c, j) => <td key={j}>{inline(c)}</td>)}</tr>)}</tbody>
                  </table>
                </div>
              );
            return <p key={i}>{b.lines.map((l, k) => <Fragment key={k}>{k > 0 && <br />}{inline(l)}</Fragment>)}</p>;
          })}
        </div>
      </article>
    </div>
  );
}
