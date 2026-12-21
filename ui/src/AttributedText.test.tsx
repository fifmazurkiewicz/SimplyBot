import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AttributedText } from "./AttributedText";

describe("AttributedText", () => {
  it("renders a markdown link to source_url and keeps the rest of the text", () => {
    const { container } = render(
      <AttributedText text="Na podstawie dokumentu „[Taryfa opłat](https://bank.example/taryfa)”, wypłata kosztuje 10 zł." />,
    );
    const link = screen.getByRole("link", { name: "Taryfa opłat" });
    expect(link).toHaveAttribute("href", "https://bank.example/taryfa");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
    expect(container.textContent).toBe(
      "Na podstawie dokumentu „Taryfa opłat”, wypłata kosztuje 10 zł.",
    );
  });

  it("leaves plain text and non-http(s) links untouched", () => {
    for (const text of [
      "Na podstawie dokumentu „Taryfa opłat”, wypłata kosztuje 10 zł.",
      "Zobacz [x](javascript:alert(1)).",
    ]) {
      const { container, unmount } = render(<AttributedText text={text} />);
      expect(screen.queryByRole("link")).toBeNull();
      expect(container.textContent).toBe(text);
      unmount();
    }
  });
});
