## Development

When starting the dev server, use background mode:

```
astro dev --background
```

Manage the background server with `astro dev stop`, `astro dev status`, and `astro dev logs`.

## Documentation

Full documentation: https://docs.astro.build

Consult these guides before working on related tasks:

- [Adding pages, dynamic routes, or middleware](https://docs.astro.build/en/guides/routing/)
- [Working with Astro components](https://docs.astro.build/en/basics/astro-components/)
- [Using React, Vue, Svelte, or other framework components](https://docs.astro.build/en/guides/framework-components/)
- [Adding or managing content](https://docs.astro.build/en/guides/content-collections/)
- [Adding styles or using Tailwind](https://docs.astro.build/en/guides/styling/)
- [Supporting multiple languages](https://docs.astro.build/en/guides/internationalization/)

# Niel Parle

## Project

Niel Parle is a French-first personal publishing project documenting the process of learning and using French in public.

It is not a French-learning course, SaaS product, or educational resource. The voice should feel personal, editorial, curious, and imperfect rather than instructional.

The public-facing identity is "Niel Parle." Do not redesign the site around a personal-name/portfolio presentation.

## Stack

- Astro
- TypeScript where already used
- Astro Content Collections
- Markdown articles
- Plain CSS
- GitHub
- Netlify

Prefer Astro and browser-native functionality over adding dependencies.

Do not introduce React, Vue, Svelte, Tailwind, UI libraries, or other frameworks unless explicitly requested.

## Architecture

The site is static-first.

Articles live in:

src/content/articles/

The article collection is defined in:

src/content.config.ts

Dynamic article routes are handled by:

src/pages/articles/[id].astro

Homepage article listings should come from the content collection rather than being manually duplicated.

Reusable site sections belong in:

src/components/

Shared page structures belong in:

src/layouts/

Global foundations and design tokens belong in:

src/styles/global.css

Component-specific presentation should generally remain scoped to the component.

## Design direction

The visual language is editorial rather than app-like.

Important characteristics:

- warm off-white background
- near-black text
- restrained red accent
- serif display typography
- sans-serif metadata/navigation
- generous whitespace
- thin rules and borders
- strong typographic hierarchy
- restrained imagery
- asymmetric inline portrait treatment in the homepage hero

Preserve the existing visual system unless explicitly asked to redesign it.

### Avoid

Do not introduce generic AI/SaaS aesthetics such as:

- card-heavy layouts
- excessive rounded rectangles
- pills everywhere
- gradients
- drop shadows
- decorative blobs
- glassmorphism
- oversized generic CTA buttons
- unnecessary icons
- unnecessary animation
- generic startup-style hero sections

Do not replace deliberate editorial layouts with conventional component-library patterns merely because they are easier to implement.

## Content and language

French is the site's default public language.

Do not rewrite French copy merely to make it sound more corporate, polished, or instructional.

Some imperfection is compatible with the purpose of the project.

Do not invent biographical details, motivations, goals, or claims about the person behind Niel Parle.

## Development principles

Before changing code:

1. Inspect the existing implementation.
2. Understand which component/layout owns the behavior.
3. Make the smallest coherent change.
4. Preserve existing architecture unless there is a concrete reason to change it.

Do not perform unrelated refactors during feature work.

Do not install a dependency when the feature can reasonably be implemented with existing Astro/browser capabilities.

Do not modify unrelated design or copy without being asked.

## Verification

After meaningful changes:

1. Run the relevant checks.
2. Run `npm run build`.
3. Report any errors.
4. Summarize which files changed and why.
5. Mention any assumptions or compromises made.

Never claim a change works if the build or relevant verification failed.

## Git workflow

`main` represents production.

Feature work should happen on separate branches.

Do not merge into `main` or push production changes unless explicitly instructed.

A normal workflow is:

feature branch
→ implementation
→ local review
→ build verification
→ commit
→ GitHub
→ Netlify Deploy Preview
→ approval
→ merge to main
→ production

## TikTok videos

The daily @nielparle videos are prepped by `tiktok/` (footage lives outside git in
`video-content/`). Before working on them, read `tiktok/VIDEO-WORKFLOW.md`, including the
"For an AI agent" steps for building them in Edits for Mac. Always confirm the Jour number with the
user before building: it follows posting (last posted + 1), not the calendar.
