import { expect, type Page, test } from "@playwright/test";
import { E2E_LOGIN, E2E_PASSWORD } from "../playwright.config";

// D-148: atrapa asystenta w bot-core (bez Raggera i LLM); tylko syntetyczne grupy testowe.

async function login(page: Page) {
  await page.goto("/");
  await page.getByLabel("Login").fill(E2E_LOGIN);
  await page.getByLabel("Hasło", { exact: true }).fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Zaloguj się" }).click();
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();
}

async function createGroup(page: Page, name: string) {
  await page.getByRole("button", { name: "Moje grupy" }).click();
  await page.getByLabel("Nazwa nowej grupy").fill(name);
  await page.getByRole("button", { name: "Utwórz grupę" }).click();
  await expect(page.getByRole("heading", { name, level: 4 })).toBeVisible();
}

test("grupa: rozmowa, plan ze zgodą, zmiany na żywo, przegląd, publikacja i wycofanie", async ({
  page,
}) => {
  await login(page);
  const name = `Wzorzec grupa ${Date.now()}`;
  await createGroup(page, name);
  const open = page.getByRole("button", { name: `Analizuj i reindeksuj grupę ${name}` });
  await open.click();
  await expect(page.getByRole("heading", { name: "Asystent porządkowania danych" })).toBeFocused();
  await page.getByRole("button", { name: "Rozpocznij analizę" }).click();

  const yes = page.getByRole("button", { name: "Tak, dopisz (polecane)" });
  expect((await yes.boundingBox())?.height).toBeGreaterThanOrEqual(44);
  await yes.press("Enter");

  const approve = page.getByRole("button", { name: "Akceptuję plan i reindeksację" });
  await expect(approve).toBeDisabled();
  await page.getByRole("checkbox", { name: /cała grupa/ }).check();
  await approve.click();

  const items = page.getByRole("list", { name: "Treść do indeksu" });
  await expect(items.getByRole("heading", { name: "Opłata za kartę" })).toBeVisible();
  await expect(items.locator("ins").first()).toContainText("Konto Testowe");
  await expect(page.getByText("Przegląd przed publikacją", { exact: false })).toBeVisible();

  const before = items.getByRole("figure", { name: "Oryginał: Wypłata z bankomatu" });
  const after = items.getByRole("figure", { name: "Po zmianie: Wypłata z bankomatu" });
  await expect(before.locator("del")).toContainText("5");
  await expect(after.locator("ins").filter({ hasText: "7" })).toBeVisible();
  const [left, right] = [await before.boundingBox(), await after.boundingBox()];
  expect(right?.x).toBeGreaterThan((left?.x ?? 0) + (left?.width ?? 0) - 1);
  await page.setViewportSize({ width: 390, height: 800 });
  await page.getByRole("button", { name: "Treść", exact: true }).click();
  const [top, bottom] = [await before.boundingBox(), await after.boundingBox()];
  expect(bottom?.y).toBeGreaterThan((top?.y ?? 0) + (top?.height ?? 0) - 1);
  await page.setViewportSize({ width: 1280, height: 720 });

  await expect(items.getByRole("heading")).toHaveCount(4);
  await page.getByRole("checkbox", { name: "Tylko zmienione" }).check();
  await expect(items.getByRole("heading")).toHaveCount(3);
  await expect(items.getByRole("heading", { name: "Przelew krajowy" })).toHaveCount(0);
  await page.getByRole("checkbox", { name: "Tylko zmienione" }).uncheck();

  const publish = page.getByRole("button", { name: "Opublikuj" });
  await expect(publish).toBeDisabled();
  await page.getByRole("checkbox", { name: "Tylko oflagowane" }).check();
  await expect(items.getByRole("heading")).toHaveCount(1);
  await page.getByRole("button", { name: "Odrzuć: Wypłata z bankomatu" }).click();
  await publish.click();
  await page.getByRole("button", { name: "Tak, opublikuj" }).click();
  await page.getByRole("button", { name: "Wycofaj", exact: true }).click();
  await page.getByRole("button", { name: "Tak, wycofaj" }).click();
  await expect(page.getByText("Wycofane — działa tryb domyślny", { exact: false })).toBeVisible();

  await page.getByRole("button", { name: "Wróć do listy" }).click();
  await expect(open).toBeFocused();
});

