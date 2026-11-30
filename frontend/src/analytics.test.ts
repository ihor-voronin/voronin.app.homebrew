import { describe, expect, it, vi } from "vitest";

import { track } from "./analytics";

describe("track()", () => {
  it("is a no-op without Umami", () => {
    expect((window as { umami?: unknown }).umami).toBeUndefined();
    expect(() => track("entry-create", { kind: "spell" })).not.toThrow();
  });

  it("passes the event and its properties to Umami when the script is loaded", () => {
    const umami = { track: vi.fn() };
    (window as { umami?: unknown }).umami = umami;

    track("entry-publish", { kind: "item" });
    track("library-add");

    expect(umami.track).toHaveBeenNthCalledWith(1, "entry-publish", { kind: "item" });
    expect(umami.track).toHaveBeenNthCalledWith(2, "library-add", undefined);
  });

  it("never lets a failing analytics script break the page", () => {
    (window as { umami?: unknown }).umami = {
      track: () => {
        throw new Error("blocked");
      },
    };
    expect(() => track("library-add")).not.toThrow();
  });
});
