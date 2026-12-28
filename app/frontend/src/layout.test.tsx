import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { twoPane, useWindowClass, windowClassFor, WithPane } from "./layout";
import { resetWidth, setWidth } from "./test-width";

afterEach(resetWidth);

describe("window size classes (Material 3 breakpoints)", () => {
  it("maps widths to compact, medium, expanded and large at 600, 840 and 1200", () => {
    expect(windowClassFor(320)).toBe("compact");
    expect(windowClassFor(599)).toBe("compact");
    expect(windowClassFor(600)).toBe("medium");
    expect(windowClassFor(839)).toBe("medium");
    expect(windowClassFor(840)).toBe("expanded");
    expect(windowClassFor(1199)).toBe("expanded");
    expect(windowClassFor(1200)).toBe("large");
    expect(windowClassFor(1920)).toBe("large");
  });

  it("uses the bottom navigation bar on compact, the rail on medium and expanded, and two panes from expanded", () => {
    expect(["compact", "medium", "expanded", "large"].map((c) => twoPane(c as never))).toEqual([false, false, true, true]);
  });

  function Probe() {
    return <span data-testid="wc">{useWindowClass()}</span>;
  }

  it("reads the class from matchMedia, the same way for every width", () => {
    for (const [w, c] of [[390, "compact"], [700, "medium"], [1000, "expanded"], [1400, "large"]] as const) {
      setWidth(w);
      const { unmount } = render(<Probe />);
      expect(screen.getByTestId("wc")).toHaveTextContent(c);
      unmount();
    }
  });

  it("falls back to the large layout where matchMedia is missing", () => {
    act(() => { render(<Probe />); });
    expect(screen.getByTestId("wc")).toHaveTextContent("large");
  });

  it("puts the supporting pane after the main content, labelled, and leaves it out when empty", () => {
    const { rerender } = render(<WithPane label="About this page" pane={<p>Help</p>}><p>Main</p></WithPane>);
    const pane = screen.getByRole("complementary", { name: "About this page" });
    expect(screen.getByText("Main").compareDocumentPosition(pane) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    rerender(<WithPane label="About this page" pane={null}><p>Main</p></WithPane>);
    expect(screen.queryByRole("complementary")).toBeNull();
  });
});
