import { useState } from "react";
import { useLocation } from "react-router-dom";

import { logout } from "../api/client";
import { Avatar, Button, SiteHeader } from "../brand";
import { useMe } from "../session";
import { loginUrl, nav } from "./navigation";

const SECTIONS = [
  { label: "Каталог", href: "/catalog" },
  { label: "Моє homebrew", href: "/library" },
  { label: "Новий запис", href: "/new" },
];

function current(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** The brand's SiteHeader: the homebrew mark, the sections, and «Увійти» or the name with «Вийти». */
export function Header() {
  const { pathname, search } = useLocation();
  const me = useMe();
  const [failed, setFailed] = useState(false);

  async function signOut() {
    setFailed(false);
    try {
      nav.goto(await logout());
    } catch {
      setFailed(true);
    }
  }

  let end = null;
  if (me.data) {
    end = (
      <div className="vo-cluster">
        {/* Initials only, never `me.data.picture`: it is a third-party URL (Google, Telegram…) that the CSP's
            img-src refuses, and loading it would contact that party before any consent. */}
        <Avatar name={me.data.name} size="sm" />
        <span className="app-user-name">{me.data.name}</span>
        <Button variant="ghost" className="vo-btn-sm" onClick={signOut}>
          {failed ? "Не вдалося вийти. Ще раз" : "Вийти"}
        </Button>
      </div>
    );
  } else if (!me.isPending) {
    end = (
      <a className="vo-btn vo-btn-secondary vo-btn-sm" href={loginUrl(pathname + search)}>
        Увійти
      </a>
    );
  }

  return (
    <SiteHeader
      name="homebrew"
      mark="/assets/brand/icon.svg"
      links={SECTIONS.map((section) => ({ ...section, current: current(pathname, section.href) }))}
      end={end}
    />
  );
}
