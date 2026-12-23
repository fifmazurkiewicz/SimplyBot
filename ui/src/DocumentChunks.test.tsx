import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DocumentChunks } from "./DocumentChunks";

const chunk = (n: number, extra: Record<string, unknown> = {}) => ({
  chunk_id: `c${n}`,
  text: `fragment ${n}`,
  kind: "text",
  page: n,
  page_end: null,
  section: null,
  ...extra,
});

function serve(...responses: Response[]) {
  const mock = vi.fn(async (_url: string) => responses.shift() ?? Response.error());
  vi.stubGlobal("fetch", mock);
  return mock;
}

function show(status = "completed", onSessionExpired = vi.fn()) {
  render(
    <DocumentChunks
      docId="d1"
      groupId="pkobp"
      status={status}
      onSessionExpired={onSessionExpired}
    />,
  );
  return onSessionExpired;
}

describe("Podgląd fragmentów dokumentu", () => {
  it("pokazuje tekst, strony, sekcję i rodzaj, a „Pokaż więcej” dokłada kolejne", async () => {
    const fetchMock = serve(
      Response.json({
        items: [chunk(1, { page_end: 2, section: "Opłaty", kind: "table" })],
        next_offset: 1,
      }),
      Response.json({ items: [chunk(3)], next_offset: null }),
    );
    show();

    expect(await screen.findByText("fragment 1")).toBeInTheDocument();
    expect(screen.getByText("Strony 1–2")).toBeInTheDocument();
    expect(screen.getByText("Sekcja: Opłaty")).toBeInTheDocument();
    expect(screen.getByText("tabela")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Pokaż więcej fragmentów" }));
    expect(await screen.findByText("fragment 3")).toBeInTheDocument();
    expect(screen.getByText("fragment 1")).toBeInTheDocument();
    expect(screen.getByText("fragment 3").closest("li")).toHaveFocus();
    expect(String(fetchMock.mock.calls[1][0])).toContain("group_id=pkobp&offset=1");
    expect(screen.queryByRole("button", { name: /Pokaż więcej/ })).not.toBeInTheDocument();
  });

  it("dokument w trakcie ingestu nie odpytuje serwera", () => {
    const fetchMock = serve();
    show("indexing");
    expect(screen.getByRole("status")).toHaveTextContent(/jeszcze przetwarzany/);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("brak fragmentów ma własny komunikat", async () => {
    serve(Response.json({ items: [], next_offset: null }));
    show();
    expect(await screen.findByText(/nie ma żadnych fragmentów/)).toBeInTheDocument();
  });

  it("błąd indeksu pozwala spróbować ponownie", async () => {
    serve(
      Response.json({ detail: "index_unavailable" }, { status: 503 }),
      Response.json({ items: [chunk(1)], next_offset: null }),
    );
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent(/Indeks wyszukiwania/);
    await userEvent.click(screen.getByRole("button", { name: "Spróbuj ponownie" }));
    expect(await screen.findByText("fragment 1")).toBeInTheDocument();
  });

  it("dokument w koszu nie proponuje ponawiania", async () => {
    serve(Response.json({ detail: "document_in_trash" }, { status: 409 }));
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent(/w koszu/);
    expect(screen.queryByRole("button", { name: "Spróbuj ponownie" })).not.toBeInTheDocument();
  });

  it("wygasła sesja wylogowuje", async () => {
    serve(Response.json({ detail: "unauthenticated" }, { status: 401 }));
    const expired = show();
    await vi.waitFor(() => expect(expired).toHaveBeenCalled());
  });
});
