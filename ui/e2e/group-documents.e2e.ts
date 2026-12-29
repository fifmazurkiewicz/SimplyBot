import { expect, type Locator, type Page, test } from "@playwright/test";
import { E2E_LOGIN, E2E_PASSWORD } from "../playwright.config";

// Dokumenty grupy: przycisk główny w nagłówku, wybór pliku, lista z wyszukiwarką (atrapa Raggera).

async function openDocuments(page: Page) {
  await page.goto("/");
  await page.getByLabel("Login").fill(E2E_LOGIN);
  await page.getByLabel("Hasło", { exact: true }).fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Zaloguj się" }).click();
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();
  await page.getByRole("button", { name: "Dokumenty grupy" }).click();
  await expect(page.getByRole("heading", { name: "Dokumenty grupy" })).toBeVisible();
}

const PDF = {
  name: "regulamin.pdf",
  mimeType: "application/pdf",
  buffer: Buffer.from("%PDF-1.4\n"),
};

test("przycisk „Wgraj dokument” jest widoczny bez przewijania, a formaty i limit opisane", async ({
  page,
}) => {
  await openDocuments(page);
  const button = page.getByRole("button", { name: "Wgraj dokument" });
  await expect(button).toBeInViewport();
  const box = await button.boundingBox();
  expect(box?.height).toBeGreaterThanOrEqual(44);
  await expect(page.getByText(/Akceptowane formaty: PDF, maks\. 25 MB/)).toBeVisible();
  await expect(page.getByText(/Wgraj pierwszy dokument/)).toBeVisible();
});

test("wgranie PDF dodaje dokument do listy, wyszukiwarka go filtruje", async ({ page }) => {
  await openDocuments(page);
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Wgraj dokument" }).click();
  await (await chooser).setFiles(PDF);
  await page.getByRole("button", { name: "Wgraj do grupy" }).click();
  await expect(page.getByText("Plik przyjęty do indeksowania.")).toBeVisible();

  const list = page.getByRole("list", { name: "Lista dokumentów grupy" });
  await expect(list).toContainText("regulamin.pdf");
  await expect(list).toContainText("gotowy");

  await page.getByRole("searchbox", { name: "Szukaj dokumentu" }).fill("brak-takiego");
  await expect(page.getByText(/Żaden dokument nie pasuje/)).toBeVisible();
  await page.getByRole("searchbox", { name: "Szukaj dokumentu" }).fill("regul");
  await expect(list).toContainText("regulamin.pdf");
});

test("lista pokazuje czytelny tytuł (nie slug pliku) i datę dodania, szukanie działa po tytule", async ({
  page,
}) => {
  await openDocuments(page);
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Wgraj dokument" }).click();
  await (await chooser).setFiles({ ...PDF, name: "cennik-oplat--2026.pdf" });
  await page.getByRole("button", { name: "Wgraj do grupy" }).click();

  const list = page.getByRole("list", { name: "Lista dokumentów grupy" });
  await expect(list).toContainText("Cennik oplat — 2026");
  await expect(list).not.toContainText("cennik-oplat--2026");
  await expect(
    list
      .getByRole("listitem")
      .filter({ hasText: "Cennik oplat" })
      .getByText(/^Dodano /),
  ).toBeVisible();

  await page.getByRole("searchbox", { name: "Szukaj dokumentu" }).fill("oplat");
  await expect(list).toContainText("Cennik oplat — 2026");
});

test("plik .docx jest odrzucany, gdy DOCX jest wyłączony", async ({ page }) => {
  await openDocuments(page);
  await page.locator("#group-doc-file").setInputFiles({
    name: "umowa.docx",
    mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    buffer: Buffer.from("PK\x03\x04"),
  });
  await expect(page.getByRole("alert")).toContainText("Wybierz plik PDF.");
  await expect(page.getByRole("button", { name: "Wgraj do grupy" })).toHaveCount(0);
});

test("„Usuń z grupy”: dialog z klawiatury, Escape rezygnuje, potwierdzenie odświeża listę", async ({
  page,
}) => {
  await openDocuments(page);
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Wgraj dokument" }).click();
  await (await chooser).setFiles({ ...PDF, name: "do-usuniecia.pdf" });
  await page.getByRole("button", { name: "Wgraj do grupy" }).click();

  const list = page.getByRole("list", { name: "Lista dokumentów grupy" });
  const row = list.getByRole("listitem").filter({ hasText: "Do usuniecia" });
  await expect(row).toContainText("gotowy");

  const trigger = row.getByRole("button", { name: /Usuń z grupy/ });
  expect((await trigger.boundingBox())?.height).toBeGreaterThanOrEqual(44);
  await trigger.press("Enter");
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("Do usuniecia");
  await expect(dialog).toContainText("Bot przestanie z niego korzystać w odpowiedziach");
  await expect(dialog).toContainText(
    "To jedyna grupa tego dokumentu — usunięcie z niej przeniesie dokument do kosza",
  );
  await expect(dialog.getByRole("button", { name: "Anuluj" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();

  await trigger.press("Enter");
  await expect(dialog.getByRole("button", { name: "Usuń dokument" })).toBeEnabled();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "Usunięto dokument" })).toBeVisible();
  await expect(row).toHaveCount(0);
});

