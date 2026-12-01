import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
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
    expect(await screen.findByText(/grupy wiedzy simplybot/i)).toBeInTheDocument();
    expect(await screen.findByText(/brak dokumentów/i)).toBeInTheDocument();

    const file = new File(["%PDF-1.4"], "toip.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Plik PDF"), file);
    await user.click(screen.getByRole("button", { name: "Wgraj do grupy" }));

    expect(await screen.findByText(/plik przyjęty/i)).toBeInTheDocument();
    await waitFor(() => {
      const uploadCall = fetchMock.mock.calls.find(
        ([url, init]) =>
          String(url).endsWith("/v1/admin/group-documents") &&
          String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === "POST",
      );
      expect(uploadCall).toBeTruthy();
      expect((uploadCall?.[1] as RequestInit | undefined)?.body).toBeInstanceOf(FormData);
    });
    expect(await screen.findByText(/job job1/i)).toBeInTheDocument();
  });

  it("lista 403 pokazuje polski komunikat zamiast forbidden", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN });
    const impl = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (
        url.endsWith("/v1/admin/group-documents") &&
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
        url.endsWith("/v1/admin/group-documents") &&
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
    await user.upload(screen.getByLabelText("Plik PDF"), file);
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
        url.endsWith("/v1/admin/group-documents") &&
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
    await user.upload(screen.getByLabelText("Plik PDF"), file);
    const submit = screen.getByRole("button", { name: "Wgraj do grupy" });
    await user.click(submit);
    const busy = await screen.findByRole("button", { name: "Wgrywanie…" });
    expect(busy).toBeDisabled();
    expect(busy).toHaveAttribute("aria-busy", "true");
    finish();
    expect(await screen.findByText(/plik przyjęty/i)).toBeInTheDocument();
  });
});
