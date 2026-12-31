import { defineConfig } from 'astro/config';

// Works seamlessly both locally (http://127.0.0.1:4321) and on GitHub Pages
// Set SITE_URL / BASE_PATH env vars in GitHub Actions if hosting under /<repo-name>/
export default defineConfig({
  output: 'static',
  site: process.env.SITE_URL || 'https://wofeloh916.github.io',
  base: process.env.BASE_PATH || '/maryada-ki-darar/',
  build: {
    format: 'directory',
  },
});
