import type { ReactNode } from "react";

export type Span = 3 | 4 | 6 | 8 | 12;

/** Reusable bento tile: every panel in the UI is one of these. */
export function Card({
  span = 4,
  title,
  children,
  className = "",
}: {
  span?: Span;
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`bento-card span-${span} ${className}`}>
      {title && <h3>{title}</h3>}
      {children}
    </section>
  );
}

export function BentoGrid({ children }: { children: ReactNode }) {
  return <main className="bento">{children}</main>;
}
