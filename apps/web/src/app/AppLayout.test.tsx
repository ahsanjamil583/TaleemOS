import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AppLayout } from "./AppLayout";

describe("AppLayout", () => {
  it("renders skip link, active nav aria-current, collapse toggle, and accessible mobile drawer", () => {
    const onNavigate = vi.fn();
    render(
      <AppLayout
        schoolName="Al-Noor Academy"
        activePath="/teach"
        menuItems={[
          { key: "teach", label: "Teaching Today", path: "/teach" },
          { key: "students", label: "Students", path: "/office/students" },
        ]}
        isSignedIn={true}
        userEmail="teacher@example.test"
        userName="Sana Tariq"
        roleLabel="Teacher"
        onNavigate={onNavigate}
      >
        <div>Page Content</div>
      </AppLayout>
    );

    // In the sidebar card and in the top bar.
    expect(screen.getAllByText("Teacher")).toHaveLength(2);
    expect(screen.getByText("Sana Tariq")).toBeInTheDocument();
    expect(screen.getByText("Skip to main content")).toHaveAttribute("href", "#main-content");
    const teachBtn = screen.getByRole("button", { name: "Teaching Today" });
    expect(teachBtn).toHaveAttribute("aria-current", "page");

    const collapseBtn = screen.getByRole("button", { name: /collapse sidebar/i });
    expect(collapseBtn).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(collapseBtn);
    expect(screen.getByRole("button", { name: /expand sidebar/i })).toHaveAttribute(
      "aria-expanded",
      "false"
    );

    const mobileBtn = screen.getByRole("button", { name: /open navigation menu/i });
    fireEvent.click(mobileBtn);
    expect(screen.getByRole("dialog", { name: /navigation menu/i })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: /navigation menu/i })).not.toBeInTheDocument();
  });
});
