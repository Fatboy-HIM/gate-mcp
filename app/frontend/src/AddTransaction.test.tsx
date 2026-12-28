import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AddTransaction } from "./AddTransaction";

const accounts = [{ id: 7, name: "GTBank", kind: "bank", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 0 },
                  { id: 8, name: "Bybit", kind: "exchange", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 0 },
                  { id: 9, name: "Quidax", kind: "exchange", opening_balance: "0.00", opening_as_of: null, archived: false, rows: 0, platform: "quidax",
                    platform_status: { name: "Quidax", status: "registered", status_label: "Registered with SEC Nigeria", since: "2026-12-10", source: "SEC statement of 10 Dec 2026", checked_on: "2026-12-28" } }];

function mock() {
  const posts: Record<string, string>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/accounts/")) return new Response(JSON.stringify(accounts), { status: 200 });
    posts.push(JSON.parse(String(init?.body)));
    return new Response(JSON.stringify({ id: 1 }), { status: 201 });
  }));
  return posts;
}
afterEach(() => vi.unstubAllGlobals());

describe("AddTransaction", () => {
  it("records money going out as a negative naira amount, with commas typed the way people write them", async () => {
    const posts = mock();
    const toast = vi.fn();
    render(<AddTransaction ws={1} role="owner" toast={toast} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Money went out/));
    expect(screen.queryByRole("option", { name: "Bybit" })).toBeNull(); // only bank accounts for money in and out
    await userEvent.selectOptions(screen.getByLabelText("Account"), "7");
    await userEvent.type(screen.getByLabelText("Amount paid (₦)"), "180,000");
    expect(screen.getByText("Reads as ₦180,000.00.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Description"), "Shop rent, November");
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(posts[0]).toMatchObject({ account: "7", kind: "bank_out", fiat_amount: "-180000", description: "Shop rent, November" });
    expect(posts[0]?.own_rate).toBeUndefined();
    expect(toast).toHaveBeenCalled();
  });

  it("keeps the rate on the record beside a P2P sale, and explains the stablecoin price when it is left empty", async () => {
    const posts = mock();
    render(<AddTransaction ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Sold crypto to a person/));
    await userEvent.selectOptions(screen.getByLabelText("Account"), "8");
    await userEvent.type(screen.getByLabelText("Coin"), "usdt");
    await userEvent.type(screen.getByLabelText("Coins sold"), "200");
    await userEvent.type(screen.getByLabelText("Amount received (₦)"), "314000");
    expect(screen.getByText(/Cee Ledger shows ₦1,570.00, your price per coin/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Type of coin"), "2");
    await userEvent.type(screen.getByLabelText(/Rate on your record/), "1,575");
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(posts[0]).toMatchObject({ kind: "p2p_sale", asset: "USDT", units: "200", fiat_amount: "314000", category: "2", own_rate: "1575" });
  });

  it("marks a sale made directly with a person, so no withholding is credited for it", async () => {
    const posts = mock();
    render(<AddTransaction ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Sold crypto to a person/));
    await userEvent.selectOptions(screen.getByLabelText("Account"), "8");
    await userEvent.type(screen.getByLabelText("Coin"), "btc");
    await userEvent.type(screen.getByLabelText("Coins sold"), "0.01");
    await userEvent.type(screen.getByLabelText("Amount received (₦)"), "910000");
    await userEvent.click(screen.getByLabelText(/Made directly with a person/));
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(posts[0]).toMatchObject({ kind: "p2p_sale", asset: "BTC", off_platform: true });
  });

  it("does not offer the direct-trade mark on an exchange sale", async () => {
    mock();
    render(<AddTransaction ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Sold crypto on an exchange/));
    expect(screen.queryByLabelText(/Made directly with a person/)).toBeNull();
  });

  it("asks for a reward's dollar value on the day it became yours, unless it had no market price", async () => {
    const posts = mock();
    render(<AddTransaction ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Received a reward/));
    expect(screen.getByLabelText("Date it became yours")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Account"), "8");
    await userEvent.type(screen.getByLabelText("Coin"), "xyz");
    await userEvent.type(screen.getByLabelText("Coins received"), "500");
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(screen.getByText(/Enter the dollar value on the day/)).toBeInTheDocument();
    expect(posts).toHaveLength(0);
    await userEvent.click(screen.getByLabelText(/It had no market price that day/));
    expect(screen.queryByLabelText("Dollar value on the day ($)")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(posts[0]).toMatchObject({ kind: "reward", asset: "XYZ", units: "500", no_market_value: true });
    expect(posts[0]?.usd_amount).toBeUndefined();
  });

  it("does not send anything until the required fields are filled", async () => {
    const posts = mock();
    render(<AddTransaction ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Money came in/));
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(screen.getByText("Choose the account.")).toBeInTheDocument();
    expect(screen.getByText(/Enter the amount in naira/)).toBeInTheDocument();
    expect(posts).toHaveLength(0);
  });

  it("tells an accountant that only the owner adds transactions", async () => {
    mock();
    render(<AddTransaction ws={1} role="accountant" toast={() => {}} onChanged={() => {}} />);
    expect(await screen.findByText("Only the account owner adds transactions")).toBeInTheDocument();
  });

  it("records a gift received with the cost taken over from the giver, and a gift given away", async () => {
    const posts = mock();
    render(<AddTransaction ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Received as a gift/));
    await userEvent.selectOptions(screen.getByLabelText("Account"), "8");
    await userEvent.type(screen.getByLabelText("Coin"), "eth");
    await userEvent.type(screen.getByLabelText("Coins received"), "0.5");
    expect(screen.getByText(/What the giver last paid in an arm's-length deal/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(screen.getByText(/Enter your cost in dollars/)).toBeInTheDocument();
    expect(posts).toHaveLength(0);
    await userEvent.type(screen.getByLabelText("Your cost in dollars"), "1,250.00");
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(posts[0]).toMatchObject({ kind: "gift_in", asset: "ETH", units: "0.5", usd_amount: "1250.00" });

    await userEvent.click(screen.getByLabelText(/Given away as a gift/));
    expect(screen.getByText("A gift is not taxed for the giver (Nigeria Tax Act 2025 s.54).")).toBeInTheDocument();
    expect(screen.queryByLabelText("Your cost in dollars")).toBeNull();
  });

  it("asks an NFT's role, and records a connected-person sale with its market value and the VAT inside its fee", async () => {
    const posts = mock();
    render(<AddTransaction ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Sold crypto on an exchange/));
    await userEvent.selectOptions(screen.getByLabelText("Account"), "9");
    expect(screen.getByText("SEC registered")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Coin"), "art");
    await userEvent.type(screen.getByLabelText("Coins sold"), "1");
    await userEvent.type(screen.getByLabelText("Amount received (₦)"), "1500000");
    expect(screen.queryByLabelText("NFT role")).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Type of coin"), "5");
    await userEvent.click(screen.getByLabelText(/Made with a connected person/));
    expect(screen.queryByLabelText(/VAT shown in the fee/)).toBeNull();
    await userEvent.type(screen.getByLabelText(/Fee paid in dollars/), "10");
    await userEvent.type(screen.getByLabelText(/VAT shown in the fee/), "12");
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(screen.getByText("Say whether you made the NFT or bought it.")).toBeInTheDocument();
    expect(screen.getByText(/Enter the market value in dollars/)).toBeInTheDocument();
    expect(screen.getByText("The VAT can't be more than the fee.")).toBeInTheDocument();
    expect(posts).toHaveLength(0);
    await userEvent.selectOptions(screen.getByLabelText("NFT role"), "creator");
    await userEvent.type(screen.getByLabelText("Market value in dollars at the time"), "1,200");
    await userEvent.clear(screen.getByLabelText(/VAT shown in the fee/));
    await userEvent.type(screen.getByLabelText(/VAT shown in the fee/), "0.70");
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    expect(posts[0]).toMatchObject({ kind: "sale", category: "5", nft_role: "creator", connected_person: true, market_usd: "1200", fee_usd: "10", fee_vat_usd: "0.70" });
  });

  it("sends none of the new marks on a plain sale", async () => {
    const posts = mock();
    render(<AddTransaction ws={1} role="owner" toast={() => {}} onChanged={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Sold crypto on an exchange/));
    await userEvent.selectOptions(screen.getByLabelText("Account"), "8");
    await userEvent.type(screen.getByLabelText("Coin"), "btc");
    await userEvent.type(screen.getByLabelText("Coins sold"), "0.01");
    await userEvent.type(screen.getByLabelText("Amount received (₦)"), "910000");
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    for (const k of ["nft_role", "connected_person", "market_usd", "fee_usd", "fee_vat_usd"]) expect(posts[0]?.[k]).toBeUndefined();
  });
});
