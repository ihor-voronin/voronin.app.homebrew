import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { catalogKinds } from "../../api/catalog";
import type { Category } from "../../api/client";
import { loginUrl } from "../../app/navigation";
import { useTitle } from "../../app/useTitle";
import { Button, Field, Section } from "../../brand";
import { useMe } from "../../session";
import { KindIcon } from "../catalog/KindIcon";
import { kindOf } from "../kinds";
import "./landing.css";

/** «Що є в каталозі»: the kinds in the landing order (the server's `KINDS`). */
const HOME_KINDS: readonly Category[] = ["class", "subclass", "species", "background", "feat", "optionalfeature", "spell", "item"];

/** 1157 → «1 157»: thousands split by a narrow no-break space (U+202F). */
export function groupDigits(count: number): string {
  return String(count).replace(/\B(?=(\d{3})+(?!\d))/g, "\u202f");
}

const STEPS = [
  { title: "Опишіть", text: "Назва, текст і те, що для цього типу записів потрібно за правилами довідника." },
  { title: "Опублікуйте", text: "З запису виходить картка: її видно за посиланням, її можна зберегти й завантажити як PNG." },
  { title: "Додайте персонажу", text: "У майстрі персонажа на dnd.voronin.app збережене й створене вами стає вибором." },
];

/** The catalog's search: the form has a technical id and the route template as its `action`, so GA4 never reads the
 * query from it; submitting moves inside the app. */
function CatalogSearch() {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const q = text.trim().replace(/\s+/g, " ");
    navigate(q ? `/catalog?q=${encodeURIComponent(q)}` : "/catalog");
  }
  return (
    <form id="landing-search" name="landing-search" role="search" action="/catalog" className="app-landing-search" onSubmit={onSubmit}>
      <Field
        label="Пошук у каталозі"
        type="search"
        name="q"
        value={text}
        maxLength={100}
        autoComplete="off"
        placeholder="Закляття, предмет, клас..."
        onChange={(event: { target: { value: string } }) => setText(event.target.value)}
      />
      <Button variant="secondary" type="submit">
        Шукати
      </Button>
    </form>
  );
}

/** Each kind is a link to the catalog's search for it; its count follows once loaded. Without the counts (still loading,
 * or the request failed) the links work all the same, just without numbers. */
function CatalogKinds() {
  // The server caches the counts 5 minutes (`public, max-age=300`): asking again sooner gains nothing.
  const counts = useQuery({ queryKey: ["catalog-kinds"], queryFn: catalogKinds, retry: false, staleTime: 5 * 60 * 1000 });
  const countOf = new Map(counts.data?.kinds.map((row) => [row.kind, row.count]));
  return (
    <ul className="app-home-kinds">
      {HOME_KINDS.map((kind) => {
        const count = countOf.get(kind);
        return (
          <li key={kind}>
            <Link className="vo-btn vo-btn-secondary app-home-kind" to={`/catalog?kind=${kind}`}>
              <KindIcon kind={kind} />
              {/* One flex item for the words: a bare text node and a count span would be two, and the button's
                  inline-flex would drop the count's leading space (the gap alone would sit before « · »). */}
              <span className="app-home-kind-label">
                {kindOf(kind)?.singular}
                {count === undefined ? null : <span className="app-home-kind-count"> · {groupDigits(count)}</span>}
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** The first screen: what homebrew is and where to start (search engines index it, `/catalog` and public cards). */
export function LandingPage() {
  useTitle("Конструктор homebrew для D&D 5e");
  const me = useMe();
  // Without a session «Створити запис» signs in first and comes back to the editor.
  const create = me.data ? (
    <Link className="vo-btn vo-btn-primary" to="/new">
      Створити запис
    </Link>
  ) : (
    <a className="vo-btn vo-btn-primary" href={loginUrl("/new")}>
      Створити запис
    </a>
  );

  return (
    <main>
      <div className="vo-glow">
        <div className="vo-page app-hero">
          <div className="vo-page-head">
            <span className="vo-eyebrow">Конструктор для D&amp;D 5e</span>
            <h1 className="vo-h1">Власне homebrew для D&amp;D 5e</h1>
            <p className="vo-lead">
              Власні класи, види, закляття й предмети для D&amp;D 5e — у форматі довідника dnd.voronin.app. Опишіть
              запис, опублікуйте його картку й поділіться посиланням. Створене лишається у вашій бібліотеці.
            </p>
            <div className="vo-actions">
              {create}
              <a className="vo-btn vo-btn-secondary" href="https://dnd.voronin.app">
                Лист персонажа на dnd.voronin.app
              </a>
            </div>
            <CatalogSearch />
          </div>
        </div>
      </div>
      <div className="vo-page app-below">
        <Section
          id="kinds"
          title="Що є в каталозі"
          lead="Усе, що довідник dnd знає, крім чудовиськ і правил. Оберіть, що шукати, — або створіть своє."
        >
          <CatalogKinds />
        </Section>
        <Section id="how" title="Як це працює">
          <ol className="vo-stack app-steps">
            {STEPS.map((step) => (
              <li key={step.title}>
                <h3 className="vo-h3">{step.title}</h3>
                <p className="vo-lead">{step.text}</p>
              </li>
            ))}
          </ol>
        </Section>
      </div>
    </main>
  );
}
