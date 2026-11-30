import { expect, test as base } from "@playwright/test";

import { type WatchOptions, type Watcher, watch } from "./watch.ts";

interface Fixtures {
  /** Кожна сторінка тесту слухається автоматично; наприкінці тест падає, якщо були помилки консолі чи CSP. */
  watcher: Watcher;
  watchOptions: WatchOptions;
}

export const test = base.extend<Fixtures>({
  watchOptions: [{}, { option: true }],
  watcher: [
    async ({ page, watchOptions }, use) => {
      const watcher = await watch(page, watchOptions);
      await use(watcher);
      expect(watcher.problems, "помилки консолі / порушення CSP").toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };
