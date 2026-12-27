import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LandingPage } from "./LandingPage";

describe("LandingPage", () => {
  it("renders the hero heading and both primary calls to action", () => {
    render(<LandingPage onNavigate={vi.fn()} />);
    expect(
      screen.getByRole("heading", { level: 1, name: /run your whole school/i })
    ).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /book a demo/i }).length).toBeGreaterThan(0);
  });

  it("exposes a skip link to main content", () => {
    render(<LandingPage onNavigate={vi.fn()} />);
    expect(screen.getByRole("link", { name: /skip to main content/i })).toHaveAttribute(
      "href",
      "#main"
    );
  });

  /**
   * jsdom has no IntersectionObserver, which is the same situation as a browser
   * where the observer never fires. Content must be visible anyway — otherwise
   * the whole page renders blank.
   */
  it("reveals all content when IntersectionObserver is unavailable", async () => {
    const { container } = render(<LandingPage onNavigate={vi.fn()} />);
    const targets = container.querySelectorAll("[data-reveal]");
    expect(targets.length).toBeGreaterThan(10);
    await waitFor(() => {
      for (const el of targets) {
        expect(el.getAttribute("data-revealed")).toBe("true");
      }
    });
  });

  it("shows final stat values rather than zero when animation cannot run", async () => {
    render(<LandingPage onNavigate={vi.fn()} />);
    const strip = screen.getByRole("region", { name: /at a glance/i });
    await waitFor(() => {
      expect(within(strip).getByText("30")).toBeInTheDocument();
      expect(within(strip).getByText("20")).toBeInTheDocument();
    });
  });

  it("toggles FAQ answers and reports state to assistive tech", async () => {
    render(<LandingPage onNavigate={vi.fn()} />);
    const triggers = screen.getAllByRole("button", { expanded: false });
    const faqTrigger = triggers.find((b) => /poor or intermittent/i.test(b.textContent ?? ""));
    expect(faqTrigger).toBeDefined();

    fireEvent.click(faqTrigger!);
    await waitFor(() => expect(faqTrigger!).toHaveAttribute("aria-expanded", "true"));

    fireEvent.click(faqTrigger!);
    await waitFor(() => expect(faqTrigger!).toHaveAttribute("aria-expanded", "false"));
  });

  it("routes to sign in through the navigate callback", () => {
    const onNavigate = vi.fn();
    render(<LandingPage onNavigate={onNavigate} />);
    fireEvent.click(screen.getAllByRole("button", { name: /^sign in$/i })[0]);
    expect(onNavigate).toHaveBeenCalledWith("/login");
  });

  it("has exactly one h1", () => {
    render(<LandingPage onNavigate={vi.fn()} />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });
});
