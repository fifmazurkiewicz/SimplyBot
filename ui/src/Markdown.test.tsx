import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { joinSentences } from "./finalAnswerText";
import { Markdown } from "./Markdown";

const TABLE = [
  "| Produkt | Bankomaty banku | Za granicą |",
  "|---|---|---|",
  "| **Konto A** | 0 zł | 10 zł |",
  "| Konto B | 5 zł | 12 zł |",
].join("\n");

describe("Markdown (D-154)", () => {
  it("renders a GFM table with column and row headers", () => {
    render(<Markdown text={TABLE} />);
    expect(screen.getByRole("columnheader", { name: "Za granicą" })).toHaveAttribute(
      "scope",
      "col",
    );
    expect(screen.getByRole("rowheader", { name: "Konto A" })).toHaveAttribute("scope", "row");
    expect(screen.getByRole("cell", { name: "12 zł" })).toBeVisible();
    expect(document.querySelector("strong")?.textContent).toBe("Konto A");
  });

  it("renders bullet and numbered lists", () => {
    render(<Markdown text={"- pierwszy\n- drugi\n\n1. krok\n2. krok dwa"} />);
    expect(screen.getAllByRole("list")).toHaveLength(2);
    expect(screen.getAllByRole("listitem")).toHaveLength(4);
  });

  it("never executes or renders raw HTML from the answer", () => {
    const { container } = render(
      <Markdown
        text={
          '<script>window.__xss=1</script> <img src=x onerror="window.__xss=1"> [x](javascript:alert(1))'
        }
      />,
    );
    expect(container.querySelector("script, img")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
    expect((window as unknown as { __xss?: number }).__xss).toBeUndefined();
    expect(container.textContent).toContain("<script>");
  });

  it("renders https links with noopener", () => {
    render(<Markdown text="Zobacz [Taryfa](https://bank.example/t)." />);
    const link = screen.getByRole("link", { name: "Taryfa" });
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("joins markdown blocks in separate paragraphs, plain sentences with a space", () => {
    expect(joinSentences(["A.", "B."])).toBe("A. B.");
    expect(joinSentences(["Intro.", TABLE])).toBe(`Intro.\n\n${TABLE}`);
  });
});
