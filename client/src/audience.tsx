import { createContext, useContext, useState, type ReactNode } from "react";

/** Who is reading: kids get plain sentences, scientists get the detail,
 * "everyone" shows both side by side. Persisted per browser. */
export type Audience = "everyone" | "explorer" | "scientist";

const AudienceCtx = createContext<Audience>("everyone");

const OPTIONS: { id: Audience; label: string }[] = [
  { id: "everyone", label: "Everyone" },
  { id: "explorer", label: "Young explorer" },
  { id: "scientist", label: "Scientist" },
];

export function useAudienceState() {
  const [audience, setAudience] = useState<Audience>(
    () => (localStorage.getItem("audience") as Audience | null) ?? "everyone",
  );
  const set = (a: Audience) => {
    setAudience(a);
    localStorage.setItem("audience", a);
  };
  return [audience, set] as const;
}

export function AudienceProvider({ value, children }: { value: Audience; children: ReactNode }) {
  return <AudienceCtx.Provider value={value}>{children}</AudienceCtx.Provider>;
}

export function AudienceSwitch({ value, onChange }: { value: Audience; onChange: (a: Audience) => void }) {
  return (
    <div className="audience-switch" role="group" aria-label="Who is reading">
      {OPTIONS.map((o) => (
        <button key={o.id} aria-pressed={value === o.id} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Shown to young explorers (and everyone). */
export function Kid({ children }: { children: ReactNode }) {
  return useContext(AudienceCtx) === "scientist" ? null : <div className="kid-line">{children}</div>;
}

/** Shown to scientists (and everyone). */
export function Sci({ children }: { children: ReactNode }) {
  return useContext(AudienceCtx) === "explorer" ? null : <div className="sci-line">{children}</div>;
}
