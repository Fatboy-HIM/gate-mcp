import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CreditPicker } from "./CreditPicker";

afterEach(() => vi.unstubAllGlobals());

const rows = [
  { id: 10, on: "2026-11-02", amount: "398640.00", difference: "0.00", days: 1, score: "0.97", account: "GTBank", description: "NIP/JOHN DOE", reference: "" },
  { id: 7, on: "2026-11-01", amount: "399000.00", difference: "360.00", days: 0, score: "0.98", account: "GTBank", description: "TRF FROM A OKAFOR", reference: "9912" },
];
const sale = { tx: 4, amount: "398640.00", when: "2026-11-01", label: "Binance P2P B41092" };

function setup(list = rows) {
  const posts: unknown[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === "POST") { posts.push(JSON.parse(String(init.body))); return Promise.resolve(new Response(JSON.stringify({ ok: true }), { status: 201 })); }
    return Promise.resolve(new Response(JSON.stringify(url.includes("all=1") ? [...list, { ...rows[0]!, id: 99, amount: "5000.00", difference: "-393640.00", days: -90 }] : list), { status: 200 }));
  }));
  const linked = vi.fn();
  render(<CreditPicker open onClose={() => {}} ws={1} sale={sale} onLinked={linked} />);
  return { posts, linked };
}

describe("CreditPicker", () => {
  it("links an exact credit in one step", async () => {
    const { posts, linked } = setup();
    await userEvent.click(await screen.findByRole("radio", { name: /398,640\.00/ }));
    expect(screen.queryByText("The amounts are different")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Link this credit" }));
    await waitFor(() => expect(linked).toHaveBeenCalledWith("Linked to the bank credit."));
    expect(posts[0]).toEqual({ sale: 4, credit: 10, accept_difference: false });
  });

  it("will not link a credit with a different amount until the difference is accepted", async () => {
    const { posts } = setup();
    await userEvent.click(await screen.findByRole("radio", { name: /399,000\.00/ }));
    const link = screen.getByRole("button", { name: "Link this credit" });
    expect(screen.getByText("The amounts are different")).toBeInTheDocument();
    expect(link).toBeDisabled();
    await userEvent.click(screen.getByRole("switch", { name: "I accept this difference" }));
    await userEvent.click(link);
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toEqual({ sale: 4, credit: 7, accept_difference: true });
  });

  it("offers every unlinked credit when none is close", async () => {
    setup([]);
    expect(await screen.findByText("No close bank credits")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show every unlinked credit" }));
    expect(await screen.findByRole("radio", { name: /5,000\.00/ })).toBeInTheDocument();
  });
});
