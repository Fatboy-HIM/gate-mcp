import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Import } from "./Import";

const accounts = [{ id: 7, name: "GTBank", kind: "bank", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 0 },
                  { id: 8, name: "Binance", kind: "exchange", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 0 }];
const preview = (over = {}) => ({
  kind: "csv", rows_total: 2, counts: { new: 1, duplicate: 1, possible: 0, empty: 0 }, warnings: ["Dates look like month/day/year in this file, so they were read that way."], skipped_lines: 0,
  opening: "1000.00", closing: "1500.00", balance_breaks: [], first: "2026-11-01", last: "2026-11-02", money_in: "500.00", money_out: "0.00", committed: false, added: 0,
  rows: [{ line: 2, on: "2026-11-01", description: "NIP/JOHN", reference: "S1", amount: "500.00", status: "new", balance_break: false },
         { line: 3, on: "2026-11-02", description: "OLD ROW", reference: "", amount: "-20.00", status: "duplicate", balance_break: false }], ...over,
});

function mock(handler: (init?: RequestInit) => Response) {
  const posts: FormData[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/accounts/")) return new Response(JSON.stringify(accounts), { status: 200 });
    if (url.endsWith("/debit-suggestions/")) return new Response("[]", { status: 200 });
    posts.push(init?.body as FormData);
    return handler(init);
  }));
  return posts;
}
afterEach(() => vi.unstubAllGlobals());
const pick = async (name = "s.csv") => {
  await screen.findByText("GTBank");
  await userEvent.selectOptions(screen.getByLabelText("Account"), "7");
  await userEvent.upload(screen.getByLabelText(/Statement file/), new File(["x"], name, { type: "text/csv" }));
};

describe("Import", () => {
  it("lists only bank accounts, previews first, then saves on request", async () => {
    const posts = mock((init) => new Response(JSON.stringify(preview((init?.body as FormData).get("commit") ? { committed: true, added: 1 } : {})), { status: 200 }));
    const toast = vi.fn();
    render(<Import ws={1} role="owner" toast={toast} onChanged={() => {}} />);
    await pick();
    expect(screen.queryByRole("option", { name: "Binance" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Read the statement" }));
    expect(await screen.findByText("What Cee Ledger read")).toBeInTheDocument();
    expect(screen.getByText(/month\/day\/year/)).toBeInTheDocument();
    expect(posts[0]!.get("commit")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Add 1 row" }));
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Added 1 row from the statement."));
    expect(posts[1]!.get("commit")).toBe("1");
  });

  it("asks for the password when a PDF is locked and says why a file was refused", async () => {
    mock(() => new Response(JSON.stringify({ error: "This PDF needs a password.", code: "password" }), { status: 422 }));
    render(<Import ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await pick("s.pdf");
    await userEvent.click(screen.getByRole("button", { name: "Read the statement" }));
    expect(await screen.findByText("This PDF needs a password.")).toBeInTheDocument();
    expect(screen.getByLabelText(/PDF password/)).toBeInTheDocument();
  });

  it("is for the owner only", async () => {
    mock(() => new Response("{}"));
    render(<Import ws={1} role="accountant" toast={() => {}} onChanged={() => {}} />);
    expect(screen.getByText("Only the account owner imports statements")).toBeInTheDocument();
  });
});
