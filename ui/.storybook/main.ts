import type { StorybookConfig } from "@storybook/react-vite";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const FONTS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../data/fonts");

/** Find a font file by basename under data/fonts (the corpus is never committed). */
function findFont(name: string): string | null {
  if (!fs.existsSync(FONTS)) return null;
  for (const fam of fs.readdirSync(FONTS)) {
    const p = path.join(FONTS, fam, name);
    if (fs.existsSync(p)) return p;
  }
  return null;
}

const config: StorybookConfig = {
  framework: "@storybook/react-vite",
  stories: ["../src/**/*.stories.@(ts|tsx)"],
  viteFinal: async (cfg) => {
    cfg.plugins = [
      ...(cfg.plugins ?? []),
      {
        name: "typetrace-fonts",
        configureServer(server) {
          // Same route as the API (/v1/fonts/:id/file), served from the local corpus when present.
          server.middlewares.use((req, res, next) => {
            const m = /^\/v1\/fonts\/([^/]+)\/file/.exec(req.url ?? "");
            if (!m) return next();
            const file = findFont(decodeURIComponent(m[1]!));
            if (!file) {
              res.statusCode = 404;
              return res.end();
            }
            res.setHeader("content-type", "font/ttf");
            fs.createReadStream(file).pipe(res);
          });
        },
      },
    ];
    return cfg;
  },
};
export default config;
