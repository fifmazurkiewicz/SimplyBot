import { expect, type Page, test } from "@playwright/test";
import { E2E_LOGIN, E2E_PASSWORD } from "../playwright.config";

// Czat tekstowy jak u użytkownika: prawdziwy UI (Vite) → prawdziwy bot-core z atrapą wiedzy
// (BOT_CORE_KNOWLEDGE_CLIENT=fake) i stubem klasyfikatora. Bez sieci do Raggera/OpenRouter.

async function login(page: Page, password = E2E_PASSWORD) {
  await page.goto("/");
  await page.getByLabel("Login").fill(E2E_LOGIN);
  await page.getByLabel("Hasło", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Zaloguj się" }).click();
}

async function ask(page: Page, text: string) {
  await page.getByLabel("Twoja wiadomość").fill(text);
  await page.getByRole("button", { name: "Wyślij" }).click();
}

const log = (page: Page) => page.getByRole("log", { name: "Rozmowa" });

test("błędne hasło pokazuje komunikat i nie otwiera czatu", async ({ page }) => {
  await login(page, "zle-haslo-123");

  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByLabel("Twoja wiadomość")).toHaveCount(0);
});

test("pytanie o wypłatę z bankomatu dostaje odpowiedź z dokumentu i źródło", async ({ page }) => {
  await login(page);
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();

  await ask(page, "Ile kosztuje wypłata z bankomatu za granicą?");

  await expect(log(page)).toContainText("Ty:");
  await expect(log(page)).toContainText("wypłata z bankomatu za granicą kosztuje 3 procent");
  await expect(log(page).getByRole("button", { name: /źródł/i })).toBeVisible();
});

test("pytanie bankowe bez pokrycia w dokumentach kończy się „nie mam informacji”", async ({
  page,
}) => {
  await login(page);
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();

  await ask(page, "Jakie jest oprocentowanie lokaty na 12 miesięcy?");

  await expect(log(page)).toContainText("Nie mam tej informacji");
  await expect(log(page)).not.toContainText("%");
});

test("pytanie niezwiązane z bankiem jest grzecznie odrzucone", async ({ page }) => {
  await login(page);
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();

  await ask(page, "Jaka jutro będzie pogoda w Gdańsku?");

  await expect(log(page)).toContainText("W tej sprawie nie mogę pomóc");
});

test("pożegnanie kończy rozmowę, a „Nowa rozmowa” ją wznawia", async ({ page }) => {
  await login(page);
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();

  await ask(page, "do widzenia");

  await expect(page.getByLabel("Twoja wiadomość")).toBeDisabled();
  await page.getByRole("button", { name: "Nowa rozmowa" }).click();
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();
});

test("przycisk Wyślij jest nieaktywny dla pustej wiadomości, Enter wysyła", async ({ page }) => {
  await login(page);
  const input = page.getByLabel("Twoja wiadomość");
  await expect(input).toBeEnabled();
  await expect(page.getByRole("button", { name: "Wyślij" })).toBeDisabled();

  await input.fill("Jak zastrzec kartę?");
  await input.press("Enter");

  await expect(log(page)).toContainText("zastrzeżenie karty jest bezpłatne");
});

test("odpowiedź z wiedzy zaczyna się od przypisania źródła, a small talk go nie ma", async ({
  page,
}) => {
  await login(page);
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();

  await ask(page, "Jak zastrzec kartę?");

  await expect(log(page)).toContainText(
    /(Na podstawie dokumentu|Powołując się na dokument) „Regulamin kart debetowych/,
  );
  await expect(log(page)).toContainText("zastrzeżenie karty jest bezpłatne");

  await page.getByRole("button", { name: "Nowa rozmowa" }).click();
  await ask(page, "Dzień dobry");
  await expect(log(page)).not.toContainText(/Na podstawie|Powołując się na/);
});
