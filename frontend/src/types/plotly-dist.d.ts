declare module "plotly.js-dist-min" {
  export interface PlotlyHTMLElement extends HTMLElement {}
  export function newPlot(
    root: HTMLElement | string,
    data: Array<Record<string, unknown>>,
    layout?: Record<string, unknown>,
    config?: Record<string, unknown>,
  ): Promise<PlotlyHTMLElement>;
  export function purge(root: HTMLElement | string): void;
}
