import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { loginUrl } from "../../app/navigation";
import { useTitle } from "../../app/useTitle";
import { Button, Field, Section, Tag } from "../../brand";
import { useMe } from "../../session";

const KINDS = ["Клас", "Підклас", "Вид", "Передісторія", "Риса", "Додаткова риса", "Закляття", "Предмет"];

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
        <Section id="kinds" title="Що можна створити" lead="Усе, що довідник dnd знає, крім чудовиськ і правил.">
          <div className="vo-tags">
            {KINDS.map((kind) => (
              <Tag key={kind}>{kind}</Tag>
            ))}
          </div>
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
