import { useTitle } from "../../app/useTitle";

interface Props {
  title: string;
  lead: string;
}

/** A screen that is not built yet: the route works, the page says so. Replaced screen by screen (library, card,
 * editor, print). */
export function Placeholder({ title, lead }: Props) {
  useTitle(title);
  return (
    <main className="vo-page">
      <div className="vo-page-head">
        <h1 className="vo-h1">{title}</h1>
        <p className="vo-lead">{lead}</p>
      </div>
    </main>
  );
}
