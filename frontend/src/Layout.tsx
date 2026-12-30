import { useEffect } from "react";
import { NavLink, Outlet, useLocation } from "react-router";

import { s } from "./strings";

const links = [
  { to: "/", label: s.nav.home },
  { to: "/nastavnici", label: s.nav.teachers },
  { to: "/predmeti", label: s.nav.courses },
  { to: "/programi", label: s.nav.programs },
  { to: "/ucionice", label: s.nav.rooms },
  { to: "/grupe", label: s.nav.groups },
  { to: "/raspodela", label: s.nav.allocations },
  { to: "/dostupnost", label: s.nav.availability },
  { to: "/pravila", label: s.nav.rules },
  { to: "/generisanje", label: s.nav.generation },
  { to: "/raspored", label: s.nav.schedule },
  { to: "/otkazani-casovi", label: s.nav.changes },
  { to: "/dogadjaji", label: s.nav.events },
  { to: "/evidencija", label: s.nav.changeLog },
];

export default function Layout() {
  const { pathname } = useLocation();

  // Nepoznata putanja prikazuje početnu stranu, pa i naslov kartice prati nju.
  useEffect(() => {
    const path = pathname.replace(/\/+$/, "") || "/";
    const current = links.find((link) => link.to === path) ?? links[0];
    document.title = `${s.shortTitle} | ${current.label}`;
  }, [pathname]);

  return (
    <>
      <header className="top">
        <span className="brand">
          <img src="/favicon-192x192.png" alt="" width="28" height="28" />
          {s.appTitle}
        </span>
        <nav>
          {links.map((link) => (
            <NavLink key={link.to} to={link.to} end={link.to === "/"}>
              {link.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main>
        <Outlet />
      </main>
    </>
  );
}
