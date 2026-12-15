"use client";

import { ArrowRight, Menu, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { BrandMark } from "@/components/BrandMark";
import { ThemeToggle } from "@/components/ThemeToggle";

const NAV_ITEMS = [
  { href: "#uygulama", label: "Uygulama" },
  { href: "#ozellikler", label: "Özellikler" },
  { href: "#bolumler", label: "Bölümler" },
  { href: "#mobil", label: "Mobil" },
  { href: "/basvurulanlar", label: "Başvurulanlar" },
  { href: "#sss", label: "SSS" },
];

export function LandingNav() {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <>
      <header className="site-nav">
        <div className="wrap site-nav__inner">
          <a href="#ust" className="brand-link">
            <BrandMark size={28} />
            <span>Staj Radar</span>
          </a>

          <nav className="site-nav__links" aria-label="Ana gezinme">
            {NAV_ITEMS.map((item) =>
              item.href.startsWith("/") ? (
                <Link key={item.href} href={item.href} className="site-nav__link">
                  {item.label}
                </Link>
              ) : (
                <a key={item.href} href={item.href} className="site-nav__link">
                  {item.label}
                </a>
              )
            )}
          </nav>

          <div className="site-nav__actions">
            <ThemeToggle />
            <Link href="/ilanlar" className="btn btn-primary site-nav__cta-desktop">
              <span>İlanları aç</span>
              <ArrowRight size={16} />
            </Link>
            <button
              type="button"
              className="icon-btn nav-mobile-toggle"
              aria-expanded={menuOpen}
              aria-label={menuOpen ? "Menüyü kapat" : "Menüyü aç"}
              onClick={() => setMenuOpen((prev) => !prev)}
            >
              {menuOpen ? <X size={18} /> : <Menu size={18} />}
            </button>
          </div>
        </div>
      </header>

      {menuOpen && (
        <div className="mobile-drawer" role="dialog" aria-label="Mobil menü">
          <div className="mobile-drawer__list">
            {NAV_ITEMS.map((item) =>
              item.href.startsWith("/") ? (
                <Link
                  key={item.href}
                  href={item.href}
                  className="mobile-drawer__link"
                  onClick={() => setMenuOpen(false)}
                >
                  {item.label}
                </Link>
              ) : (
                <a
                  key={item.href}
                  href={item.href}
                  className="mobile-drawer__link"
                  onClick={() => setMenuOpen(false)}
                >
                  {item.label}
                </a>
              )
            )}
          </div>

          <Link
            href="/ilanlar"
            className="btn btn-primary btn-xl"
            style={{ width: "100%" }}
            onClick={() => setMenuOpen(false)}
          >
            <span>İlanları aç</span>
            <ArrowRight size={18} />
          </Link>
        </div>
      )}
    </>
  );
}
