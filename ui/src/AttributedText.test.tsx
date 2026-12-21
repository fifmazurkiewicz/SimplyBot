import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AttributedText } from "./AttributedText";

const text = "Na podstawie „Taryfa opłat”, wypłata kosztuje dziesięć złotych.";

describe("AttributedText", () => {
  it("makes the attributed title a link to source_url and keeps the rest of the text", () => {
    const { container } = render(
      <AttributedText
        text={text}
        knowledgeAnswer={{
          attribution_links: [{ title: "Taryfa opłat", url: "https://bank.example/taryfa" }],
        }}
      />,
    );
    const link = screen.getByRole("link", { name: "Taryfa opłat" });
    expect(link).toHaveAttribute("href", "https://bank.example/taryfa");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
    expect(container.textContent).toBe(text);
  });

  it("shows plain title without url, and ignores non-http(s) urls", () => {
    for (const links of [[], [{ title: "Taryfa opłat", url: "javascript:alert(1)" }]]) {
      const { container, unmount } = render(
        <AttributedText text={text} knowledgeAnswer={{ attribution_links: links }} />,
      );
      expect(screen.queryByRole("link")).toBeNull();
      expect(container.textContent).toBe(text);
      unmount();
    }
  });
});
