import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Modal } from "./feedback";

function Form() {
  const [open, setOpen] = useState(true);
  const [f, setF] = useState({ name: "", year: "" });
  return (
    <Modal open={open} onClose={() => setOpen(false)} title="New list">
      <label>Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
      <label>Year<input value={f.year} onChange={(e) => setF({ ...f, year: e.target.value })} /></label>
    </Modal>
  );
}

describe("Modal", () => {
  it("keeps focus in the field being typed in (inline onClose re-renders)", async () => {
    const user = userEvent.setup();
    render(<Form />);
    await new Promise((r) => setTimeout(r, 50));
    const year = screen.getByLabelText("Year");
    await user.click(year);
    await user.keyboard("2026");
    await new Promise((r) => setTimeout(r, 50));
    expect(year).toHaveValue("2026");
    expect(year).toHaveFocus();
    expect(screen.getByLabelText("Name")).toHaveValue("");
  });
});
