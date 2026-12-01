import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TrackBCall } from "./TrackBCall";

describe("TrackBCall EB-08 placeholder", () => {
  it("pokazuje wyłączony przycisk Zadzwoń (Track B)", () => {
    render(<TrackBCall />);
    const button = screen.getByRole("button", { name: "Zadzwoń (Track B)" });
    expect(button).toBeDisabled();
    expect(screen.getByText(/Placeholder EB-08/)).toBeInTheDocument();
  });
});
