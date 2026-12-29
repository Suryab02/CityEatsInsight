import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import process from "node:process";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

// WhatsApp, X and others don't run JavaScript, so each city page gets its own copy of
// index.html with the city's title and description in the link-preview tags.
function cityPreviews() {
  return {
    name: "city-previews",
    apply: "build",
    closeBundle() {
      const site = process.env.SITE_URL || (process.env.VERCEL_PROJECT_PRODUCTION_URL
        ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}` : "https://city-eats-insight.vercel.app");
      const dist = "dist";
      const base = readFileSync(join(dist, "index.html"), "utf8").replaceAll("%SITE%", site);
      writeFileSync(join(dist, "index.html"), base);
      let cities = [];
      try {
        cities = JSON.parse(readFileSync(join(dist, "data", "index.json"), "utf8")).cities || [];
      } catch {
        return; // no data yet: every page keeps the general preview
      }
      // a sitemap and robots.txt so search engines find every city page
      const day = (t) => new Date(t * 1000).toISOString().slice(0, 10);
      const urls = [`  <url><loc>${site}/</loc></url>`, ...cities.flatMap((c) =>
        ["", "/dishes", "/map"].map((p) => `  <url><loc>${site}/city/${c.slug}${p}</loc><lastmod>${day(c.generated_at)}</lastmod></url>`))];
      writeFileSync(join(dist, "sitemap.xml"),
        `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join("\n")}\n</urlset>\n`);
      writeFileSync(join(dist, "robots.txt"), `User-agent: *\nAllow: /\nSitemap: ${site}/sitemap.xml\n`);
      for (const c of cities) {
        const views = { "": "Best food", dishes: "Best dishes", map: "Food map" };
        for (const [path, what] of Object.entries(views)) {
          const url = `${site}/city/${c.slug}${path ? `/${path}` : ""}`;
          const title = `${what} in ${c.name}, as locals say | CityEatsInsight`;
          const top = (c.top || []).slice(0, 3).join(", ");
          const desc = `${top ? `Top picks: ${top}. ` : ""}What ${c.people.toLocaleString("en-IN")} people on Reddit recommend in ${c.name}, with their comments to back it up.`;
          const html = base
            .replace(/<title>[^<]*<\/title>/, `<title>${esc(title)}</title>`)
            .replace(/(<meta name="description" content=")[^"]*/, `$1${esc(desc)}`)
            .replace(/(<meta property="og:title" content=")[^"]*/, `$1${esc(title)}`)
            .replace(/(<meta property="og:description" content=")[^"]*/, `$1${esc(desc)}`)
            .replace(/(<meta property="og:url" content=")[^"]*/, `$1${esc(url)}`)
            .replace(/(<link rel="canonical" href=")[^"]*/, `$1${esc(url)}`);
          const file = join(dist, "city", c.slug, path, "index.html");
          mkdirSync(dirname(file), { recursive: true });
          writeFileSync(file, html);
        }
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), cityPreviews()],
});
