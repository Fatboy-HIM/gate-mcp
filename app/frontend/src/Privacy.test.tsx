import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import notice from "./content/privacy-notice.md?raw";
import { parseNotice, Privacy, placeholderCount, splitPlaceholders } from "./Privacy";

describe("notice parser", () => {
  it("reads headings, lists, tables and paragraphs", () => {
    const b = parseNotice("## Who we are\n\nA paragraph.\n\n- one\n- two\n\n| A | B |\n|---|---|\n| 1 | 2 |");
    expect(b.map((x) => x.t)).toEqual(["h2", "p", "ul", "table"]);
    expect(b[0]).toMatchObject({ id: "who-we-are" });
  });

  it("keeps a lead-in line and its list apart", () => {
    const b = parseNotice("You can ask us to:\n- see it\n- fix it");
    expect(b.map((x) => x.t)).toEqual(["p", "ul"]);
  });

  it("matches nested placeholders as one piece", () => {
    const parts = splitPlaceholders("Call [[phone [[format]]]] today");
    expect(parts.filter((p) => p.ph)).toHaveLength(1);
    expect(parts.map((p) => p.text).join("")).toContain("Call ");
  });

  it("counts placeholders", () => {
    expect(placeholderCount("[[a]] and [[b]]")).toBe(2);
  });
});

describe("privacy page", () => {
  it("shows the draft warning and highlights what is missing", () => {
    render(<Privacy back="#review" signedIn={false} />);
    expect(screen.getByRole("heading", { name: "Privacy notice" })).toBeInTheDocument();
    expect(screen.getByText("This notice is a draft")).toBeInTheDocument();
    expect(document.querySelectorAll("mark.placeholder").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Back to sign in" })).toHaveAttribute("href", "#review");
  });

  it("covers the headings the NDPA asks a notice to cover", () => {
    const h = parseNotice(notice).filter((b) => b.t === "h2").map((b) => (b as { text: string }).text.toLowerCase()).join(" | ");
    for (const w of ["who we are", "collect", "how long we keep it", "rights", "children", "contact"]) expect(h).toContain(w);
    expect(notice.toLowerCase()).toContain("nigeria data protection commission");
  });

  it("never turns a javascript link into a link", () => {
    expect(parseNotice("[x](javascript:alert(1))")[0]).toMatchObject({ t: "p" });
    // rendering is covered by SAFE_LINK; make sure the shipped notice has no unsafe URL either
    expect(notice).not.toMatch(/\]\((?!https:|mailto:)/);
  });
});