test("dokument: dwie kolumny na szerokim ekranie, zakładki na wąskim", async ({ page }) => {
  await login(page);
  const name = `Wzorzec dokument ${Date.now()}`;
  await createGroup(page, name);
  await page.getByRole("button", { name: "Dokumenty grupy" }).click();
  const slug = name.toLowerCase().replaceAll(" ", "-");
  await page.getByRole("main").getByLabel("Grupa dokumentów").selectOption(slug);
  await page.locator("#group-doc-file").setInputFiles({
    name: "cennik-wzorcowy.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4\n"),
  });
  await page.getByRole("button", { name: "Wgraj do grupy" }).click();
  await page.getByRole("button", { name: /^Analizuj dokument Cennik wzorcowy/ }).click();
  await page.getByRole("button", { name: "Rozpocznij analizę" }).click();

  const chat = page.getByRole("region", { name: "Rozmowa z asystentem" });
  const content = page.getByRole("region", { name: "Treść do indeksu" });
  await expect(chat).toBeVisible();
  await expect(content).toContainText("Przykładowy fragment");
  const [left, right] = [await chat.boundingBox(), await content.boundingBox()];
  expect(right?.x).toBeGreaterThan((left?.x ?? 0) + (left?.width ?? 0) - 1);

  await page.setViewportSize({ width: 390, height: 800 });
  await expect(content).toBeHidden();
  await page.getByRole("button", { name: "Treść", exact: true }).click();
  await expect(content).toBeVisible();
  await expect(chat).toBeHidden();
  await page.getByRole("button", { name: "Rozmowa", exact: true }).click();
  await page.getByRole("button", { name: "Wróć do listy" }).click();
  await expect(page.getByRole("button", { name: /^Analizuj dokument/ })).toBeFocused();
});

async function openGroupAnalysis(page: Page, prefix: string) {
  await login(page);
  const name = `${prefix} ${Date.now()}`;
  await createGroup(page, name);
  await page.getByRole("button", { name: `Analizuj i reindeksuj grupę ${name}` }).click();
  return name;
}

async function toReview(page: Page) {
  await page.getByRole("button", { name: "Rozpocznij analizę" }).click();
  await page.getByRole("button", { name: "Tak, dopisz (polecane)" }).click();
  await page.getByRole("checkbox", { name: /cała grupa/ }).check();
  await page.getByRole("button", { name: "Akceptuję plan i reindeksację" }).click();
  await expect(page.getByText("Przegląd przed publikacją", { exact: false })).toBeVisible();
}

