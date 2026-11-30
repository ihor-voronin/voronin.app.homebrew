import { Link } from "react-router-dom";

import { useTitle } from "../../app/useTitle";

/** A path the app has no screen for. (The server answers a real 404 for such addresses on a first load; this is
 * for a move inside the already loaded app.) */
export function NotFoundPage() {
  useTitle("Такої сторінки немає");
  return (
    <main className="vo-page">
      <div className="vo-page-head">
        <span className="vo-eyebrow">Помилка 404</span>
        <h1 className="vo-h1">Такої сторінки немає</h1>
        <p className="vo-lead">Можливо, посилання застаріло або в адресі помилка. Почніть з головної.</p>
        <div className="vo-actions">
          <Link className="vo-btn vo-btn-primary" to="/">
            На головну
          </Link>
        </div>
      </div>
    </main>
  );
}
