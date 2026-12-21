import { expect, type Page, test } from "@playwright/test";
import { E2E_LOGIN, E2E_PASSWORD } from "../playwright.config";

// Dostępność głównych ekranów: klawiatura (fokus), wąski ekran 360 px, cele dotyku 44 px,
// ograniczenie animacji. Sprawdzenia mechaniczne; ocena wizualna zostaje po stronie właściciela.

const MIN_TARGET = 44;

async function login(page: Page) {
  await page.goto("/");
  await page.getByLabel("Login").fill(E2E_LOGIN);
  await page.getByLabel("Hasło", { exact: true }).fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Zaloguj się" }).click();
  await expect(page.getByLabel("Twoja wiadomość")).toBeEnabled();
}

/** Widoczne kontrolki mniejsze niż 44 px oraz poziome przewijanie strony. */
async function audit(page: Page) {
  return page.evaluate((min) => {
    const visible = (el: Element) => {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none";
    };
    const label = (el: Element) =>
      `${el.tagName.toLowerCase()}${el.id ? `#${el.id}` : ""} "${(el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 30)}"`;
    const small = [
      ...document.querySelectorAll(
        "button, select, input:not([type=checkbox]):not([type=radio]), textarea, [role=button]",
      ),
    ]
      .filter(visible)
      .filter((el) => {
        const r = el.getBoundingClientRect();
        return r.height < min - 0.5 || r.width < min - 0.5;
      })
      .map((el) => {
        const r = el.getBoundingClientRect();
        return `${label(el)} ${Math.round(r.width)}x${Math.round(r.height)}`;
      });
    const overflow = document.documentElement.scrollWidth - document.documentElement.clientWidth;
    return { small, overflow };
  }, MIN_TARGET);
}

test.describe("wąski ekran 360 px", () => {
  test.use({ viewport: { width: 360, height: 740 } });

  test("logowanie: bez poziomego przewijania, cele dotyku ≥ 44 px", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Login").waitFor();
    const { small, overflow } = await audit(page);
    expect(overflow).toBeLessThanOrEqual(0);
    expect(small).toEqual([]);
  });

  test("czat z odpowiedzią i otwartym panelem źródeł mieści się w 360 px", async ({ page }) => {
    await login(page);
    await page.getByLabel("Twoja wiadomość").fill("Ile kosztuje wypłata z bankomatu za granicą?");
    await page.getByRole("button", { name: "Wyślij" }).click();
    await expect(page.getByRole("log", { name: "Rozmowa" })).toContainText("3 procent");
    await page.getByRole("button", { name: /źródł/i }).first().click();
    const { small, overflow } = await audit(page);
    expect(overflow).toBeLessThanOrEqual(0);
    expect(small).toEqual([]);
  });

  test("każdy ekran z nawigacji głównej mieści się w 360 px, cele ≥ 44 px", async ({ page }) => {
    await page.route("**/v1/voice/voices", (route) =>
      route.fulfill({ status: 401, contentType: "application/json", body: "{}" }),
    );
    await login(page);
    const nav = page.getByRole("navigation", { name: "Główne" });
    // Poniżej 900 px sidebar jest zwinięty do przycisku „Menu”.
    const openMenu = () => page.getByRole("button", { name: "Menu", exact: true }).click();
    await openMenu();
    await nav.getByRole("button").first().waitFor();
    const names = await nav.getByRole("button").allInnerTexts();
    expect(names.length).toBeGreaterThan(1);
    const problems: string[] = [];
    for (const [index, name] of names.entries()) {
      if (index > 0) await openMenu();
      await nav.getByRole("button", { name, exact: true }).click();
      await page.waitForTimeout(300);
      if (name === "Ustawienia") {
        await expect(page.getByText(/Nie udało się wczytać listy głosów/)).toBeVisible();
        await expect(page.getByRole("button", { name: "Menu", exact: true })).toBeVisible();
        await expect(page.getByLabel("Login")).toHaveCount(0);
      }
      const { small, overflow } = await audit(page);
      if (overflow > 0) problems.push(`${name}: przewijanie poziome ${overflow}px`);
      for (const s of small) problems.push(`${name}: ${s}`);
    }
    expect(problems).toEqual([]);
  });
});

test("klawiatura: „Przejdź do treści” jest pierwszym punktem fokusu, a fokus jest widoczny", async ({
  page,
}) => {
  await login(page);
  await page.keyboard.press("Tab");
  const first = await page.evaluate(() => document.activeElement?.textContent?.trim() ?? "");
  expect(first.toLowerCase()).toContain("przejdź do treści");

  const invisible: string[] = [];
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press("Tab");
    const info = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el || el === document.body) return null;
      const s = getComputedStyle(el);
      const ring =
        (s.outlineStyle !== "none" && Number.parseFloat(s.outlineWidth) > 0) ||
        (s.boxShadow !== "none" && s.boxShadow !== "");
      return {
        name: `${el.tagName.toLowerCase()} ${(el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 25)}`,
        ring,
      };
    });
    if (info && !info.ring) invisible.push(info.name);
  }
  expect(invisible).toEqual([]);
});

test("prefers-reduced-motion: brak animacji i długich przejść", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await login(page);
  const moving = await page.evaluate(() =>
    [...document.querySelectorAll("*")]
      .filter((el) => {
        const s = getComputedStyle(el);
        const dur = (v: string) => Math.max(...v.split(",").map((x) => Number.parseFloat(x) || 0));
        const anim = s.animationName !== "none" && dur(s.animationDuration) > 0.05;
        return anim || dur(s.transitionDuration) > 0.05;
      })
      .map((el) => `${el.tagName.toLowerCase()}.${el.className}`),
  );
  expect(moving).toEqual([]);
});
