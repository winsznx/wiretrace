import Link from "next/link";

/** Two lanes and a divergence tick: the product in one mark. */
export function Mark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden>
      <path d="M2 8h9l2-3 2 3h7" fill="none" stroke="var(--ref)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M2 16h11l2 3 2-3h5" fill="none" stroke="var(--kiro)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M13 4v16" stroke="var(--fail)" strokeWidth="1.5" strokeDasharray="2 2" />
    </svg>
  );
}

export function Brand({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="inline-flex items-center gap-2 font-display text-[17px] font-semibold tracking-wide">
      <Mark />
      Wiretrace
    </Link>
  );
}
