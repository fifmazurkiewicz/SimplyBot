import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { fakeBotCore, sse, type TestMe } from "./test/fakeServer";

const ADMIN: TestMe = { id: "a1", login: "admin", role: "admin", must_change_password: false };
const PKO = { group_id: "pkobp", name: "pkobp", access: "owner", is_default: false };

function calls(fetchMock: ReturnType<typeof fakeBotCore>, method: string, fragment: string) {
  return fetchMock.mock.calls.filter(
    ([url, init]) =>
      String(url).includes(fragment) &&
      String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase() === method,
  );
}

describe("Moje grupy", () => {
  it("użytkownik tworzy grupę i widzi ją na liście", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")]);
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Moje grupy" }));
    await user.type(await screen.findByLabelText("Nazwa nowej grupy"), "pkobp");
    await user.click(screen.getByRole("button", { name: "Utwórz grupę" }));

    expect(await screen.findByText(/Utworzono grupę pkobp/)).toBeInTheDocument();
    const list = await screen.findByRole("list", { name: "Twoje grupy" });
    expect(within(list).getByRole("heading", { name: "pkobp" })).toBeInTheDocument();
    const create = calls(fetchMock, "POST", "/v1/groups")[0];
    expect(JSON.parse(String((create[1] as RequestInit).body))).toEqual({ name: "pkobp" });
  });

  it("zwykły użytkownik nie ma przycisku usuwania grupy", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { extraGroups: [PKO] });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Moje grupy" }));
    await screen.findByRole("heading", { name: "pkobp" });
    expect(screen.queryByRole("button", { name: /Usuń grupę/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Członkowie grupy pkobp" })).toBeInTheDocument();
  });

  it("admin usuwa grupę dopiero po potwierdzeniu w UI", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN, extraGroups: [PKO] });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Moje grupy" }));
    await user.click(await screen.findByRole("button", { name: "Usuń grupę pkobp" }));

    expect(calls(fetchMock, "DELETE", "/v1/admin/groups/")).toHaveLength(0);
    const dialog = screen.getByRole("alertdialog", { name: "Potwierdzenie usunięcia" });
    expect(dialog).toHaveTextContent(/trwale skasuje wszystkie jej dokumenty/);
    await user.click(within(dialog).getByRole("button", { name: "Potwierdź usunięcie" }));

    await waitFor(() =>
      expect(calls(fetchMock, "DELETE", "/v1/admin/groups/pkobp")).toHaveLength(1),
    );
    expect(String(calls(fetchMock, "DELETE", "/v1/admin/groups/pkobp")[0][0])).toContain(
      "confirm=pkobp",
    );
    await waitFor(() => expect(screen.queryByRole("heading", { name: "pkobp" })).toBeNull());
  });

  it("anulowanie potwierdzenia nic nie usuwa", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { me: ADMIN, extraGroups: [PKO] });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Moje grupy" }));
    await user.click(await screen.findByRole("button", { name: "Usuń grupę pkobp" }));
    await user.click(screen.getByRole("button", { name: "Anuluj" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(calls(fetchMock, "DELETE", "/v1/admin/groups/")).toHaveLength(0);
  });

  it("właściciel dodaje członka po loginie", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")], { extraGroups: [PKO] });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Moje grupy" }));
    await user.click(await screen.findByRole("button", { name: "Członkowie grupy pkobp" }));
    await user.type(await screen.findByLabelText("Login konta"), "bob");
    await user.click(screen.getByRole("button", { name: "Dodaj członka" }));
    expect(await screen.findByText("bob (członek)")).toBeInTheDocument();
  });
});

describe("Moje grupy — operacje w toku", () => {
  it("drugie usunięcie członka czeka, więc usunięty nie wraca na listę", async () => {
    const user = userEvent.setup();
    const base = fakeBotCore([() => sse("")], { extraGroups: [PKO] });
    const member = (id: string) => ({ account_id: id, login: id, role: "member" });
    let finish = () => {};
    const removed: string[] = [];
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      if (url.endsWith("/members")) {
        return Promise.resolve(Response.json({ members: [member("ala"), member("ola")] }));
      }
      if (init?.method === "DELETE") {
        removed.push(url);
        return new Promise<Response>((resolve) => {
          finish = () => resolve(new Response(null, { status: 204 }));
        });
      }
      return base(url, init);
    });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Moje grupy" }));
    await user.click(await screen.findByRole("button", { name: "Członkowie grupy pkobp" }));
    await user.click(await screen.findByRole("button", { name: "Usuń ala z grupy pkobp" }));
    await user.click(screen.getByRole("button", { name: "Usuń ola z grupy pkobp" }));
    expect(removed).toHaveLength(1);
    finish();
    await waitFor(() => expect(screen.queryByText("ala (członek)")).not.toBeInTheDocument());
    expect(screen.getByText("ola (członek)")).toBeInTheDocument();
  });
});

describe("Wybór grupy w czacie", () => {
  it("rozmowa startuje w domyślnej grupie, a zmiana woła API rozmowy", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { extraGroups: [PKO] });
    render(<App />);

    const select = await screen.findByLabelText("Grupa dokumentów");
    expect(select).toHaveValue("simplybot");
    await user.selectOptions(select, "pkobp");

    await waitFor(() => expect(select).toHaveValue("pkobp"));
    const change = calls(fetchMock, "PUT", "/doc-group")[0];
    expect(String(change[0])).toContain("/v1/conversations/c1/doc-group");
    expect(JSON.parse(String((change[1] as RequestInit).body))).toEqual({ doc_group: "pkobp" });
  });
});

describe("Dokumenty grupy dla zwykłego użytkownika", () => {
  it("bez własnych grup pokazuje podpowiedź zamiast grupy bazowej", async () => {
    const user = userEvent.setup();
    fakeBotCore([() => sse("")]);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    expect(await screen.findByText(/Nie masz jeszcze grupy/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wgraj dokument" })).toBeDisabled();
  });

  it("lista i upload idą do wybranej grupy", async () => {
    const user = userEvent.setup();
    const fetchMock = fakeBotCore([() => sse("")], { extraGroups: [PKO] });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Dokumenty grupy" }));
    await screen.findByText(/brak dokumentów/i);
    const file = new File(["%PDF-1.4"], "a.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Plik dokumentu"), file);
    await user.click(screen.getByRole("button", { name: "Wgraj do grupy" }));
    await waitFor(() => expect(calls(fetchMock, "POST", "group_id=pkobp")).toHaveLength(1));
    expect(calls(fetchMock, "GET", "/v1/group-documents?group_id=pkobp").length).toBeGreaterThan(0);
    vi.restoreAllMocks();
  });
});