// Usuwanie dokumentu z analizą: grupa bazowa i sesje dokumentu (bez nowych grup — limit konta).
// Sufiks próby: atrapa trzyma dokumenty po nieudanej próbie, a retry nie może trafić w dwa wiersze.
async function documentInReview(page: Page, name: string, baseTitle: string) {
  const { repeatEachIndex, retry } = test.info();
  const title = `${baseTitle} ${repeatEachIndex}${retry}`;
  await openDocuments(page);
  await page
    .locator("#group-doc-file")
    .setInputFiles({ ...PDF, name: `${name}-${repeatEachIndex}${retry}.pdf` });
  await page.getByRole("button", { name: "Wgraj do grupy" }).click();
  const list = page.getByRole("list", { name: "Lista dokumentów grupy" });
  const row = list.getByRole("listitem").filter({ hasText: title });
  await expect(row).toContainText("gotowy");
  await row.getByRole("button", { name: /^Analizuj dokument/ }).click();
  await page.getByRole("button", { name: "Rozpocznij analizę" }).click();
  await page.getByRole("button", { name: "Tak, dopisz (polecane)" }).click();
  await page.getByRole("checkbox", { name: /reindeks|Rozumiem|Akceptuję/i }).check();
  await page.getByRole("button", { name: "Akceptuję plan i reindeksację" }).click();
  await expect(page.getByText("Przegląd przed publikacją", { exact: false })).toBeVisible();
  return row;
}

async function confirmRemoval(page: Page, row: Locator, warning: string) {
  await row.getByRole("button", { name: /Usuń z grupy/ }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText(warning);
  await dialog.getByRole("button", { name: "Usuń dokument" }).click();
}

test("usunięcie dokumentu z analizą w przeglądzie: ostrzeżenie, potem dokument znika", async ({
  page,
}) => {
  const row = await documentInReview(page, "ar-przeglad", "Ar przeglad");
  await page.getByRole("button", { name: "Wróć do listy" }).click();
  await confirmRemoval(
    page,
    row,
    "Dla tego dokumentu trwa analiza (stan: Przegląd przed publikacją). Zostanie usunięta razem z dokumentem.",
  );
  await expect(page.getByRole("status").filter({ hasText: "Usunięto dokument" })).toBeVisible();
  await expect(row).toHaveCount(0);
});

test("usunięcie dokumentu z opublikowaną analizą: rollback i usunięcie", async ({ page }) => {
  const row = await documentInReview(page, "ar-publikacja", "Ar publikacja");
  await page.getByRole("button", { name: "Odrzuć: Wypłata z bankomatu" }).click();
  await page.getByRole("button", { name: "Opublikuj" }).click();
  await page.getByRole("button", { name: "Tak, opublikuj" }).click();
  await expect(page.getByRole("button", { name: "Wycofaj", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Wróć do listy" }).click();

  const removed = page.waitForRequest((request) => request.method() === "DELETE");
  await confirmRemoval(page, row, "Przed usunięciem dokumentu zostanie wycofana.");
  expect((await removed).url()).toContain("%3Apublished");
  await expect(page.getByRole("status").filter({ hasText: "Usunięto dokument" })).toBeVisible();
  await expect(row).toHaveCount(0);
});

test("błąd usuwania analizy: komunikat, dokument zostaje", async ({ page }) => {
  const row = await documentInReview(page, "ar-blad", "Ar blad");
  await page.getByRole("button", { name: "Wróć do listy" }).click();
  // Atrapa nie umie zawodzić; odpowiedź bot-core na błąd Raggera sprawdzają testy bot-core.
  await page.route(/\/v1\/group-documents\/[^/?]+\?/, (route) =>
    route.fulfill({ status: 502, json: { detail: "analysis_removal_failed" } }),
  );
  await confirmRemoval(page, row, "trwa analiza");
  await expect(page.getByRole("alert")).toContainText("Dokument nie został usunięty");
  await page.unroute(/\/v1\/group-documents\/[^/?]+\?/);
  await page.reload();
  await page.getByRole("button", { name: "Dokumenty grupy" }).click();
  await expect(row).toHaveCount(1);
});

// Atrapa backendu wgrywa dokument do jednej grupy, więc „dokument w 2 grupach” podstawiamy
// odpowiedzią /analysis; prawdziwe odpięcie (zostaje w drugiej grupie) pokrywają testy bot-core.
test("„Usuń z grupy” dokumentu z innej grupy: dialog bez kosza, DELETE tylko dla tej grupy", async ({
  page,
}) => {
  await openDocuments(page);
  await page.locator("#group-doc-file").setInputFiles({ ...PDF, name: "wspolny.pdf" });
  await page.getByRole("button", { name: "Wgraj do grupy" }).click();
  const row = page
    .getByRole("list", { name: "Lista dokumentów grupy" })
    .getByRole("listitem")
    .filter({ hasText: "Wspolny" });
  await expect(row).toContainText("gotowy");

  await page.route(/\/v1\/group-documents\/[^/?]+\/analysis/, (route) =>
    route.fulfill({ json: { sessions: [], last_group: false } }),
  );
  const deletes: string[] = [];
  await page.route(/\/v1\/group-documents\/[^/?]+\?/, (route) => {
    if (route.request().method() !== "DELETE") return route.fallback();
    deletes.push(route.request().url());
    return route.fulfill({ status: 204 });
  });
  await row.getByRole("button", { name: /Usuń z grupy/ }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("Dokument zostaje w pozostałych grupach");
  await expect(dialog).not.toContainText("kosza");
  await dialog.getByRole("button", { name: "Usuń dokument" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "zostaje w pozostałych grupach" }),
  ).toBeVisible();
  expect(deletes).toHaveLength(1);
  expect(new URL(deletes[0]).searchParams.get("group_id")).not.toBeNull();
});
