import { expect, type Page, test } from "@playwright/test";
import { E2E_LOGIN, E2E_PASSWORD } from "../playwright.config";

// Panel źródeł pod odpowiedzią: czytelność, klawiatura (Escape, fokus), jeden otwarty naraz,
// cel dotyku ≥ 44 px i jasny stan „brak źródeł”. Atrapa wiedzy: dwa dokumenty fikcyjne.

async function start(page: Page) {
  await page.goto("/");
  await page.getByLabel("Login").fill(E2E_LOGIN);
  await page.getByLabel("Hasło", { exact: true }).fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Zaloguj się" }).click();
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();
}

async function ask(page: Page, text: string) {
  await page.getByLabel("Twoja wiadomość").fill(text);
  await page.getByRole("button", { name: "Wyślij" }).click();
}

const log = (page: Page) => page.getByRole("log", { name: "Rozmowa" });

test("źródła są zwinięte, a po otwarciu pokazują dokument i miejsce w nim", async ({ page }) => {
  await start(page);
  await ask(page, "Ile kosztuje wypłata z bankomatu za granicą?");
  const toggle = log(page).getByRole("button", { name: /^Źródła \(1\)$/ });
  await expect(toggle).toBeVisible();
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByRole("list", { name: "Źródła" })).toHaveCount(0);

  await toggle.click();

  const list = page.getByRole("list", { name: "Źródła" });
  await expect(list).toContainText("Taryfa opłat i prowizji");
  await expect(list).toContainText("Karty debetowe, poz. 4");
  await expect(log(page).getByRole("button", { name: "Ukryj źródła (1)" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  const box = await log(page)
    .getByRole("button", { name: /źródła/i })
    .boundingBox();
  expect(box?.height).toBeGreaterThanOrEqual(44);
});

test("Escape zamyka panel i oddaje fokus przyciskowi „Źródła”", async ({ page }) => {
  await start(page);
  await ask(page, "Jak zastrzec kartę?");
  const toggle = log(page).getByRole("button", { name: /^Źródła/ });
  await toggle.click();
  await expect(page.getByRole("list", { name: "Źródła" })).toBeFocused();

  await page.keyboard.press("Escape");

  await expect(page.getByRole("list", { name: "Źródła" })).toHaveCount(0);
  await expect(toggle).toBeFocused();
});

test("otwarty jest tylko jeden panel źródeł naraz", async ({ page }) => {
  await start(page);
  await ask(page, "Jak zastrzec kartę?");
  await expect(log(page).getByRole("button", { name: /^Źródła/ })).toHaveCount(1);
  await ask(page, "Ile kosztuje wypłata z bankomatu za granicą?");
  await expect(log(page).getByRole("button", { name: /^Źródła/ })).toHaveCount(2);

  await log(page)
    .getByRole("button", { name: /^Źródła/ })
    .first()
    .click();
  await log(page)
    .getByRole("button", { name: /^Źródła/ })
    .last()
    .click();

  await expect(page.getByRole("list", { name: "Źródła" })).toHaveCount(1);
});

test("odpowiedź bez cytatu mówi wprost, że nie ma źródeł", async ({ page }) => {
  await start(page);
  await ask(page, "Jakie jest oprocentowanie lokaty na 12 miesięcy?");

  await expect(log(page)).toContainText("Nie mam tej informacji");
  await expect(log(page).getByRole("status").filter({ hasText: "Brak źródeł" })).toBeVisible();
  await expect(log(page).getByRole("button", { name: /Źródła/ })).toHaveCount(0);
});
