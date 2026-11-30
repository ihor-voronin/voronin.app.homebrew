import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import * as errors from "../errors";
import { ErrorBoundary } from "./ErrorBoundary";

function Boom(): never {
  throw new Error("render failed");
}

describe("ErrorBoundary", () => {
  it("renders its children while nothing fails", () => {
    render(
      <ErrorBoundary>
        <p>усе гаразд</p>
      </ErrorBoundary>,
    );

    expect(screen.getByText("усе гаразд")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows the brand Notice with a reload button, reports the error and reloads on click", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const report = vi.spyOn(errors, "reportError").mockImplementation(() => {});
    const reload = vi.fn();

    render(
      <ErrorBoundary onReload={reload}>
        <Boom />
      </ErrorBoundary>,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Щось пішло не так. Ваші зміни збережено локально.");
    expect(report).toHaveBeenCalledTimes(1);
    expect(report.mock.calls[0][0]).toBeInstanceOf(Error);

    await userEvent.click(screen.getByRole("button", { name: "Перезавантажити" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
