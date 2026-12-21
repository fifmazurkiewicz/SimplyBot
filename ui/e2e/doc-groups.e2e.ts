import { expect, type Page, test } from "@playwright/test";
import { E2E_LOGIN, E2E_PASSWORD } from "../playwright.config";

// D-125: Moje grupy → wybór grupy w czacie → dokumenty grupy → usunięcie z potwierdzeniem.

async function login(page: Page) {
  await page.goto("/");
  await page.getByLabel("Login").fill(E2E_LOGIN);
  await page.getByLabel("Hasło", { exact: true }).fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Zaloguj się" }).click();
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();
}

test("grupa użytkownika: utworzenie, wybór w czacie, dokument i usunięcie po potwierdzeniu", async ({
  page,
}) => {
  const group = `pko${Date.now()}`;
  await login(page);

  await page.getByRole("button", { name: "Moje grupy" }).click();
  await page.getByLabel("Nazwa nowej grupy").fill(group);
  await page.getByRole("button", { name: "Utwórz grupę" }).click();
  await expect(page.getByText(`Utworzono grupę ${group}.`)).toBeVisible();

  await page.getByRole("button", { name: "Czat" }).click();
  const select = page.getByLabel("Grupa dokumentów");
  await expect(select).toHaveValue("simplybot");
  await select.selectOption(group);
  await expect(select).toHaveValue(group);

  await page.getByRole("button", { name: "Dokumenty grupy" }).click();
  await page.locator("main.group-documents").getByLabel("Grupa dokumentów").selectOption(group);
  await page.locator("#group-doc-file").setInputFiles({
    name: "regulamin.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4\n"),
  });
  await page.getByRole("button", { name: "Wgraj do grupy" }).click();
  await expect(page.getByText("Plik przyjęty do indeksowania.")).toBeVisible();
  await expect(page.getByRole("list", { name: "Lista dokumentów grupy" })).toContainText(
    "regulamin.pdf",
  );

  await page.getByRole("button", { name: "Moje grupy" }).click();
  await page.getByRole("button", { name: `Usuń grupę ${group}` }).click();
  await expect(page.getByRole("alertdialog")).toContainText("trwale skasuje");
  await page.getByRole("button", { name: "Potwierdź usunięcie" }).click();
  await expect(page.getByRole("heading", { name: group })).toHaveCount(0);
});
