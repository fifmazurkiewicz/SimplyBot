import { screen } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";

/** Otwiera menu konta w pasku górnym (jeśli jeszcze zamknięte) i klika pozycję po nazwie. */
export async function clickUserMenuItem(user: UserEvent, name: string) {
  if (!screen.queryByRole("menu", { name: "Konto" })) {
    await user.click(await screen.findByRole("button", { name: /^.*\((admin|użytkownik)\)$/ }));
  }
  await user.click(await screen.findByRole("menuitem", { name }));
}
