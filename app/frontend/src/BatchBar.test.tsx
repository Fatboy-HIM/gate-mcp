import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { BatchBar } from "./BatchBar";
import type { ReviewItem } from "./types";

const mk = (id: string, type: ReviewItem["type"], tx: number, stake: string, desc: string): ReviewItem => ({
  id, type, severity: "BLOCK", tx, stake, when: "2026-11-08", title: desc, description: desc,
});

const picked = [
  mk("sale:1", "sale", 1, "546000.00", "P2P sale BY-3310"),
  mk("sale:2", "sale", 2, "329220.00", "P2P sale B40990"),
  mk("debit:3", "debit", 3, "75000.00", "Debit with no narration"),
];

describe("BatchBar", () => {
  it("shows the total and what is selected", () => {
    render(<BatchBar picked={picked} onLinkExact={() => {}} onCategorise={() => {}} onClear={() => {}} />);
    expect(screen.getByText("₦950,220")).toBeInTheDocument();
    expect(screen.getByText(/across 3 selected/)).toBeInTheDocument();
    expect(screen.getByText(/2 unlinked sales, 1 uncategorised debit/)).toBeInTheDocument();
  });

  it("counts a transaction once and says so in the explanation", async () => {
    const dup = [...picked, mk("basis:1", "sale", 1, "546000.00", "P2P sale BY-3310")];
    render(<BatchBar picked={dup} onLinkExact={() => {}} onCategorise={() => {}} onClear={() => {}} />);
    expect(screen.getByText("₦950,220")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Why this total" }));
    expect(screen.getByText("Already counted")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Why this total" })).toHaveAttribute("aria-expanded", "true");
  });

  it("asks for exactly the selected transactions", async () => {
    const link = vi.fn(), cat = vi.fn(), clear = vi.fn();
    render(<BatchBar picked={picked} onLinkExact={link} onCategorise={cat} onClear={clear} />);
    await userEvent.click(screen.getByRole("button", { name: "Link exact matches" }));
    await userEvent.click(screen.getByRole("button", { name: /Mark 1 as business expense/ }));
    await userEvent.click(screen.getByRole("button", { name: "Clear selection" }));
    expect(link).toHaveBeenCalledWith([1, 2]);
    expect(cat).toHaveBeenCalledWith([3]);
    expect(clear).toHaveBeenCalledOnce();
  });

  it("disables the actions while a request is running", () => {
    render(<BatchBar picked={picked} busy onLinkExact={() => {}} onCategorise={() => {}} onClear={() => {}} />);
    expect(screen.getByRole("button", { name: "Link exact matches" })).toBeDisabled();
  });

  it("offers only the actions that apply to the selection", () => {
    render(<BatchBar picked={[picked[2]!]} onLinkExact={() => {}} onCategorise={() => {}} onClear={() => {}} />);
    expect(screen.queryByRole("button", { name: "Link exact matches" })).toBeNull();
    expect(screen.getByRole("button", { name: /business expense/ })).toBeInTheDocument();
  });
});
