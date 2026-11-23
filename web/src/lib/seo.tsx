import { Helmet } from "react-helmet-async";

export const SITE_URL = ((import.meta.env.VITE_SITE_URL as string | undefined) ?? "https://praveshiq.example").replace(/\/$/, "");
export const SITE_NAME = "PraveshIQ";

type Props = {
  title: string; description: string; path: string; noindex?: boolean; image?: string;
  jsonLd?: Record<string, unknown> | Record<string, unknown>[]; breadcrumbs?: { name: string; path: string }[]; type?: "website" | "article";
};

/** Per-page metadata: unique title/description, canonical, Open Graph, Twitter, JSON-LD (only for visible content). */
export function Seo({ title, description, path, noindex, image = "/og-image.png", jsonLd, breadcrumbs, type = "website" }: Props) {
  const url = `${SITE_URL}${path}`;
  const full = title.includes(SITE_NAME) ? title : `${title} | ${SITE_NAME}`;
  const ld: Record<string, unknown>[] = Array.isArray(jsonLd) ? jsonLd : jsonLd ? [jsonLd] : [];
  if (breadcrumbs?.length) {
    ld.push({
      "@context": "https://schema.org", "@type": "BreadcrumbList",
      itemListElement: breadcrumbs.map((b, i) => ({ "@type": "ListItem", position: i + 1, name: b.name, item: `${SITE_URL}${b.path}` })),
    });
  }
  const verification = import.meta.env.VITE_GOOGLE_SITE_VERIFICATION as string | undefined;
  return (
    <Helmet>
      <title>{full}</title>
      <meta name="description" content={description.slice(0, 165)} />
      <link rel="canonical" href={url} />
      {noindex && <meta name="robots" content="noindex,nofollow" />}
      {verification && <meta name="google-site-verification" content={verification} />}
      <meta property="og:site_name" content={SITE_NAME} />
      <meta property="og:type" content={type} />
      <meta property="og:title" content={full} />
      <meta property="og:description" content={description.slice(0, 200)} />
      <meta property="og:url" content={url} />
      <meta property="og:image" content={`${SITE_URL}${image}`} />
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:title" content={full} />
      <meta name="twitter:description" content={description.slice(0, 200)} />
      {ld.map((o, i) => (
        <script key={i} type="application/ld+json">{JSON.stringify(o).replace(/</g, "\\u003c")}</script>
      ))}
    </Helmet>
  );
}

export const ORG_LD = {
  "@context": "https://schema.org", "@type": "Organization", name: SITE_NAME, url: SITE_URL, logo: `${SITE_URL}/logo-mark.svg`,
  description: "Evidence-based admission intelligence for NEET UG, NEET PG, BDS, AYUSH, nursing and engineering aspirants in India.",
};
