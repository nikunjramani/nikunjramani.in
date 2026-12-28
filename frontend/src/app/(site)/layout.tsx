// Content changes must reach visitors without a stale CDN response (ADR 0014).
export const revalidate = 0;

import type { Metadata } from "next";
import type { ReactNode } from "react";

import { getProfile } from "@/lib/data/profile";
import { getSiteConfig } from "@/lib/data/site-config";
import { SITE_NAME, SITE_URL } from "@/lib/site";
import { SkipLink } from "@/shared/components/skip-link";
import { ThemeProvider } from "@/shared/components/theme-provider";
import { fontVariables } from "@/site/fonts";
import { Announcement } from "@/site/components/announcement";
import { Footer } from "@/site/components/footer";
import { JsonLd } from "@/site/components/json-ld";
import { Nav } from "@/site/components/nav";
import { Container } from "@/site/components/spec";

import "@/site/site.css";

/** Site-wide defaults, from the admin's settings; a page's own metadata overrides them. */
export async function generateMetadata(): Promise<Metadata> {
  const { defaultSeo } = await getSiteConfig();

  return {
    metadataBase: new URL(SITE_URL),
    title: { default: defaultSeo?.metaTitle ?? SITE_NAME, template: `%s — ${SITE_NAME}` },
    description: defaultSeo?.metaDescription ?? "Portfolio and writing.",
    keywords: defaultSeo?.keywords,
    ...(defaultSeo?.ogImageUrl ? { openGraph: { images: [defaultSeo.ogImageUrl] } } : {}),
    ...(defaultSeo?.noIndex ? { robots: { index: false, follow: true } } : {}),
  };
}

/** Root layout of the public site — one of two; the admin has its own (ADR 0021). */
export default async function SiteLayout({ children }: { children: ReactNode }) {
  const [profile, siteConfig] = await Promise.all([getProfile(), getSiteConfig()]);

  return (
    <html lang="en" suppressHydrationWarning className={`${fontVariables} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <SkipLink />
        <ThemeProvider attribute="class" defaultTheme="dark" enableSystem>
          <JsonLd
            data={{
              "@context": "https://schema.org",
              "@type": "WebSite",
              url: SITE_URL,
              name: profile?.name ?? SITE_NAME,
            }}
          />
          {profile ? (
            <JsonLd
              data={{
                "@context": "https://schema.org",
                "@type": "Person",
                name: profile.name,
                url: SITE_URL,
                jobTitle: profile.headline,
                ...(profile.email ? { email: profile.email } : {}),
                ...(profile.socials?.length
                  ? { sameAs: profile.socials.map((s) => s.url) }
                  : {}),
              }}
            />
          ) : null}

          <div id="top" />
          <Announcement announcement={siteConfig.announcement} />
          <Nav />
          <main id="main-content" className="flex-1">
            {siteConfig.maintenanceMode ? <Maintenance /> : children}
          </main>
          <Footer />
        </ThemeProvider>
      </body>
    </html>
  );
}

/** Shown in place of every page while `maintenanceMode` is on. A notice, not an access control. */
function Maintenance() {
  return (
    <Container className="py-24 sm:py-32">
      <h1 className="text-3xl font-semibold tracking-tight font-stretch-125% text-balance">
        Down for maintenance
      </h1>
      <p className="mt-4 text-lg text-muted-foreground">The site will be back shortly.</p>
    </Container>
  );
}
