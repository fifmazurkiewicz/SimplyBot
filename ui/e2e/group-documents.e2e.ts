import { expect, type Page, test } from "@playwright/test";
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
  await expect(dialog).toContainText("kosza");
  await expect(dialog.getByRole("button", { name: "Anuluj" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();

  await trigger.press("Enter");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "Usunięto dokument" })).toBeVisible();
  await expect(row).toHaveCount(0);
});
