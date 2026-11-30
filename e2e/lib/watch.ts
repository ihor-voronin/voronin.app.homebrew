import type { ConsoleMessage, Page } from "@playwright/test";

/** Що зібрав спостерігач: помилки консолі та порушення CSP на всіх завантаженнях сторінки. */
export interface Watcher {
  problems: string[];
}

export interface WatchOptions {
  /** Повідомлення, які тест свідомо очікує (наприклад, 404 власної сторінки). */
  ignore?: (message: ConsoleMessage) => boolean;
}

/** Анонімний `/api/v1/me` відповідає 401: Chrome пише про це в консоль, але це не помилка застосунку. */
function expectedNoise(message: ConsoleMessage): boolean {
  const { url } = message.location();
  return message.text().includes("Failed to load resource") && /\/api\/v1\/me$/.test(url) && message.text().includes("401");
}

/** Слухає `console` (error) і `securitypolicyviolation` на кожній сторінці й кожному переході. */
export async function watch(page: Page, options: WatchOptions = {}): Promise<Watcher> {
  const watcher: Watcher = { problems: [] };
  await page.exposeFunction("__e2eCsp", (text: string) => {
    watcher.problems.push(`CSP: ${text}`);
  });
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (event) => {
      const report = (window as unknown as { __e2eCsp?: (text: string) => void }).__e2eCsp;
      report?.(`${event.violatedDirective} заблокував ${event.blockedURI || "inline"} (${event.documentURI})`);
    });
  });
  page.on("console", (message) => {
    if (message.type() !== "error" || expectedNoise(message) || options.ignore?.(message)) return;
    watcher.problems.push(`console.error: ${message.text()} @ ${message.location().url}`);
  });
  // Звичайний прогін не має помилок, тож Sentry не отримує жодної події. Конверт `session` (release health, status ok)
  // Sentry SDK шле на кожне завантаження сторінки: це не помилка, його пропускаємо; `event`/`transaction` ні.
  page.on("request", (request) => {
    if (!/(^|\.)sentry\.io$/.test(new URL(request.url()).hostname)) return;
    const body = request.postData() ?? "";
    if (/"type":"(event|transaction|feedback|replay_event)"/.test(body) || /"status":"(crashed|abnormal|errored)"/.test(body)) {
      watcher.problems.push(`подія Sentry: ${body.slice(0, 200)}`);
    }
  });
  page.on("pageerror", (error) => {
    watcher.problems.push(`pageerror: ${error.message}`);
  });
  return watcher;
}
