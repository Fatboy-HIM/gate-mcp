import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Invitations } from "./Invitations";

const invite = { id: 4, workspace: "Jessie I.", from: "jessie", access_ends: "2027-03-31", expires_at: "2026-12-30T10:00:00Z" };
afterEach(() => vi.unstubAllGlobals());

describe("Invitations", () => {
  it("shows nothing when there is nothing to answer", () => {
    const { container } = render(<Invitations invites={[]} onAnswered={() => {}} toast={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("says who is asking, what access means, and that nothing is shared until accepted", () => {
    render(<Invitations invites={[invite]} onAnswered={() => {}} toast={() => {}} />);
    expect(screen.getByText("jessie has invited you to Jessie I.")).toBeInTheDocument();
    expect(screen.getByText(/You will not see their tax identification number/)).toBeInTheDocument();
    expect(screen.getByText(/Access would end on 31 Mar 2027/)).toBeInTheDocument();
  });

  it("accepts and declines through the server, and refreshes", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => { calls.push(url); return new Response("{}", { status: 200 }); }));
    const toast = vi.fn();
    const done = vi.fn();
    render(<Invitations invites={[invite]} onAnswered={done} toast={toast} />);
    await userEvent.click(screen.getByRole("button", { name: "Accept" }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(calls[0]).toBe("/api/invitations/4/accept/");
    expect(toast).toHaveBeenCalledWith("Invitation accepted. You can now open Jessie I.");
    await userEvent.click(screen.getByRole("button", { name: "Decline" }));
    await waitFor(() => expect(calls[1]).toBe("/api/invitations/4/decline/"));
  });

  it("explains when the invitation is no longer open", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: "That invitation is no longer open.", code: "gone" }), { status: 400 })));
    render(<Invitations invites={[invite]} onAnswered={() => {}} toast={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(await screen.findByText("That invitation is no longer open.")).toBeInTheDocument();
  });
});
