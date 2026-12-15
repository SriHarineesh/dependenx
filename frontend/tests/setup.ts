// Browser APIs that jsdom lacks but React Flow and Recharts use.
class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const g = globalThis as any;
g.ResizeObserver ??= RO;
g.DOMMatrixReadOnly ??= class {
  m22 = 1;
  constructor() {}
};
window.scrollTo = () => {};
window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia;
Object.defineProperties(HTMLElement.prototype, {
  offsetHeight: { get: () => 600, configurable: true },
  offsetWidth: { get: () => 1000, configurable: true },
});
