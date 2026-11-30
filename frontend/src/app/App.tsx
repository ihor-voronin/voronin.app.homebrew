import { useEffect } from "react";
import { Route, Routes, useNavigate } from "react-router-dom";

import { SiteFooter } from "../brand";
import { CardPage } from "../features/card/CardPage";
import { EditorPage } from "../features/editor/EditorPage";
import { NewPage } from "../features/editor/NewPage";
import { LandingPage } from "../features/landing/LandingPage";
import { LibraryPage } from "../features/library/LibraryPage";
import { NotFoundPage } from "../features/placeholder/NotFoundPage";
import { Placeholder } from "../features/placeholder/Placeholder";
import { Header } from "./Header";
import { LoginNotice } from "./LoginNotice";
import { usePageViews } from "./usePageViews";

/** Addresses that are the server's, not a screen of the app: a click on them is a real navigation. */
const SERVER_PATHS = /^\/(api|assets)\/|^\/(robots\.txt|sitemap\.xml)$/;

/** The brand's components render plain `<a href>`; inside the app they should not reload the page. */
function useSpaLinks(): void {
  const navigate = useNavigate();
  useEffect(() => {
    function onClick(event: MouseEvent) {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
        return;
      }
      const link = event.target instanceof Element ? event.target.closest("a[href]") : null;
      if (!link || (link.getAttribute("target") ?? "_self") !== "_self" || link.hasAttribute("download")) return;
      const href = link.getAttribute("href") ?? "";
      if (!href.startsWith("/") || href.startsWith("//") || SERVER_PATHS.test(href)) return;
      event.preventDefault();
      navigate(href);
    }
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, [navigate]);
}

export function App() {
  useSpaLinks();
  usePageViews();
  return (
    <>
      <Header />
      <LoginNotice />
      <div className="app-content">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/new" element={<NewPage />} />
          <Route path="/e/:id" element={<CardPage />} />
          <Route path="/e/:id/edit" element={<EditorPage />} />
          <Route
            path="/print"
            element={<Placeholder title="Друк карток" lead="Тут будуть картки для друку на аркуші A4." />}
          />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </div>
      <SiteFooter />
    </>
  );
}
