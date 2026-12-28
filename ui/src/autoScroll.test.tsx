import { act, fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NewMessagesButton, useAutoScroll } from "./autoScroll";

function Log({ items, active = true }: { items: string[]; active?: boolean }) {
  const ref = useRef<HTMLOListElement>(null);
  const scroll = useAutoScroll(ref, items.join("|"), active);
  return (
    <div>
      <ol ref={ref} onScroll={scroll.onScroll} role="log" aria-label="log">
        {items.map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ol>
      {scroll.unseen ? <NewMessagesButton onClick={scroll.jumpToLatest} /> : null}
    </div>
  );
}

/** jsdom nie liczy layoutu: ustawiamy geometrię ręcznie. */
function geometry(el: HTMLElement, scrollHeight: number, clientHeight = 100) {
  Object.defineProperty(el, "scrollHeight", { configurable: true, value: scrollHeight });
  Object.defineProperty(el, "clientHeight", { configurable: true, value: clientHeight });
}

afterEach(() => vi.restoreAllMocks());

describe("autoprzewijanie logu", () => {
  it("przewija tylko kontener logu: ani window, ani scrollIntoView (które ruszają przodków)", () => {
    const windowScroll = vi.spyOn(window, "scrollTo").mockImplementation(() => {});
    const intoView = vi.fn();
    Element.prototype.scrollIntoView = intoView;
    const { rerender } = render(<Log items={["a"]} />);
    const log = screen.getByRole("log");
    geometry(log, 900);
    rerender(<Log items={["a", "b"]} />);
    expect(log.scrollTop).toBe(900);
    expect(windowScroll).not.toHaveBeenCalled();
    expect(intoView).not.toHaveBeenCalled();
    expect(document.scrollingElement?.scrollTop ?? 0).toBe(0);
    // biome-ignore lint/performance/noDelete: sprzątanie atrapy dodanej na prototypie
    delete (Element.prototype as { scrollIntoView?: unknown }).scrollIntoView;
  });

  it("przewija do najnowszej wiadomości, także gdy ostatnia rośnie (strumień)", () => {
    const { rerender } = render(<Log items={["a"]} />);
    const log = screen.getByRole("log");
    geometry(log, 500);
    rerender(<Log items={["a", "b"]} />);
    expect(log.scrollTop).toBe(500);
    geometry(log, 800);
    rerender(<Log items={["a", "b — dłuższa po dołożeniu zdania"]} />);
    expect(log.scrollTop).toBe(800);
    expect(screen.queryByRole("button", { name: /Nowe wiadomości/ })).toBeNull();
  });

  it("nie wyrywa użytkownika, który przewinął w górę; pokazuje „Nowe wiadomości ↓”", () => {
    const { rerender } = render(<Log items={["a"]} />);
    const log = screen.getByRole("log");
    geometry(log, 500);
    log.scrollTop = 100; // czyta wyżej
    fireEvent.scroll(log);
    geometry(log, 700);
    rerender(<Log items={["a", "b"]} />);
    expect(log.scrollTop).toBe(100);
    expect(screen.getByRole("button", { name: "Nowe wiadomości ↓" })).toBeTruthy();
  });

  it("przycisk wraca na dół i znika; reduced-motion = bez smooth", () => {
    window.matchMedia = vi.fn().mockReturnValue({ matches: true }) as never;
    const { rerender } = render(<Log items={["a"]} />);
    const log = screen.getByRole("log");
    const scrollTo = vi.fn();
    log.scrollTo = scrollTo as never;
    geometry(log, 500);
    log.scrollTop = 0;
    fireEvent.scroll(log);
    rerender(<Log items={["a", "b"]} />);
    act(() => screen.getByRole("button", { name: /Nowe wiadomości/ }).click());
    expect(scrollTo).not.toHaveBeenCalled();
    expect(log.scrollTop).toBe(500);
    expect(screen.queryByRole("button", { name: /Nowe wiadomości/ })).toBeNull();
  });

  it("bez reduced-motion przycisk przewija płynnie", () => {
    window.matchMedia = vi.fn().mockReturnValue({ matches: false }) as never;
    const { rerender } = render(<Log items={["a"]} />);
    const log = screen.getByRole("log");
    const scrollTo = vi.fn();
    log.scrollTo = scrollTo as never;
    geometry(log, 500);
    log.scrollTop = 0;
    fireEvent.scroll(log);
    rerender(<Log items={["a", "b"]} />);
    act(() => screen.getByRole("button", { name: /Nowe wiadomości/ }).click());
    expect(scrollTo).toHaveBeenCalledWith({ top: 500, behavior: "smooth" });
  });

  it("po powrocie na ukryty ekran skacze na dół, nawet po wcześniejszym przewinięciu w górę", () => {
    const { rerender } = render(<Log items={["a"]} />);
    const log = screen.getByRole("log");
    geometry(log, 500);
    log.scrollTop = 0;
    fireEvent.scroll(log);
    rerender(<Log items={["a"]} active={false} />);
    rerender(<Log items={["a", "b"]} active />);
    expect(log.scrollTop).toBe(500);
  });
});
