import { NavLink, Outlet } from "react-router";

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
  { to: "/raspored", label: s.nav.schedule },
  { to: "/otkazani-casovi", label: s.nav.changes },
  { to: "/dogadjaji", label: s.nav.events },
];

export default function Layout() {
  return (
    <>
      <header className="top">
        <span className="brand">{s.appTitle}</span>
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
