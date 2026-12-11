// Vite's `?raw` suffix imports a file's text. The brand mark and the empty-state illustrations
// are inline SVG strings so they can be coloured by the token CSS variables (FR-UI-65).
declare module "*.svg?raw" {
  const content: string;
  export default content;
}
