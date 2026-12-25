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
  await page.getByRole("button", { name: "Przerwij analizę" }).click();
  await page.getByRole("button", { name: "Tak, przerwij" }).click();
  await expect(page.getByRole("button", { name: "Rozpocznij analizę" })).toBeVisible();
  await page.getByRole("button", { name: "Wróć do listy" }).click();
  await expect(page.getByRole("button", { name: /^Analizuj dokument/ })).toBeFocused();
});
