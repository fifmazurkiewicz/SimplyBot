import { expect, type Page, test } from "@playwright/test";
import { E2E_LOGIN, E2E_PASSWORD } from "../playwright.config";

const USER_LOGIN = "e2e-logs-user";
const USER_PASSWORD = "e2e-user-password-12";

async function login(page: Page, name: string, password: string) {
  await page.goto("/");
  await page.getByLabel("Login").fill(name);
  await page.getByLabel("Hasło", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Zaloguj się" }).click();
}

test("admin widzi logi tury na żywo; zwykły użytkownik dostaje 403 i nie widzi widoku", async ({
  page,
  browser,
}) => {
  await login(page, E2E_LOGIN, E2E_PASSWORD);
  await page.getByLabel("Twoja wiadomość").fill("Ile kosztuje wypłata z bankomatu za granicą?");
  await page.getByRole("button", { name: "Wyślij" }).click();
  await expect(page.getByRole("log", { name: "Rozmowa" })).toContainText("3 procent");

  const nav = page.getByRole("navigation", { name: "Główne" });
  await nav.getByRole("button", { name: "Logi" }).click();
  const entries = page.getByRole("region", { name: "Wpisy logów" });
  await entries
    .getByRole("button", { name: /turn finished/ })
    .last()
    .click();
  await expect(entries.locator("pre")).toContainText('"turn_id": "0"');
  await page.getByRole("tab", { name: "Mock bank" }).click();
  await expect(page.getByRole("alert")).toContainText("nie jest skonfigurowane");

  const csrf = (await page.context().cookies()).find((c) => c.name === "sb_csrf")?.value ?? "";
  const created = await page.request.post("/v1/accounts", {
    headers: { "X-CSRF-Token": csrf },
    data: { login: USER_LOGIN, password: USER_PASSWORD, role: "user" },
  });
  // Baza e2e przeżywa między uruchomieniami: istniejące konto to 422 (login_taken).
  expect([201, 422]).toContain(created.status());

  const context = await browser.newContext();
  const other = await context.newPage();
  await login(other, USER_LOGIN, USER_PASSWORD);
  await expect(other.getByRole("button", { name: "Czat" })).toBeAttached();
  await expect(other.getByRole("button", { name: "Logi" })).toHaveCount(0);
  for (const service of ["bot-core", "voice-gateway", "mock-bank", "ragger"]) {
    for (const suffix of ["", "/stream"]) {
      const response = await other.request.get(`/v1/admin/logs/${service}${suffix}`);
      expect(response.status()).toBe(403);
    }
  }
  await context.close();
});
