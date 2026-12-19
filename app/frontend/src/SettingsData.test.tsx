import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SettingsData } from "./SettingsData";

afterEach(() => vi.unstubAllGlobals());

const row = (over: object) => ({ id: 1, kind: "access", kind_label: "Get a copy of my data", detail: "", status: "open", response: "",
  created_at: "2026-12-19T10:00:00Z", due_on: "2027-01-18", closed_at: null, ...over });

describe("Your data requests", () => {
  it("tells the person when we aim to reply to an open request", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify([row({})]), { status: 200 })));
    render(<SettingsData ws={1} role="accountant" toast={() => {}} />);
    expect(await screen.findByText("No reply yet. We aim to reply by 18 Jan 2027.")).toBeInTheDocument();
  });

  it("shows the reply once there is one, and no target date", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify([row({ status: "done", response: "Your copy is attached." })]), { status: 200 })));
    render(<SettingsData ws={1} role="accountant" toast={() => {}} />);
    expect(await screen.findByText("Your copy is attached.")).toBeInTheDocument();
    expect(screen.queryByText(/We aim to reply by/)).not.toBeInTheDocument();
  });
});
