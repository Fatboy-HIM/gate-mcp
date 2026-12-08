import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Login } from "./Login";

afterEach(() => vi.unstubAllGlobals());

function mock(routes: Record<string, [number, unknown]>) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    calls.push(url);
    const hit = Object.entries(routes).find(([k]) => url.endsWith(k));
    const [status, body] = hit?.[1] ?? [200, {}];
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  }));
  return calls;
}

describe("Login", () => {
  it("signs in with a password alone when there is no second step", async () => {
    mock({ "/auth/login/": [200, { step: "done" }] });
    const done = vi.fn();
    render(<Login onDone={done} />);
    await userEvent.type(screen.getByLabelText("Username"), "ada");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse");
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    await waitFor(() => expect(done).toHaveBeenCalled());
  });

  it("asks for a code when the account has two-factor sign-in", async () => {
    const calls = mock({ "/auth/login/": [200, { step: "code" }], "/auth/login/code/": [200, { step: "done" }] });
    const done = vi.fn();
    render(<Login onDone={done} />);
    await userEvent.type(screen.getByLabelText("Username"), "ada");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse");
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    const box = await screen.findByLabelText(/code/i);
    expect(done).not.toHaveBeenCalled();
    await userEvent.type(box, "123456");
    await userEvent.click(screen.getByRole("button", { name: /^(confirm|continue|sign in|verify)/i }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(calls.some((c) => c.endsWith("/auth/login/code/"))).toBe(true);
  });

  it("shows the server's reason for a wrong password and stays on the first step", async () => {
    mock({ "/auth/login/": [400, { error: "That username and password do not match.", code: "bad_login" }] });
    render(<Login onDone={() => {}} />);
    await userEvent.type(screen.getByLabelText("Username"), "ada");
    await userEvent.type(screen.getByLabelText("Password"), "nope");
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/do not match/);
  });

  it("links to the privacy notice and shows the signed-out notice", () => {
    render(<Login onDone={() => {}} notice="You were signed out after a period of no activity." />);
    expect(screen.getByRole("link", { name: "Privacy notice" })).toHaveAttribute("href", "#privacy");
    expect(screen.getByText(/signed out after a period/)).toBeInTheDocument();
  });
});
