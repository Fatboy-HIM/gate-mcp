import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "./api";
import { isCancelled, ReauthProvider, useReauth } from "./reauth";

afterEach(() => vi.unstubAllGlobals());

function Probe({ action, onResult }: { action: () => Promise<string>; onResult: (r: string) => void }) {
  const confirmed = useReauth();
  return <button onClick={() => confirmed(action).then(onResult, (e) => onResult(isCancelled(e) ? "cancelled" : "failed"))}>go</button>;
}

describe("reauth", () => {
  it("runs the action straight away when no confirmation is needed", async () => {
    const result = vi.fn();
    render(<ReauthProvider><Probe action={async () => "ok"} onResult={result} /></ReauthProvider>);
    await userEvent.click(screen.getByText("go"));
    await waitFor(() => expect(result).toHaveBeenCalledWith("ok"));
  });

  it("asks for the password, then repeats the action once", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response("{}", { status: 200 }))));
    let n = 0;
    const action = vi.fn(async () => { if (n++ === 0) throw new ApiError(403, "Confirm your password.", "reauth"); return "ok"; });
    const result = vi.fn();
    render(<ReauthProvider><Probe action={action} onResult={result} /></ReauthProvider>);
    await userEvent.click(screen.getByText("go"));
    await userEvent.type(await screen.findByLabelText("Password"), "secret");
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(result).toHaveBeenCalledWith("ok"));
    expect(action).toHaveBeenCalledTimes(2);
  });

  it("stays quiet when the person closes the prompt", async () => {
    const action = vi.fn(async () => { throw new ApiError(403, "Confirm your password.", "reauth"); });
    const result = vi.fn();
    render(<ReauthProvider><Probe action={action} onResult={result} /></ReauthProvider>);
    await userEvent.click(screen.getByText("go"));
    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(result).toHaveBeenCalledWith("cancelled"));
    expect(action).toHaveBeenCalledTimes(1);
  });
});
