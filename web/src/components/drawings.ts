/**
 * Chart drawings (D-031): horizontal line, trend line, rectangle. Points are stored as
 * (time in seconds, price) and snapped to the viewed timeframe when drawn, so a drawing made on
 * 1h shows in the same place on 15m or 4h. Drawn by one series primitive on the candle pane.
 */
import type { CanvasRenderingTarget2D } from "fancy-canvas";
import type {
  IChartApi,
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesApi,
  ISeriesPrimitive,
  SeriesAttachedParameter,
  Time,
  UTCTimestamp,
} from "lightweight-charts";

import { snap } from "../lib/indicators";

export type Tool = "none" | "hline" | "trend" | "rect";

export interface Point {
  time: number;
  price: number;
}

export interface Drawing {
  id: string;
  kind: Exclude<Tool, "none">;
  a: Point;
  b?: Point; // trend line and rectangle
}

export class DrawingsPrimitive implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null;
  private series: ISeriesApi<"Candlestick"> | null = null;
  private request: (() => void) | null = null;
  drawings: Drawing[] = [];
  tf = "15m";
  color = "#f5a524";

  attached(p: SeriesAttachedParameter<Time>): void {
    this.chart = p.chart as IChartApi;
    this.series = p.series as ISeriesApi<"Candlestick">;
    this.request = p.requestUpdate;
  }

  detached(): void {
    this.chart = this.series = this.request = null;
  }

  set(drawings: Drawing[], tf: string): void {
    this.drawings = drawings;
    this.tf = tf;
    this.request?.();
  }

  private x(t: number): number | null {
    const c = this.chart?.timeScale().timeToCoordinate(snap(t, this.tf) as UTCTimestamp);
    return c ?? null;
  }

  private y(p: number): number | null {
    return this.series?.priceToCoordinate(p) ?? null;
  }

  paneViews(): readonly IPrimitivePaneView[] {
    const renderer: IPrimitivePaneRenderer = {
      draw: (target: CanvasRenderingTarget2D) => {
        target.useBitmapCoordinateSpace(({ context: ctx, horizontalPixelRatio: hr, verticalPixelRatio: vr, bitmapSize }) => {
          ctx.save();
          ctx.strokeStyle = this.color;
          ctx.fillStyle = `${this.color}22`;
          ctx.lineWidth = Math.max(1, hr * 1.5);
          for (const d of this.drawings) {
            const y1 = this.y(d.a.price);
            if (y1 === null) continue;
            if (d.kind === "hline") {
              ctx.beginPath();
              ctx.moveTo(0, y1 * vr);
              ctx.lineTo(bitmapSize.width, y1 * vr);
              ctx.stroke();
              continue;
            }
            if (!d.b) continue;
            const x1 = this.x(d.a.time);
            const x2 = this.x(d.b.time);
            const y2 = this.y(d.b.price);
            if (x1 === null || x2 === null || y2 === null) continue;
            if (d.kind === "trend") {
              ctx.beginPath();
              ctx.moveTo(x1 * hr, y1 * vr);
              ctx.lineTo(x2 * hr, y2 * vr);
              ctx.stroke();
            } else {
              const rx = Math.min(x1, x2) * hr;
              const ry = Math.min(y1, y2) * vr;
              const w = Math.abs(x2 - x1) * hr;
              const h = Math.abs(y2 - y1) * vr;
              ctx.fillRect(rx, ry, w, h);
              ctx.strokeRect(rx, ry, w, h);
            }
          }
          ctx.restore();
        });
      },
    };
    return [{ renderer: () => renderer }];
  }
}

export function loadDrawings(runId: string): Drawing[] {
  try {
    const raw = window.localStorage.getItem(`quorum.drawings.${runId}`);
    return raw ? (JSON.parse(raw) as Drawing[]) : [];
  } catch {
    return [];
  }
}

export function saveDrawings(runId: string, drawings: Drawing[]): void {
  try {
    window.localStorage.setItem(`quorum.drawings.${runId}`, JSON.stringify(drawings));
  } catch {
    /* storage full or disabled: drawings stay for this page only */
  }
}
