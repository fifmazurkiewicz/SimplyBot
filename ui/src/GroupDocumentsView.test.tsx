import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { fakeBotCore, sse, type TestMe } from "./test/fakeServer";

const ADMIN: TestMe = {
  id: "a1",
  login: "admin",
  role: "admin",
  must_change_password: false,
};

describe("Dokumenty grupy (admin)", () => {
  it("lista i upload PDF woła API grupy simplybot", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    expect(await screen.findByRole("heading", { name: "Dokumenty grupy" })).toBeInTheDocument();
    expect(await screen.findByText(/w grupie simplybot/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wgraj dokument" })).toBeInTheDocument();
    expect(await screen.findByText(/brak dokumentów/i)).toBeInTheDocument();

    const file = new File(["%PDF-1.4"], "toip.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Plik dokumentu"), file);
    await user.click(screen.getByRole("button", { name: "Wgraj do grupy" }));

    expect(await screen.findByText(/plik przyjęty/i)).toBeInTheDocument();
    await waitFor(() => {
      const uploadCall = fetchMock.mock.calls.find(
        ([url, init]) =>
          String(url).split("?")[0].endsWith("/v1/group-documents") &&
          String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST",
      );
      expect(uploadCall).toBeTruthy();
      expect((uploadCall?.[1] as RequestInit | undefined)?.body).toBeInstanceOf(FormData);
    });
    expect(await screen.findByText(/^Indeksowanie:/)).toBeInTheDocument();
  });

  it("gdy job jest już gotowy, lista pokazuje „gotowy” od razu, bez czekania na polling", async () => {
    const user = userEvent.setup();
    let indexed = false;
    let uploaded = false;
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    const doc = () => ({
      doc_id: "d1",
      filename: "a.pdf",
      title: "a.pdf",
      status: indexed ? "completed" : "queued",
      job_id: "j1",
    });
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input).split("?")[0];
      if (path.endsWith("/v1/group-documents/jobs/j1")) {
        indexed = true;
        return Response.json({ job_id: "j1", doc_id: "d1", status: "completed" });
      }
      if (path.endsWith("/v1/group-documents")) {
        const post = (init as RequestInit | undefined)?.method === "POST";
        uploaded ||= post;
        return Response.json(
          { group_id: "simplybot", documents: uploaded ? [doc()] : [] },
          { status: post ? 202 : 200 },
        );
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    const file = new File(["%PDF-1.4"], "a.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Plik dokumentu"), file);
    await user.click(screen.getByRole("button", { name: "Wgraj do grupy" }));

    const list = await screen.findByRole("list", { name: "Lista dokumentów grupy" });
    // Domyślny limit waitFor (1 s) jest krótszy niż polling (4 s).
    await waitFor(() => expect(list).toHaveTextContent("gotowy"));
  });

  it("lista 403 pokazuje polski komunikat zamiast forbidden", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (
        url.split("?")[0].endsWith("/v1/group-documents") &&
        String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "GET"
      ) {
        return Response.json({ detail: "forbidden" }, { status: 403 });
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Brak uprawnień do przeglądania dokumentów grupy/,
    );
  });

  it("pokazuje polski błąd dla nie-PDF z API", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (
        url.split("?")[0].endsWith("/v1/group-documents") &&
        String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST"
      ) {
        return Response.json({ detail: "not_pdf" }, { status: 422 });
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    // Nazwa .pdf przechodzi accept=; treść nie-PDF → API zwraca not_pdf.
    const file = new File(["not-a-pdf"], "fake.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Plik dokumentu"), file);
    await user.click(screen.getByRole("button", { name: "Wgraj do grupy" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/wybierz plik pdf/i);
  });

  it("Wgraj ma aria-busy podczas uploadu", async () => {
    const user = userEvent.setup();
    let finish!: () => void;
    const gate = new Promise<void>((resolve) => {
      finish = resolve;
    });
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (
        url.split("?")[0].endsWith("/v1/group-documents") &&
        String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST"
      ) {
        await gate;
        return Response.json(
          {
            group_id: "simplybot",
            documents: [
              {
                doc_id: "d1",
                filename: "a.pdf",
                title: "a.pdf",
                status: "queued",
                job_id: "j1",
              },
            ],
          },
          { status: 202 },
        );
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    const file = new File(["%PDF-1.4"], "a.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Plik dokumentu"), file);
    const submit = screen.getByRole("button", { name: "Wgraj do grupy" });
    await user.click(submit);
    const busy = await screen.findByRole("button", { name: "Wgrywanie…" });
    expect(busy).toBeDisabled();
    expect(busy).toHaveAttribute("aria-busy", "true");
    finish();
    expect(await screen.findByText(/plik przyjęty/i)).toBeInTheDocument();
  });

  function withListing(documents: unknown[], formats = ["pdf"]) {
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const method = String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase();
      if (String(input).split("?")[0].endsWith("/v1/group-documents") && method === "GET") {
        return Response.json({
          group_id: "simplybot",
          documents,
          upload: { formats, max_bytes: 25 * 1024 * 1024 },
        });
      }
      return impl?.(input, init) as Promise<Response>;
    });
    return fetchMock;
  }

  const doc = (name: string, status: string) => ({
    doc_id: name,
    filename: name,
    title: name,
    status,
    job_id: null,
  });

  it("lista pokazuje tytuł i datę, „Najnowsze” sortuje po created_at, a szukanie działa po tytule", async () => {
    const user = userEvent.setup();
    withListing([
      {
        ...doc("a.pdf", "completed"),
        title: "Stary regulamin",
        created_at: "2026-01-05T10:00:00Z",
      },
      {
        ...doc("b.pdf", "completed"),
        title: "Nowy cennik",
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-10T10:00:00Z",
      },
      { ...doc("c.pdf", "completed"), title: "Bez daty" },
    ]);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    const list = await screen.findByRole("list", { name: "Lista dokumentów grupy" });
    const names = () =>
      within(list)
        .getAllByRole("listitem")
        .map((li) => li.querySelector(".doc-name")?.textContent);
    expect(names()).toEqual(["Nowy cennik", "Stary regulamin", "Bez daty"]);
    expect(within(list).getAllByText(/^Dodano /)).toHaveLength(2);
    expect(within(list).getByText(/zmieniono/)).toBeInTheDocument();
    expect(within(list).queryByText("b.pdf")).not.toBeInTheDocument();
    await user.type(screen.getByRole("searchbox", { name: "Szukaj dokumentu" }), "cennik");
    expect(names()).toEqual(["Nowy cennik"]);
  });

  it("pokazuje formaty i limit rozmiaru oraz odrzuca DOCX przy wyłączonej fladze", async () => {
    const user = userEvent.setup({ applyAccept: false });
    withListing([]);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    expect(await screen.findByText(/Akceptowane formaty: PDF, maks\. 25 MB/)).toBeInTheDocument();
    const docx = new File(["PK"], "umowa.docx");
    await user.upload(screen.getByLabelText("Plik dokumentu"), docx);
    expect(await screen.findByRole("alert")).toHaveTextContent(/wybierz plik pdf/i);
    expect(screen.queryByRole("button", { name: "Wgraj do grupy" })).not.toBeInTheDocument();
  });

  it("przy włączonej fladze akceptuje DOCX i wysyła go do API", async () => {
    const user = userEvent.setup();
    const fetchMock = withListing([], ["pdf", "docx"]);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    expect(await screen.findByText(/Akceptowane formaty: PDF i DOCX/)).toBeInTheDocument();
    const input = screen.getByLabelText("Plik dokumentu");
    expect(input).toHaveAttribute("accept", expect.stringContaining(".docx"));
    await user.upload(input, new File(["PK"], "umowa.docx"));
    await user.click(screen.getByRole("button", { name: "Wgraj do grupy" }));
    expect(await screen.findByText(/plik przyjęty/i)).toBeInTheDocument();
    const post = fetchMock.mock.calls.find(
      ([url, init]) =>
        String(url).split("?")[0].endsWith("/v1/group-documents") &&
        (init as RequestInit | undefined)?.method === "POST",
    );
    const body = (post?.[1] as RequestInit | undefined)?.body;
    expect(body).toBeInstanceOf(FormData);
    expect((body as FormData).get("file")).toHaveProperty("name", "umowa.docx");
  });

  it("drag&drop wybiera plik do wgrania", async () => {
    const user = userEvent.setup();
    withListing([]);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    const zone = await screen.findByRole("region", { name: "Wgrywanie dokumentu" });
    const file = new File(["%PDF-1.4"], "drop.pdf", { type: "application/pdf" });
    fireEvent.drop(zone, { dataTransfer: { files: [file] } });
    expect(await screen.findByText("drop.pdf")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wgraj do grupy" })).toBeEnabled();
  });

  it("wyszukuje po nazwie, sortuje i pokazuje stan braku wyników", async () => {
    const user = userEvent.setup();
    withListing([
      doc("zeta.pdf", "completed"),
      doc("alfa.pdf", "failed"),
      doc("mid.pdf", "completed"),
    ]);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    const names = () =>
      within(screen.getByRole("list", { name: "Lista dokumentów grupy" }))
        .getAllByRole("listitem")
        .map((li) => li.querySelector(".doc-name")?.textContent);
    expect(await screen.findByText("zeta.pdf")).toBeInTheDocument();
    expect(names()).toEqual(["zeta.pdf", "alfa.pdf", "mid.pdf"]);

    await user.selectOptions(screen.getByLabelText("Sortuj"), "name");
    expect(names()).toEqual(["alfa.pdf", "mid.pdf", "zeta.pdf"]);

    await user.type(screen.getByRole("searchbox", { name: "Szukaj dokumentu" }), "AL");
    expect(names()).toEqual(["alfa.pdf"]);

    await user.clear(screen.getByRole("searchbox", { name: "Szukaj dokumentu" }));
    await user.type(screen.getByRole("searchbox", { name: "Szukaj dokumentu" }), "nic");
    expect(await screen.findByText(/żaden dokument nie pasuje/i)).toBeInTheDocument();
  });

  it("odświeża status indeksowania, dopóki dokument jest w toku", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      let calls = 0;
      const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
      const impl = fetchMock.getMockImplementation();
      fetchMock.mockImplementation(async (input, init) => {
        const method = String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase();
        if (String(input).split("?")[0].endsWith("/v1/group-documents") && method === "GET") {
          calls += 1;
          return Response.json({
            group_id: "simplybot",
            documents: [doc("a.pdf", calls > 1 ? "completed" : "indexing")],
          });
        }
        return impl?.(input, init) as Promise<Response>;
      });
      render(<App />);
      await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
      expect(await screen.findByText("indeksowanie")).toBeInTheDocument();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4500);
      });
      expect(await screen.findByText("gotowy")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("Dokumenty grupy: usuwanie", () => {
  const DOC = {
    doc_id: "d1",
    filename: "cennik.pdf",
    title: "Cennik",
    status: "completed",
    job_id: null,
  };

  it.each([
    [409, "last_group", /To jedyna grupa tego dokumentu/],
    [409, "analysis_active", /Stan analizy tego dokumentu się zmienił/],
    [502, "analysis_removal_failed", /Dokument nie został usunięty/],
    [502, "analysis_cancelled_document_kept", /analiza została usunięta, ale dokument nie/],
    [502, "publication_rolled_back_document_kept", /wycofana, ale dokument nie/],
    [403, "forbidden", /Brak uprawnień do usunięcia/],
    [404, "document_not_found", /Nie znaleziono dokumentu/],
    [429, "rate_limited", /Zbyt wiele żądań/],
  ])("błąd %i %s pokazuje czytelny komunikat i zostawia dokument", async (status, detail, text) => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input).split("?")[0];
      const method = String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase();
      if (path.endsWith("/v1/group-documents") && method === "GET") {
        return Response.json({ documents: [DOC] });
      }
      if (path.endsWith("/analysis")) return Response.json({ sessions: [], last_group: false });
      if (method === "DELETE") return Response.json({ detail }, { status });
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    await user.click(await screen.findByRole("button", { name: "Usuń z grupy dokument Cennik" }));
    const confirm = within(screen.getByRole("alertdialog")).getByRole("button", {
      name: "Usuń dokument",
    });
    await waitFor(() => expect(confirm).toBeEnabled());
    await user.click(confirm);

    expect(await screen.findByRole("alert")).toHaveTextContent(text);
    expect(screen.getByText("Cennik")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
  });

  it("sesja grupy z innymi dokumentami: dialog uprzedza, DELETE niesie tylko potwierdzone", async () => {
    const user = userEvent.setup();
    const deleted: string[] = [];
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input).split("?")[0];
      const method = String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase();
      if (path.endsWith("/v1/group-documents") && method === "GET") {
        return Response.json({ documents: [DOC] });
      }
      if (path.endsWith("/analysis")) {
        return Response.json({
          sessions: [
            { session_id: "g1", scope: "group", state: "running", shared: true },
            { session_id: "g2", scope: "group", state: "published", shared: true },
          ],
        });
      }
      if (method === "DELETE") {
        deleted.push(String(input));
        return new Response(null, { status: 204 });
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    await user.click(await screen.findByRole("button", { name: "Usuń z grupy dokument Cennik" }));
    const dialog = screen.getByRole("alertdialog");
    expect(
      await within(dialog).findByText(/Trwa analiza grupy .* przerwana i usunięta/),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/wycofana dla całej grupy/)).toBeInTheDocument();
    expect(deleted).toEqual([]);
    await user.click(within(dialog).getByRole("button", { name: "Usuń dokument" }));
    await waitFor(() => expect(deleted).toHaveLength(1));
    expect(new URL(deleted[0], "http://x").searchParams.getAll("discard")).toEqual([
      "g1:active",
      "g2:published",
    ]);
  });

  async function openRemoval(lastGroup: boolean, deleted: string[]) {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input).split("?")[0];
      const method = String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase();
      if (path.endsWith("/v1/group-documents") && method === "GET") {
        return Response.json({ documents: [DOC] });
      }
      if (path.endsWith("/analysis")) return Response.json({ sessions: [], last_group: lastGroup });
      if (method === "DELETE") {
        deleted.push(String(input));
        return new Response(null, { status: 204 });
      }
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    await user.click(await screen.findByRole("button", { name: "Usuń z grupy dokument Cennik" }));
    const dialog = screen.getByRole("alertdialog");
    const confirm = within(dialog).getByRole("button", { name: "Usuń dokument" });
    await waitFor(() => expect(confirm).toBeEnabled());
    return { user, dialog, confirm };
  }

  it("dokument w innej grupie: dialog mówi, że zostaje, a potwierdzenie to potwierdza", async () => {
    const deleted: string[] = [];
    const { user, dialog, confirm } = await openRemoval(false, deleted);
    expect(dialog).toHaveTextContent("Dokument zostaje w pozostałych grupach");
    expect(dialog).not.toHaveTextContent("kosza");
    await user.click(confirm);
    expect(await screen.findByRole("status")).toHaveTextContent(
      /z tej grupy; zostaje w pozostałych grupach/,
    );
    expect(deleted).toHaveLength(1);
  });

  it("jedyna grupa dokumentu: dialog uprzedza o koszu", async () => {
    const deleted: string[] = [];
    const { user, dialog, confirm } = await openRemoval(true, deleted);
    expect(dialog).toHaveTextContent(
      "To jedyna grupa tego dokumentu — usunięcie z niej przeniesie dokument do kosza",
    );
    await user.click(confirm);
    expect(await screen.findByRole("status")).toHaveTextContent("Usunięto dokument „Cennik”.");
  });

  it("gdy nie da się sprawdzić analizy, usunięcie jest zablokowane", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const path = String(input).split("?")[0];
      if (path.endsWith("/analysis")) {
        return Response.json({ detail: "ragger_unavailable" }, { status: 502 });
      }
      if (path.endsWith("/v1/group-documents")) return Response.json({ documents: [DOC] });
      return impl?.(input, init) as Promise<Response>;
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    await user.click(await screen.findByRole("button", { name: "Usuń z grupy dokument Cennik" }));
    const dialog = screen.getByRole("alertdialog");
    expect(await within(dialog).findByText(/niedostępny/)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Usuń dokument" })).toBeDisabled();
  });
});
