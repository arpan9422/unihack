# Next.js Frontend Initialization & Scaffolding

Based on the extensive visual analysis of the Figma prototype, I have a complete understanding of the application's UI architecture. We are ready to move ahead and implement the frontend. 

The application follows a standard dashboard layout with a dark left sidebar for navigation and a top header for contextual actions, housing several core views (Overview, Catalog, Enrichment, etc.).

## Open Questions
> [!IMPORTANT]
> 1. Do you want to use a specific UI component library (like `shadcn/ui` or `MUI`), or should I build the components from scratch using plain Tailwind CSS?
> 2. The `create-next-app` command will generate a lot of files. Are you okay with me running this command directly in the `d:\PRISM\frontend` directory?

## Proposed Changes

### Phase 1: Initialization
- Run `npx create-next-app@latest . --typescript --tailwind --app --eslint` inside `d:\PRISM\frontend`.
- Clear out the default Next.js boilerplate code from `app/page.tsx` and `app/globals.css`.

### Phase 2: Core Layout
- Create a `Sidebar` component containing links to:
  - Overview (`/`)
  - Catalog (`/catalog`)
  - Enrichment (`/enrichment`)
  - Validation (`/validation`)
  - Knowledge Graph (`/knowledge-graph`)
  - Sources (`/sources`)
  - Reports (`/reports`)
  - Settings (`/settings`)
- Create a root `layout.tsx` that wraps the application in this Sidebar and a dynamic Top Header.

### Phase 3: Page Scaffolding
- Create the routes (folders and `page.tsx` files) for each of the sidebar links.
- Stub out the basic structure for the **Catalog** (Filters Bar + Data Table) and **Overview** (Product Details + Highlights Tabs) based on the Figma findings.

## Verification Plan
1. **Automated**: Verify that `npm run build` successfully compiles the application.
2. **Manual**: Run `npm run dev`, navigate to `http://localhost:3000`, and click through the sidebar to ensure all pages route correctly and mirror the high-level layout of the Figma prototype.
