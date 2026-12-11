import type { Metadata } from "next";
import Script from "next/script";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "Staj Radar — Üniversite öğrencileri için staj ve genç yetenek ilanı radarı",
  description:
    "Güncel staj ve genç yetenek ilanlarını 12 bölüm kategorisine, şehre ve çalışma şekline göre filtreleyin, doğrudan şirketin kendi sayfasından başvurun.",
  icons: {
    icon: "/favicon.svg",
  },
};

const themeInitScript = `
(function () {
  try {
    var saved = localStorage.getItem("staj-radar-theme");
    if (saved === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
    }
  } catch (e) {}
})();
`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="tr" suppressHydrationWarning>
      <head>
        <meta name="theme-color" content="#F8F9FA" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap"
        />
        <Script id="staj-radar-theme-init" strategy="beforeInteractive">
          {themeInitScript}
        </Script>
      </head>
      <body>{children}</body>
    </html>
  );
}
