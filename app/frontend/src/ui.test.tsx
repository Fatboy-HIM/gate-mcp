import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Callout, Empty, Field, formatDate, formatDateTime, plural, Toast } from "./ui";

describe("formatDate", () => {
  it("writes ISO dates the Nigerian way without moving the day", () => {
    expect(formatDate("2026-12-07")).toBe("7 Dec 2026");
    expect(formatDate("2026-09-01")).toBe("1 Sep 2026");
    expect(formatDate(null)).toBe("");
    expect(formatDate("not a date")).toBe("not a date");
  });
  it("shows timestamps in Lagos time", () => {
    expect(formatDateTime("2026-12-07T09:15:00+00:00")).toBe("7 Dec 2026, 10:15");
    expect(formatDateTime("2026-12-07T23:30:00+00:00")).toBe("8 Dec 2026, 00:30");
  });
});

describe("plural", () => {
  it("agrees with the number", () => {
    expect(plural(1, "item")).toBe("1 item");
    expect(plural(2, "entry", "entries")).toBe("2 entries");
  });
});

describe("shared pieces", () => {
  it("a callout names its kind in words", () => {
    render(<Callout tone="danger">Check the figures.</Callout>);
    expect(screen.getByText("That did not work")).toBeInTheDocument();
  });
  it("an empty state shows a heading, a sentence and an action", () => {
    render(<Empty title="Nothing here" action={<button>Add one</button>}>Add the first item.</Empty>);
    expect(screen.getByRole("heading", { name: "Nothing here" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add one" })).toBeInTheDocument();
  });
  it("a field links its label, hint and error to the input", () => {
    render(<Field label="Note" hint="Optional." error="Too short.">{(p) => <input {...p} />}</Field>);
    const input = screen.getByLabelText("Note");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input.getAttribute("aria-describedby")).toMatch(/hint.*err/);
  });
});

describe("Toast", () => {
  it("can be dismissed with its close button", async () => {
    let closed = false;
    render(<Toast text="Statement balance saved." onClose={() => { closed = true; }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Statement balance saved.");
    await userEvent.click(screen.getByRole("button", { name: "Dismiss message" }));
    expect(closed).toBe(true);
  });
});
