
"use client";

import { useState } from "react";
import Link from "next/link";

const navigation = [
  { label: "Explore", href: "/#destinations" },
  { label: "Experiences", href: "/#experiences" },
  { label: "Plan a trip", href: "/plan-trip" },
  { label: "My journeys", href: "/trips" },
];

export default function SiteHeader() {
  const [menuOpen, setMenuOpen] = useState(false);

  function closeMenu() {
    setMenuOpen(false);
  }

  return (
    <header className="aurevo-header">
      <div className="aurevo-header-inner">
        <Link
          href="/"
          className="aurevo-brand"
          onClick={closeMenu}
          aria-label="AUREVO home"
        >
          AUREVO<span>.</span>
        </Link>

        <nav className="aurevo-desktop-nav" aria-label="Main navigation">
          {navigation.map((item) => (
            <Link key={item.label} href={item.href}>
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="aurevo-header-actions">
          <Link href="/login" className="aurevo-login-link">
            Log in
          </Link>
          <Link href="/register" className="aurevo-start-button">
            Get started
          </Link>
        </div>

        <button
          type="button"
          className="aurevo-menu-toggle"
          onClick={() => setMenuOpen((open) => !open)}
          aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={menuOpen}
          aria-controls="aurevo-mobile-navigation"
        >
          {menuOpen ? "×" : "☰"}
        </button>
      </div>

      {menuOpen && (
        <nav
          id="aurevo-mobile-navigation"
          className="aurevo-mobile-nav"
          aria-label="Mobile navigation"
        >
          {navigation.map((item) => (
            <Link key={item.label} href={item.href} onClick={closeMenu}>
              {item.label}
            </Link>
          ))}

          <div className="aurevo-mobile-actions">
            <Link href="/login" onClick={closeMenu}>
              Log in
            </Link>
            <Link
              href="/register"
              className="aurevo-start-button"
              onClick={closeMenu}
            >
              Get started
            </Link>
          </div>
        </nav>
      )}
    </header>
  );
}
