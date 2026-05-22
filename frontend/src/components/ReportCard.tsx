import { PropsWithChildren } from "react";

type ReportCardProps = PropsWithChildren<{
  title: string;
}>;

export function ReportCard({ title, children }: ReportCardProps) {
  return (
    <section className="rounded-2xl border border-amber-100 bg-panel p-5 shadow-panel">
      <h2 className="mb-4 font-display text-lg font-bold text-ink">{title}</h2>
      {children}
    </section>
  );
}
