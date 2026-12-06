# Foreman landing page

Source for the Foreman project landing page (the same page linked from the submission).
React + TypeScript + plain CSS, no component library. Screenshots in `src/photos/` are real
captures of the dashboard running the alpha dataset.

## Build

Any Vite React-TS setup works:

```bash
npm create vite@latest foreman-site -- --template react-ts
cp -r src/* foreman-site/src/        # App.tsx, main.tsx, style.css, photos/
cd foreman-site && npm install
npm run dev                          # local preview
npm run build                        # static site in dist/
```

`main.tsx` here renders `<App />` directly. The privately hosted deployment wraps the same
component in its host's file router; that wrapper is the only difference and is not needed
for a standalone build.

All figures on the page (bid totals, leveled gaps, lead-time p50/p90) are read from the
committed alpha run (`python -m foreman run alpha --fresh`) and the main README; sample data
is synthetic.