test("przegląd: Esc anuluje, potem usunięcie analizy i nowa od zera", async ({ page }) => {
  await openGroupAnalysis(page, "Restart przegląd");
  await toReview(page);

  const restart = page.getByRole("button", { name: "Usuń analizę i zacznij od nowa" });
  await expect(page.getByRole("button", { name: "Przerwij analizę" })).toHaveCount(0);
  await restart.press("Enter");
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("poprawki ręczne");
  await expect(dialog.getByRole("button", { name: "Anuluj" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Przegląd przed publikacją", { exact: false })).toBeVisible();

  await restart.click();
  const created = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/sessions"),
  );
  await page.getByRole("button", { name: "Tak, usuń i zacznij od nowa" }).click();
  expect((await (await created).json()).state).toBe("analyzing");
  await expect(page.getByRole("heading", { name: "Opłata za kartę" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Tak, dopisz (polecane)" })).toBeVisible();
});

test("opublikowana: wycofanie i nowa analiza jednym działaniem", async ({ page }) => {
  await openGroupAnalysis(page, "Restart publikacja");
  await toReview(page);
  await page.getByRole("button", { name: "Odrzuć: Wypłata z bankomatu" }).click();
  await page.getByRole("button", { name: "Opublikuj" }).click();
  await page.getByRole("button", { name: "Tak, opublikuj" }).click();

  await expect(page.getByRole("button", { name: /Usuń analizę/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Wycofaj i zacznij od nowa" }).click();
  await expect(page.getByRole("alertdialog")).toContainText("Indeks wróci do wersji");
  await page.getByRole("button", { name: "Tak, wycofaj i zacznij od nowa" }).click();
  await expect(page.getByRole("button", { name: "Tak, dopisz (polecane)" })).toBeVisible();
});

test("nieudana: powód widać także po powrocie i można zacząć nową", async ({ page }) => {
  const name = await openGroupAnalysis(page, "Restart błąd");
  await page.getByLabel("Limit kosztu (USD)").fill("0,001");
  await page.getByRole("button", { name: "Rozpocznij analizę" }).click();
  await expect(page.getByText("Wyczerpano limit kosztu sesji.")).toBeVisible();

  await page.getByRole("button", { name: "Wróć do listy" }).click();
  await page.getByRole("button", { name: `Analizuj i reindeksuj grupę ${name}` }).click();
  await expect(page.getByText("Wyczerpano limit kosztu sesji.")).toBeVisible();
  await page.getByLabel("Limit kosztu (USD)").fill("1");
  await page.getByRole("button", { name: "Zacznij nową analizę" }).click();
  await expect(page.getByRole("button", { name: "Tak, dopisz (polecane)" })).toBeVisible();
});

test("akceptuj wszystkie: odrzucona zostaje odrzucona, bez flag bez pytania", async ({ page }) => {
  await openGroupAnalysis(page, "Akceptacja zbiorcza");
  await toReview(page);
  const items = page.getByRole("list", { name: "Treść do indeksu" });
  await page.getByRole("button", { name: "Odrzuć: Wypłata z bankomatu" }).click();

  await page.getByRole("button", { name: "Akceptuj wszystkie (3)" }).click();
  await expect(page.getByRole("alertdialog")).toHaveCount(0);
  await expect(page.getByText("Zaakceptowano 3 z 3.")).toBeVisible();
  await expect(items.getByText("zaakceptowana", { exact: true })).toHaveCount(3);
  await expect(items.getByText("odrzucona", { exact: true })).toHaveCount(1);
});

test("akceptuj wszystkie z flagą: dopiero po potwierdzeniu", async ({ page }) => {
  await openGroupAnalysis(page, "Akceptacja flag");
  await toReview(page);
  const items = page.getByRole("list", { name: "Treść do indeksu" });

  const all = page.getByRole("button", { name: "Akceptuj wszystkie (4)" });
  await all.click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("oflagowane: 1");
  await expect(dialog).toContainText("1× liczba, której nie ma w źródle");
  await page.keyboard.press("Escape");
  await expect(items.getByText("zaakceptowana", { exact: true })).toHaveCount(0);

  await all.click();
  await page.getByRole("button", { name: "Tak, akceptuj wszystkie" }).click();
  await expect(items.getByText("zaakceptowana", { exact: true })).toHaveCount(4);
  await expect(page.getByRole("button", { name: "Opublikuj" })).toBeEnabled();
});

test("akceptuj wszystkie: endpoint zbiorczy to jedno żądanie", async ({ page }) => {
  await openGroupAnalysis(page, "Akceptacja bulk");
  await toReview(page);
  const writes: string[] = [];
  page.on("request", (r) => {
    if (r.method() !== "GET") writes.push(`${r.method()} ${new URL(r.url()).pathname}`);
  });
  const items = page.getByRole("list", { name: "Treść do indeksu" });
  await page.getByRole("button", { name: "Odrzuć: Wypłata z bankomatu" }).click();
  writes.length = 0;

  await page.getByRole("button", { name: "Akceptuj wszystkie (3)" }).click();
  await expect(page.getByText("Zaakceptowano 3 z 3.")).toBeVisible();
  await expect(items.getByText("zaakceptowana", { exact: true })).toHaveCount(3);
  expect(writes).toHaveLength(1);
  expect(writes[0]).toMatch(/^POST .*\/items\/bulk$/);
});

test("akceptuj wszystkie: 429 z Raggera nie gubi pozycji (seria PATCH z ponowieniem)", async ({
  page,
}) => {
  await openGroupAnalysis(page, "Akceptacja 429");
  await toReview(page);
  // Starszy Ragger bez endpointu zbiorczego; co 3. PATCH dostaje 429 z Retry-After.
  await page.route("**/items/bulk", (route) =>
    route.fulfill({ status: 404, json: { detail: "not_found" } }),
  );
  let patches = 0;
  let limited = 0;
  await page.route(/\/items\/[^/]+$/, (route) => {
    if (route.request().method() !== "PATCH") return route.fallback();
    patches += 1;
    if (patches % 3 !== 0) return route.fallback();
    limited += 1;
    return route.fulfill({
      status: 429,
      headers: { "Retry-After": "0" },
      json: { detail: "rate_limited" },
    });
  });
  const items = page.getByRole("list", { name: "Treść do indeksu" });
  await page.getByRole("button", { name: "Odrzuć: Wypłata z bankomatu" }).click();
  patches = 0;

  await page.getByRole("button", { name: "Akceptuj wszystkie (3)" }).click();
  await expect(page.getByText("Zaakceptowano 3 z 3.")).toBeVisible();
  await expect(items.getByText("zaakceptowana", { exact: true })).toHaveCount(3);
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(limited).toBeGreaterThan(0);
});

test("przegląd 35 pozycji: akcje sesji widać bez przewijania i po przewinięciu", async ({
  page,
}) => {
  const name = await openGroupAnalysis(page, "Akcje u góry");
  // Bez płatnych wywołań: rozdmuchujemy odpowiedź atrapy do 35 pozycji.
  await toReview(page);
  await page.route(/\/items\?/, async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    const base = body.items as Record<string, unknown>[];
    const items = Array.from({ length: 35 }, (_, i) => {
      const copy = structuredClone(base[i % base.length]);
      for (const key of ["item_id", "id"]) {
        if (typeof copy[key] === "string") copy[key] = `${copy[key]}-x${i}`;
      }
      return copy;
    });
    await route.fulfill({ response, json: { ...body, items, next_cursor: null } });
  });
  // Ponowne otwarcie wymusza świeże pobranie pozycji (już przez rozdmuchaną odpowiedź).
  await page.getByRole("button", { name: "Wróć do listy" }).click();
  await page.getByRole("button", { name: `Analizuj i reindeksuj grupę ${name}` }).click();
  await expect(page.getByText("Przegląd przed publikacją", { exact: false })).toBeVisible();

  const restart = page.getByRole("button", { name: "Usuń analizę i zacznij od nowa" });
  await expect(page.getByRole("list", { name: "Treść do indeksu" }).locator("> li")).toHaveCount(
    35,
  );
  await expect(restart).toBeInViewport();
  await page.mouse.wheel(0, 100000);
  await expect(restart).toBeInViewport();
  await expect(page.getByRole("button", { name: "Wróć do listy" })).toBeInViewport();
});
