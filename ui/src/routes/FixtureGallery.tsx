import { Link } from "react-router-dom";
import { fixtureNames, sampleLabel } from "../lib/fixtures";

/** Fixture-mode replacement of /upload: the recorded engine results, each opens the real Result screen. */
export function FixtureGallery() {
  const names = fixtureNames.filter((n) => n !== "compare");
  return (
    <main className="mx-auto max-w-3xl px-6 py-16">
      <h1 className="text-[28px] font-semibold tracking-[-0.03em] text-ink">TypeTrace, recorded results</h1>
      <p className="mt-3 text-[15px] text-ink/70">
        This is a static build without the engine. Each sample is a real <code>typetrace analyze</code> result recorded
        from a screenshot; nothing here is computed in your browser. Run the engine to analyse your own screenshots.
      </p>
      <ul className="mt-8 grid gap-3 sm:grid-cols-2">
        {names.map((n) => (
          <li key={n}>
            <Link to={`/fixture/${n}`} className="block rounded-lg border border-ink/10 p-4 hover:border-ink/40">
              <span className="font-mono-tab text-[12px] uppercase text-ink/50">{n}</span>
              <span className="mt-1 block text-[15px] text-ink">{sampleLabel(n)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
