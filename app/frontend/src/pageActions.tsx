import { createContext, useContext, type ReactNode } from "react";
import { createPortal } from "react-dom";

/**
 * A place on the right of the page heading where a page can put its own controls (Home's year picker), so they sit on
 * the heading's line as in Xero rather than in a row of their own. App.tsx provides the element.
 */
export const PageActionsSlot = createContext<HTMLElement | null>(null);

export function PageActions({ children }: { children: ReactNode }) {
  const el = useContext(PageActionsSlot);
  return el ? createPortal(children, el) : <div className="page-actions-inline">{children}</div>;
}
